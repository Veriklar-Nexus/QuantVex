"""Operating-system-backed encryption-key storage.

The database key is stored in the OS credential vault, never beside the
knowledge database. Unsupported or insecure keyring backends fail closed.
"""

from __future__ import annotations

import secrets
from typing import Protocol

from .errors import KnowledgeSecurityError

SERVICE_NAME = "QuantVex.KnowledgeStore"
ACCOUNT_NAME = "database-encryption-key"
_ALLOWED_BACKEND_MARKERS = (
    "windows",
    "secretservice",
    "kwallet",
)


class KeyProvider(Protocol):
    """Port used by the encrypted database to obtain its 256-bit key."""

    def get_or_create_key(self) -> bytes:
        """Return the persistent database key, creating it when absent."""


class SystemKeyringProvider:
    """Use a supported OS credential vault through the Python keyring package."""

    def __init__(self) -> None:
        self._keyring = None

    def _get_keyring(self):
        if self._keyring is not None:
            return self._keyring

        try:
            import keyring
        except ImportError as exc:
            raise KnowledgeSecurityError(
                "The OS credential-vault dependency is unavailable. "
                "Install the approved application dependencies; plaintext "
                "key storage is not permitted."
            ) from exc

        try:
            backend = keyring.get_keyring()
            backend_name = (
                f"{backend.__class__.__module__}.{backend.__class__.__name__}"
            ).casefold()
            priority = getattr(backend, "priority", 0)
        except Exception as exc:
            raise KnowledgeSecurityError(
                "Could not initialise the operating-system credential vault."
            ) from exc

        if not priority or not any(
            marker in backend_name for marker in _ALLOWED_BACKEND_MARKERS
        ):
            raise KnowledgeSecurityError(
                "No approved OS credential-vault backend is available. "
                f"Refusing insecure backend: {backend_name or 'unknown'}."
            )

        self._keyring = keyring
        return keyring

    def get_or_create_key(self) -> bytes:
        keyring = self._get_keyring()
        try:
            stored = keyring.get_password(SERVICE_NAME, ACCOUNT_NAME)
            if stored is not None:
                key = bytes.fromhex(stored)
                if len(key) != 32:
                    raise KnowledgeSecurityError(
                        "The stored database key has an invalid length."
                    )
                return key

            key = secrets.token_bytes(32)
            keyring.set_password(SERVICE_NAME, ACCOUNT_NAME, key.hex())

            # Read-after-write prevents silently proceeding when the vault
            # did not persist the key.
            confirmed = keyring.get_password(SERVICE_NAME, ACCOUNT_NAME)
            if confirmed != key.hex():
                raise KnowledgeSecurityError(
                    "The OS credential vault did not confirm key persistence."
                )
            return key
        except KnowledgeSecurityError:
            raise
        except Exception as exc:
            raise KnowledgeSecurityError(
                "The OS credential vault could not provide the database key."
            ) from exc
