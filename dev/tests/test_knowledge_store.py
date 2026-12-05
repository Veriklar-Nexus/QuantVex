"""Tests for the QV knowledge storage contract.

The fake driver exercises repository/schema behavior only. It does not test
cryptographic protection; that requires the SQLCipher integration test suite.
"""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from quantvex_mind.knowledge.errors import (
    KnowledgeError,
    KnowledgeValidationError,
)
from quantvex_mind.knowledge.store import KnowledgeStore


class FixedKeyProvider:
    def get_or_create_key(self) -> bytes:
        return b"k" * 32


class FakeCursor:
    def fetchone(self):
        return ("test-sqlcipher-driver",)


class FakeConnection:
    def __init__(self, path: str) -> None:
        self.connection = sqlite3.connect(path)

    def execute(self, statement: str, parameters=()):
        if statement.strip().casefold().startswith("pragma cipher_version"):
            return FakeCursor()
        if statement.strip().casefold().startswith("pragma key"):
            return FakeCursor()
        return self.connection.execute(statement, parameters)

    def __enter__(self):
        self.connection.__enter__()
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return self.connection.__exit__(exc_type, exc_value, traceback)

    def close(self) -> None:
        self.connection.close()


class FakeSqlCipher:
    @staticmethod
    def connect(path: str) -> FakeConnection:
        return FakeConnection(path)


class KnowledgeStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_root = Path(self.temp_dir.name)
        self.store_patch = patch(
            "quantvex_mind.knowledge.store._load_sqlcipher",
            return_value=FakeSqlCipher,
        )
        self.store_patch.start()
        self.store = KnowledgeStore.open(
            self.project_root,
            key_provider=FixedKeyProvider(),
        )

    def tearDown(self) -> None:
        self.store.close()
        self.store_patch.stop()
        self.temp_dir.cleanup()

    def test_database_is_inside_project_and_single_persistent_file(self) -> None:
        expected = self.project_root / "data" / "knowledge" / "qv_knowledge.db"
        self.assertEqual(self.store.database_path, expected)
        self.assertTrue(expected.is_file())
        self.assertEqual(list(expected.parent.iterdir()), [expected])

    def test_domain_hierarchy_and_retrieval(self) -> None:
        finance_id = self.store.add_domain("finance", "Finance")
        equity_id = self.store.add_domain(
            "equity-research",
            "Equity Research",
            parent_id=finance_id,
        )
        fundamental_id = self.store.add_domain(
            "fundamental-analysis",
            "Fundamental Analysis",
            parent_id=equity_id,
        )

        result = self.store.get_domain(slug="fundamental-analysis")
        self.assertEqual(result["id"], fundamental_id)
        self.assertEqual(result["parent_id"], equity_id)
        self.assertEqual(
            [item["slug"] for item in self.store.list_domains(parent_id=finance_id)],
            ["equity-research"],
        )

    def test_domain_intent_relationship_and_term_search(self) -> None:
        finance_id = self.store.add_domain("finance", "Finance")
        analysis_id = self.store.add_intent(
            "fundamental-analysis",
            "Fundamental Analysis",
        )
        self.store.link_domain_intent(
            finance_id,
            analysis_id,
            relationship="primary",
        )
        self.store.add_term(
            "financial statements",
            term_type="phrase",
            domain_id=finance_id,
            weight=2.0,
        )
        self.store.add_term(
            "evaluate",
            term_type="keyword",
            intent_id=analysis_id,
        )

        self.assertEqual(
            self.store.get_intents_for_domain(finance_id)[0]["id"],
            analysis_id,
        )
        matches = self.store.find_domains_for_terms(["  FINANCIAL   statements "])
        self.assertEqual(matches[0]["slug"], "finance")
        self.assertEqual(matches[0]["matched_weight"], 2.0)
        intent_matches = self.store.find_intents_for_terms(["EVALUATE"])
        self.assertEqual(intent_matches[0]["slug"], "fundamental-analysis")

    def test_domain_update_creates_version_record(self) -> None:
        domain_id = self.store.add_domain("finance", "Finance")
        self.store.update_domain(
            domain_id,
            description="Financial knowledge domain",
            change_reason="Clarified domain definition",
        )
        updated = self.store.get_domain(domain_id=domain_id)
        self.assertEqual(updated["description"], "Financial knowledge domain")

        versions = self.store.get_domain_versions(domain_id)
        self.assertEqual(versions[0]["version"], 1)
        self.assertEqual(versions[0]["change_reason"], "Clarified domain definition")

    def test_identification_stores_fingerprint_not_original_prompt(self) -> None:
        domain_id = self.store.add_domain("finance", "Finance")
        prompt = "Analyse the revenue, debt and cash flow of an automobile company."
        record_id = self.store.record_identification(
            prompt=prompt,
            status="identified",
            method="deterministic-v1",
            selected_domain_id=domain_id,
            candidates=[
                {
                    "domain_id": domain_id,
                    "evidence": {"matched_terms": ["revenue", "cash flow"]},
                    "disposition": "selected",
                }
            ],
        )

        record = self.store.get_identification(record_id)
        self.assertEqual(record["selected_domain_id"], domain_id)
        self.assertEqual(record["candidates"][0]["rank"], 1)
        self.assertNotIn(prompt, str(record))

    def test_learning_evidence_requires_explicit_review(self) -> None:
        evidence_id = self.store.add_learning_evidence(
            source_type="user_correction",
            evidence={"correct_domain": "finance"},
        )
        self.store.review_learning_evidence(
            evidence_id,
            decision="approved",
        )
        evidence = self.store.get_learning_evidence(evidence_id)
        self.assertEqual(evidence["review_status"], "approved")

    def test_invalid_domain_slug_is_rejected(self) -> None:
        with self.assertRaises(KnowledgeValidationError):
            self.store.add_domain("Finance / Equity", "Finance")

    def test_closed_store_rejects_operations(self) -> None:
        self.store.close()
        with self.assertRaises(KnowledgeError):
            self.store.list_domains()


if __name__ == "__main__":
    unittest.main()
