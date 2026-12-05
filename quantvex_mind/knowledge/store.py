"""Encrypted, single-file knowledge store.

Only this module owns database connections. Callers use typed methods and
never receive the raw SQLCipher connection.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .errors import KnowledgeError, KnowledgeSecurityError, KnowledgeValidationError
from .key_provider import KeyProvider, SystemKeyringProvider
from .schema import SCHEMA_SQL, SCHEMA_VERSION

_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_ALLOWED_IDENTIFICATION_STATES = {
    "identified",
    "ambiguous",
    "unresolved",
    "corrected",
}


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _normalise_term(value: str) -> str:
    return " ".join(value.casefold().split())


def _load_sqlcipher():
    try:
        from sqlcipher3 import dbapi2
    except ImportError as exc:
        raise KnowledgeSecurityError(
            "SQLCipher is unavailable. QV refuses to create an unencrypted "
            "knowledge database."
        ) from exc
    return dbapi2


class KnowledgeStore:
    """Controlled access to QV's encrypted knowledge database."""

    def __init__(self, connection: Any, database_path: Path) -> None:
        self.__connection = connection
        self.__database_path = database_path
        self.__closed = False

    @classmethod
    def open(
        cls,
        project_root: Path,
        key_provider: KeyProvider | None = None,
    ) -> KnowledgeStore:
        root = Path(project_root).expanduser().resolve()
        if not root.is_dir():
            raise KnowledgeValidationError("QuantVex project root does not exist.")

        data_dir = (root / "data" / "knowledge").resolve()
        if not data_dir.is_relative_to(root):
            raise KnowledgeSecurityError(
                "Knowledge storage path escapes the QuantVex project root."
            )
        data_dir.mkdir(parents=True, exist_ok=True)

        if os.name != "nt":
            data_dir.chmod(0o700)

        database_path = data_dir / "qv_knowledge.db"
        provider = key_provider or SystemKeyringProvider()
        key = provider.get_or_create_key()
        if len(key) != 32:
            raise KnowledgeSecurityError("Database encryption key must be 256 bits.")

        sqlcipher = _load_sqlcipher()
        connection = None
        try:
            connection = sqlcipher.connect(str(database_path))
            # This must be the first database operation on the connection.
            connection.execute(f"PRAGMA key = \"x'{key.hex()}'\"")

            cipher_row = connection.execute("PRAGMA cipher_version").fetchone()
            if not cipher_row or not cipher_row[0]:
                raise KnowledgeSecurityError(
                    "The database driver does not expose SQLCipher encryption."
                )

            connection.execute("PRAGMA cipher_memory_security = ON")
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA journal_mode = DELETE")
            connection.execute("PRAGMA temp_store = MEMORY")
            connection.execute("PRAGMA cache_size = -2048")
            connection.execute("PRAGMA synchronous = FULL")
            connection.execute("PRAGMA secure_delete = ON")

            store = cls(connection, database_path)
            store._initialise_schema()
            if os.name != "nt":
                database_path.chmod(0o600)
            return store
        except Exception:
            if connection is not None:
                connection.close()
            # Never leave a newly-created plaintext or unusable file behind.
            # Existing encrypted databases are preserved for diagnosis/recovery.
            if database_path.exists() and database_path.stat().st_size == 0:
                database_path.unlink()
            raise
        finally:
            # Python cannot guarantee erasure of immutable bytes, but dropping
            # this reference shortens the lifetime of the key in this scope.
            key = b""

    @property
    def database_path(self) -> Path:
        """Return the database path, not the encryption key or connection."""
        return self.__database_path

    def _ensure_open(self) -> None:
        if self.__closed:
            raise KnowledgeError("Knowledge store is closed.")

    def _initialise_schema(self) -> None:
        self._ensure_open()
        with self.__connection:
            self.__connection.execute(
                "CREATE TABLE IF NOT EXISTS schema_meta "
                "(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            row = self.__connection.execute(
                "SELECT value FROM schema_meta WHERE key = 'schema_version'"
            ).fetchone()
            if row is not None and int(row[0]) > SCHEMA_VERSION:
                raise KnowledgeError(
                    "Knowledge database was created by a newer QuantVex version."
                )
            for statement in SCHEMA_SQL[1:]:
                self.__connection.execute(statement)
            self.__connection.execute(
                "INSERT INTO schema_meta(key, value) VALUES('schema_version', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (str(SCHEMA_VERSION),),
            )

    def add_domain(
        self,
        slug: str,
        name: str,
        *,
        parent_id: str | None = None,
        description: str = "",
    ) -> str:
        self._ensure_open()
        if not _SLUG_PATTERN.fullmatch(slug):
            raise KnowledgeValidationError("Domain slug must be lowercase kebab-case.")
        if not name.strip():
            raise KnowledgeValidationError("Domain name cannot be empty.")

        domain_id = str(uuid.uuid4())
        now = _utc_now()
        try:
            with self.__connection:
                self.__connection.execute(
                    """
                    INSERT INTO domains
                    (id, parent_id, slug, name, description, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        domain_id,
                        parent_id,
                        slug,
                        name.strip(),
                        description.strip(),
                        now,
                        now,
                    ),
                )
        except Exception as exc:
            raise KnowledgeError(f"Could not create domain '{slug}'.") from exc
        return domain_id

    def add_intent(
        self,
        slug: str,
        name: str,
        *,
        description: str = "",
    ) -> str:
        self._ensure_open()
        if not _SLUG_PATTERN.fullmatch(slug):
            raise KnowledgeValidationError("Intent slug must be lowercase kebab-case.")
        if not name.strip():
            raise KnowledgeValidationError("Intent name cannot be empty.")

        intent_id = str(uuid.uuid4())
        now = _utc_now()
        try:
            with self.__connection:
                self.__connection.execute(
                    """
                    INSERT INTO intents
                    (id, slug, name, description, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (intent_id, slug, name.strip(), description.strip(), now, now),
                )
        except Exception as exc:
            raise KnowledgeError(f"Could not create intent '{slug}'.") from exc
        return intent_id

    def link_domain_intent(
        self,
        domain_id: str,
        intent_id: str,
        *,
        relationship: str = "supports",
    ) -> None:
        self._ensure_open()
        if relationship not in {"supports", "primary", "secondary"}:
            raise KnowledgeValidationError("Unsupported domain-intent relationship.")
        try:
            with self.__connection:
                self.__connection.execute(
                    """
                    INSERT INTO domain_intents(domain_id, intent_id, relationship)
                    VALUES (?, ?, ?)
                    ON CONFLICT(domain_id, intent_id)
                    DO UPDATE SET relationship = excluded.relationship
                    """,
                    (domain_id, intent_id, relationship),
                )
        except Exception as exc:
            raise KnowledgeError("Could not link domain and intent.") from exc

    def add_term(
        self,
        term: str,
        *,
        term_type: str = "keyword",
        language: str = "en",
        domain_id: str | None = None,
        intent_id: str | None = None,
        weight: float = 1.0,
    ) -> str:
        self._ensure_open()
        normalised = _normalise_term(term)
        if not normalised:
            raise KnowledgeValidationError("Term cannot be empty.")
        if term_type not in {"keyword", "phrase", "alias", "concept"}:
            raise KnowledgeValidationError("Unsupported term type.")
        if weight < 0:
            raise KnowledgeValidationError("Term weight cannot be negative.")
        if bool(domain_id) == bool(intent_id):
            raise KnowledgeValidationError(
                "A term must be associated with exactly one domain or intent."
            )

        term_id = str(uuid.uuid4())
        try:
            with self.__connection:
                self.__connection.execute(
                    """
                    INSERT INTO terms
                    (id, term, normalized_term, term_type, language, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(normalized_term, term_type, language) DO NOTHING
                    """,
                    (
                        term_id,
                        term.strip(),
                        normalised,
                        term_type,
                        language,
                        _utc_now(),
                    ),
                )
                row = self.__connection.execute(
                    """
                    SELECT id FROM terms
                    WHERE normalized_term = ? AND term_type = ? AND language = ?
                    """,
                    (normalised, term_type, language),
                ).fetchone()
                term_id = row[0]
                if domain_id:
                    self.__connection.execute(
                        """
                        INSERT INTO domain_terms(domain_id, term_id, weight)
                        VALUES (?, ?, ?)
                        ON CONFLICT(domain_id, term_id)
                        DO UPDATE SET weight = excluded.weight
                        """,
                        (domain_id, term_id, weight),
                    )
                else:
                    self.__connection.execute(
                        """
                        INSERT INTO intent_terms(intent_id, term_id, weight)
                        VALUES (?, ?, ?)
                        ON CONFLICT(intent_id, term_id)
                        DO UPDATE SET weight = excluded.weight
                        """,
                        (intent_id, term_id, weight),
                    )
        except Exception as exc:
            raise KnowledgeError("Could not add knowledge term.") from exc
        return term_id

    def find_domains_for_terms(
        self,
        terms: list[str],
        *,
        language: str = "en",
    ) -> list[dict[str, Any]]:
        self._ensure_open()
        normalised = sorted(
            {_normalise_term(term) for term in terms if _normalise_term(term)}
        )
        if not normalised:
            return []
        placeholders = ",".join("?" for _ in normalised)
        rows = self.__connection.execute(
            f"""
            SELECT d.id, d.slug, d.name, d.parent_id,
                   SUM(dt.weight) AS matched_weight,
                   COUNT(DISTINCT t.id) AS matched_terms
            FROM domains AS d
            JOIN domain_terms AS dt ON dt.domain_id = d.id
            JOIN terms AS t ON t.id = dt.term_id
            WHERE t.normalized_term IN ({placeholders})
              AND t.language = ?
              AND d.status = 'active'
            GROUP BY d.id, d.slug, d.name, d.parent_id
            ORDER BY matched_weight DESC, matched_terms DESC, d.slug
            """,
            (*normalised, language),
        ).fetchall()
        return [
            {
                "id": row[0],
                "slug": row[1],
                "name": row[2],
                "parent_id": row[3],
                "matched_weight": float(row[4]),
                "matched_terms": int(row[5]),
            }
            for row in rows
        ]

    def record_identification(
        self,
        *,
        prompt: str,
        status: str,
        method: str,
        selected_domain_id: str | None = None,
        selected_intent_id: str | None = None,
        rationale_code: str = "",
        candidates: list[dict[str, Any]] | None = None,
    ) -> str:
        """Persist decision metadata, never the original prompt itself."""
        self._ensure_open()
        if status not in _ALLOWED_IDENTIFICATION_STATES:
            raise KnowledgeValidationError("Unsupported identification status.")
        if not prompt.strip():
            raise KnowledgeValidationError("Prompt fingerprint source cannot be empty.")

        record_id = str(uuid.uuid4())
        fingerprint = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
        now = _utc_now()
        candidate_rows = candidates or []
        try:
            with self.__connection:
                self.__connection.execute(
                    """
                    INSERT INTO identification_records
                    (id, created_at, prompt_fingerprint, selected_domain_id,
                     selected_intent_id, status, method, rationale_code)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        record_id,
                        now,
                        fingerprint,
                        selected_domain_id,
                        selected_intent_id,
                        status,
                        method,
                        rationale_code,
                    ),
                )
                for rank, candidate in enumerate(candidate_rows, start=1):
                    self.__connection.execute(
                        """
                        INSERT INTO identification_candidates
                        (record_id, rank, domain_id, intent_id,
                         evidence_json, disposition)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            record_id,
                            rank,
                            candidate.get("domain_id"),
                            candidate.get("intent_id"),
                            json.dumps(
                                candidate.get("evidence", {}),
                                ensure_ascii=False,
                                separators=(",", ":"),
                            ),
                            candidate.get("disposition", "candidate"),
                        ),
                    )
        except Exception as exc:
            raise KnowledgeError("Could not record prompt identification.") from exc
        return record_id

    def add_learning_evidence(
        self,
        *,
        source_type: str,
        evidence: dict[str, Any],
        record_id: str | None = None,
    ) -> str:
        self._ensure_open()
        if source_type not in {"user_correction", "expert_review", "curated_import"}:
            raise KnowledgeValidationError("Unsupported learning evidence source.")
        evidence_id = str(uuid.uuid4())
        try:
            with self.__connection:
                self.__connection.execute(
                    """
                    INSERT INTO learning_evidence
                    (id, record_id, source_type, evidence_json, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        evidence_id,
                        record_id,
                        source_type,
                        json.dumps(evidence, ensure_ascii=False, separators=(",", ":")),
                        _utc_now(),
                    ),
                )
        except Exception as exc:
            raise KnowledgeError("Could not store learning evidence.") from exc
        return evidence_id

    def close(self) -> None:
        if not self.__closed:
            self.__connection.close()
            self.__closed = True

    def __enter__(self) -> KnowledgeStore:
        self._ensure_open()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def get_domain(self, *, domain_id: str | None = None, slug: str | None = None):
        """Retrieve one domain by its stable ID or unique slug."""
        self._ensure_open()
        if bool(domain_id) == bool(slug):
            raise KnowledgeValidationError("Provide exactly one of domain_id or slug.")
        field, value = ("id", domain_id) if domain_id else ("slug", slug)
        row = self.__connection.execute(
            f"""
            SELECT id, parent_id, slug, name, description, status,
                   created_at, updated_at
            FROM domains WHERE {field} = ?
            """,
            (value,),
        ).fetchone()
        if row is None:
            return None
        return {
            "id": row[0],
            "parent_id": row[1],
            "slug": row[2],
            "name": row[3],
            "description": row[4],
            "status": row[5],
            "created_at": row[6],
            "updated_at": row[7],
        }

    def list_domains(self, *, parent_id: str | None = None) -> list[dict[str, Any]]:
        """Retrieve active domain nodes, optionally within one hierarchy level."""
        self._ensure_open()
        if parent_id is None:
            rows = self.__connection.execute(
                """
                SELECT id, parent_id, slug, name, description, status
                FROM domains WHERE status = 'active'
                ORDER BY name COLLATE NOCASE
                """
            ).fetchall()
        else:
            rows = self.__connection.execute(
                """
                SELECT id, parent_id, slug, name, description, status
                FROM domains
                WHERE parent_id = ? AND status = 'active'
                ORDER BY name COLLATE NOCASE
                """,
                (parent_id,),
            ).fetchall()
        return [
            {
                "id": row[0],
                "parent_id": row[1],
                "slug": row[2],
                "name": row[3],
                "description": row[4],
                "status": row[5],
            }
            for row in rows
        ]

    def get_intents_for_domain(self, domain_id: str) -> list[dict[str, Any]]:
        """Retrieve intents explicitly related to a domain."""
        self._ensure_open()
        rows = self.__connection.execute(
            """
            SELECT i.id, i.slug, i.name, i.description, di.relationship
            FROM intents AS i
            JOIN domain_intents AS di ON di.intent_id = i.id
            WHERE di.domain_id = ? AND i.status = 'active'
            ORDER BY i.name COLLATE NOCASE
            """,
            (domain_id,),
        ).fetchall()
        return [
            {
                "id": row[0],
                "slug": row[1],
                "name": row[2],
                "description": row[3],
                "relationship": row[4],
            }
            for row in rows
        ]

    def update_domain(
        self,
        domain_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        status: str | None = None,
        change_reason: str,
    ) -> None:
        """Update an existing domain and append an auditable version record."""
        self._ensure_open()
        if not change_reason.strip():
            raise KnowledgeValidationError(
                "A reason is required for knowledge updates."
            )
        if name is None and description is None and status is None:
            raise KnowledgeValidationError("At least one domain field must be updated.")
        if name is not None and not name.strip():
            raise KnowledgeValidationError("Domain name cannot be empty.")
        if status is not None and status not in {"active", "deprecated", "disabled"}:
            raise KnowledgeValidationError("Unsupported domain status.")

        current = self.get_domain(domain_id=domain_id)
        if current is None:
            raise KnowledgeValidationError("Domain does not exist.")

        next_version = self.__connection.execute(
            """
            SELECT COALESCE(MAX(version), 0) + 1
            FROM knowledge_versions
            WHERE entity_type = 'domain' AND entity_id = ?
            """,
            (domain_id,),
        ).fetchone()[0]
        now = _utc_now()
        updates = {
            "name": name.strip() if name is not None else current["name"],
            "description": (
                description.strip()
                if description is not None
                else current["description"]
            ),
            "status": status if status is not None else current["status"],
        }
        version_id = str(uuid.uuid4())
        with self.__connection:
            self.__connection.execute(
                """
                UPDATE domains
                SET name = ?, description = ?, status = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    updates["name"],
                    updates["description"],
                    updates["status"],
                    now,
                    domain_id,
                ),
            )
            self.__connection.execute(
                """
                INSERT INTO knowledge_versions
                (id, entity_type, entity_id, version, change_type,
                 change_reason, created_at)
                VALUES (?, 'domain', ?, ?, 'update', ?, ?)
                """,
                (version_id, domain_id, next_version, change_reason.strip(), now),
            )

    def get_identification(self, record_id: str) -> dict[str, Any] | None:
        """Retrieve an identification record and its ranked candidates."""
        self._ensure_open()
        row = self.__connection.execute(
            """
            SELECT id, created_at, prompt_fingerprint, selected_domain_id,
                   selected_intent_id, status, method, rationale_code
            FROM identification_records WHERE id = ?
            """,
            (record_id,),
        ).fetchone()
        if row is None:
            return None
        candidates = self.__connection.execute(
            """
            SELECT rank, domain_id, intent_id, evidence_json, disposition
            FROM identification_candidates
            WHERE record_id = ? ORDER BY rank
            """,
            (record_id,),
        ).fetchall()
        return {
            "id": row[0],
            "created_at": row[1],
            "prompt_fingerprint": row[2],
            "selected_domain_id": row[3],
            "selected_intent_id": row[4],
            "status": row[5],
            "method": row[6],
            "rationale_code": row[7],
            "candidates": [
                {
                    "rank": item[0],
                    "domain_id": item[1],
                    "intent_id": item[2],
                    "evidence": json.loads(item[3]),
                    "disposition": item[4],
                }
                for item in candidates
            ],
        }

    def review_learning_evidence(
        self,
        evidence_id: str,
        *,
        decision: str,
    ) -> None:
        """Approve or reject evidence; approval never silently edits core knowledge."""
        self._ensure_open()
        if decision not in {"approved", "rejected"}:
            raise KnowledgeValidationError(
                "Learning evidence decision must be approved or rejected."
            )
        with self.__connection:
            cursor = self.__connection.execute(
                """
                UPDATE learning_evidence
                SET review_status = ?, reviewed_at = ?
                WHERE id = ? AND review_status = 'pending'
                """,
                (decision, _utc_now(), evidence_id),
            )
            if cursor.rowcount != 1:
                raise KnowledgeValidationError(
                    "Pending learning evidence was not found."
                )

    def get_learning_evidence(self, evidence_id: str) -> dict[str, Any] | None:
        """Retrieve learning evidence and its validation state."""
        self._ensure_open()
        row = self.__connection.execute(
            """
            SELECT id, record_id, source_type, evidence_json,
                   review_status, created_at, reviewed_at
            FROM learning_evidence WHERE id = ?
            """,
            (evidence_id,),
        ).fetchone()
        if row is None:
            return None
        return {
            "id": row[0],
            "record_id": row[1],
            "source_type": row[2],
            "evidence": json.loads(row[3]),
            "review_status": row[4],
            "created_at": row[5],
            "reviewed_at": row[6],
        }

    def get_domain_versions(self, domain_id: str) -> list[dict[str, Any]]:
        """Retrieve the audit history for a domain."""
        self._ensure_open()
        rows = self.__connection.execute(
            """
            SELECT version, change_type, change_reason, created_at
            FROM knowledge_versions
            WHERE entity_type = 'domain' AND entity_id = ?
            ORDER BY version
            """,
            (domain_id,),
        ).fetchall()
        return [
            {
                "version": row[0],
                "change_type": row[1],
                "change_reason": row[2],
                "created_at": row[3],
            }
            for row in rows
        ]

    def find_intents_for_terms(
        self,
        terms: list[str],
        *,
        language: str = "en",
    ) -> list[dict[str, Any]]:
        """Retrieve intent candidates matching normalized prompt terms."""
        self._ensure_open()
        normalised = sorted(
            {_normalise_term(term) for term in terms if _normalise_term(term)}
        )
        if not normalised:
            return []
        placeholders = ",".join("?" for _ in normalised)
        rows = self.__connection.execute(
            f"""
            SELECT i.id, i.slug, i.name,
                   SUM(it.weight) AS matched_weight,
                   COUNT(DISTINCT t.id) AS matched_terms
            FROM intents AS i
            JOIN intent_terms AS it ON it.intent_id = i.id
            JOIN terms AS t ON t.id = it.term_id
            WHERE t.normalized_term IN ({placeholders})
              AND t.language = ?
              AND i.status = 'active'
            GROUP BY i.id, i.slug, i.name
            ORDER BY matched_weight DESC, matched_terms DESC, i.slug
            """,
            (*normalised, language),
        ).fetchall()
        return [
            {
                "id": row[0],
                "slug": row[1],
                "name": row[2],
                "matched_weight": float(row[3]),
                "matched_terms": int(row[4]),
            }
            for row in rows
        ]

    def list_intents(self) -> list[dict[str, Any]]:
        """Retrieve all active intents in stable display order."""
        self._ensure_open()
        rows = self.__connection.execute(
            """
            SELECT id, slug, name, description
            FROM intents
            WHERE status = 'active'
            ORDER BY name COLLATE NOCASE
            """
        ).fetchall()
        return [
            {
                "id": row[0],
                "slug": row[1],
                "name": row[2],
                "description": row[3],
            }
            for row in rows
        ]
