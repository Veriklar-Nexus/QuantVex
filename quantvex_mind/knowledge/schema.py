"""Versioned SQL schema for the encrypted QV knowledge database."""

SCHEMA_VERSION = 1

SCHEMA_SQL = (
    """
    CREATE TABLE IF NOT EXISTS schema_meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS domains (
        id TEXT PRIMARY KEY,
        parent_id TEXT REFERENCES domains(id) ON DELETE RESTRICT,
        slug TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active'
            CHECK (status IN ('active', 'deprecated', 'disabled')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_domains_parent
    ON domains(parent_id, status)
    """,
    """
    CREATE TABLE IF NOT EXISTS intents (
        id TEXT PRIMARY KEY,
        slug TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'active'
            CHECK (status IN ('active', 'deprecated', 'disabled')),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS terms (
        id TEXT PRIMARY KEY,
        term TEXT NOT NULL,
        normalized_term TEXT NOT NULL,
        term_type TEXT NOT NULL
            CHECK (term_type IN ('keyword', 'phrase', 'alias', 'concept')),
        language TEXT NOT NULL DEFAULT 'en',
        created_at TEXT NOT NULL,
        UNIQUE(normalized_term, term_type, language)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_terms_normalized
    ON terms(normalized_term, language)
    """,
    """
    CREATE TABLE IF NOT EXISTS domain_terms (
        domain_id TEXT NOT NULL REFERENCES domains(id) ON DELETE CASCADE,
        term_id TEXT NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
        weight REAL NOT NULL DEFAULT 1.0 CHECK (weight >= 0.0),
        PRIMARY KEY(domain_id, term_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS intent_terms (
        intent_id TEXT NOT NULL REFERENCES intents(id) ON DELETE CASCADE,
        term_id TEXT NOT NULL REFERENCES terms(id) ON DELETE CASCADE,
        weight REAL NOT NULL DEFAULT 1.0 CHECK (weight >= 0.0),
        PRIMARY KEY(intent_id, term_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS domain_intents (
        domain_id TEXT NOT NULL REFERENCES domains(id) ON DELETE CASCADE,
        intent_id TEXT NOT NULL REFERENCES intents(id) ON DELETE CASCADE,
        relationship TEXT NOT NULL DEFAULT 'supports',
        PRIMARY KEY(domain_id, intent_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS identification_records (
        id TEXT PRIMARY KEY,
        created_at TEXT NOT NULL,
        prompt_fingerprint TEXT NOT NULL,
        selected_domain_id TEXT REFERENCES domains(id) ON DELETE SET NULL,
        selected_intent_id TEXT REFERENCES intents(id) ON DELETE SET NULL,
        status TEXT NOT NULL
            CHECK (status IN ('identified', 'ambiguous', 'unresolved', 'corrected')),
        method TEXT NOT NULL,
        rationale_code TEXT NOT NULL DEFAULT ''
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_identification_created
    ON identification_records(created_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS identification_candidates (
        record_id TEXT NOT NULL
            REFERENCES identification_records(id) ON DELETE CASCADE,
        rank INTEGER NOT NULL CHECK (rank > 0),
        domain_id TEXT REFERENCES domains(id) ON DELETE SET NULL,
        intent_id TEXT REFERENCES intents(id) ON DELETE SET NULL,
        evidence_json TEXT NOT NULL DEFAULT '{}',
        disposition TEXT NOT NULL DEFAULT 'candidate'
            CHECK (disposition IN ('selected', 'candidate', 'rejected')),
        PRIMARY KEY(record_id, rank)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS learning_evidence (
        id TEXT PRIMARY KEY,
        record_id TEXT REFERENCES identification_records(id) ON DELETE SET NULL,
        source_type TEXT NOT NULL CHECK (
            source_type IN ('user_correction', 'expert_review', 'curated_import')
        ),
        evidence_json TEXT NOT NULL,
        review_status TEXT NOT NULL DEFAULT 'pending'
            CHECK (review_status IN ('pending', 'approved', 'rejected')),
        created_at TEXT NOT NULL,
        reviewed_at TEXT
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_learning_review
    ON learning_evidence(review_status, created_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS knowledge_versions (
        id TEXT PRIMARY KEY,
        entity_type TEXT NOT NULL,
        entity_id TEXT NOT NULL,
        version INTEGER NOT NULL CHECK (version > 0),
        change_type TEXT NOT NULL,
        change_reason TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE(entity_type, entity_id, version)
    )
    """,
)
