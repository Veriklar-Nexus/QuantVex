"""Knowledge subsystem exceptions."""


class KnowledgeError(RuntimeError):
    """Base error raised by the knowledge subsystem."""


class KnowledgeSecurityError(KnowledgeError):
    """Raised when encryption or secure key storage cannot be guaranteed."""


class KnowledgeValidationError(KnowledgeError, ValueError):
    """Raised when knowledge input violates the storage contract."""
