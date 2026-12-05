"""Real SQLCipher integration checks; skipped until its app dependency is installed."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

try:
    import sqlcipher3.dbapi2  # noqa: F401
except ImportError:
    SQLCIPHER_AVAILABLE = False
else:
    SQLCIPHER_AVAILABLE = True

from quantvex_mind.knowledge.store import KnowledgeStore


class FixedKeyProvider:
    def __init__(self, key: bytes) -> None:
        self.key = key

    def get_or_create_key(self) -> bytes:
        return self.key


@unittest.skipUnless(
    SQLCIPHER_AVAILABLE,
    "Install the approved sqlcipher3 application dependency to run this test.",
)
class SqlCipherIntegrationTests(unittest.TestCase):
    def test_database_is_encrypted_and_rejects_wrong_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            key = b"q" * 32
            store = KnowledgeStore.open(root, FixedKeyProvider(key))
            domain_id = store.add_domain("finance", "Finance")
            database_path = store.database_path
            store.close()

            with database_path.open("rb") as database_file:
                header = database_file.read(16)
            self.assertNotEqual(header, b"SQLite format 3\x00")

            reopened = KnowledgeStore.open(root, FixedKeyProvider(key))
            self.assertEqual(
                reopened.get_domain(domain_id=domain_id)["name"], "Finance"
            )
            reopened.close()

            from sqlcipher3 import dbapi2 as sqlcipher

            with self.assertRaises(sqlcipher.DatabaseError):
                KnowledgeStore.open(root, FixedKeyProvider(b"x" * 32))


if __name__ == "__main__":
    unittest.main()
