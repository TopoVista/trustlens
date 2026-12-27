"""Portable relational storage for TrustLens knowledge workspaces.

SQLite is used for local development.  In deployment, setting ``DATABASE_URL``
switches the same repository API to Postgres so Render restarts cannot erase
user documents.
"""
import os
import sqlite3
import logging
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("trustlens.knowledge.db")

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "trustlens_knowledge.db"
_PG_SCHEMA_LOCK = threading.Lock()
_PG_SCHEMA_READY = False


class WorkspaceStorageUnavailable(RuntimeError):
    """The configured managed database is currently unable to serve an operation."""


def _pg_call(operation, *args, **kwargs):
    # Do not replay uncertain writes or leak a connector error containing its
    # connection string, query, or parameters.
    try:
        return operation(*args, **kwargs)
    except Exception as exc:
        import psycopg
        operational = getattr(psycopg, "OperationalError", None)
        if operational is not None and isinstance(exc, operational):
            raise WorkspaceStorageUnavailable("Workspace storage is temporarily unavailable.") from None
        raise


def using_postgres() -> bool:
    """Whether durable Postgres storage is configured for this process."""
    return bool(os.getenv("DATABASE_URL", "").strip())


class _PostgresRow(dict):
    """Dict-like row with SQLite-compatible numeric indexing."""

    def __init__(self, columns: list[str], values: tuple[Any, ...]):
        # SQLite returns TIMESTAMP as text; psycopg returns datetime. Preserve
        # the existing JSON/string and numeric-index contract of the repository.
        converted = tuple(value.isoformat(sep=" ") if isinstance(value, datetime) else value for value in values)
        super().__init__(zip(columns, converted))
        self._values = converted

    def __getitem__(self, key: Any) -> Any:
        return self._values[key] if isinstance(key, int) else super().__getitem__(key)


class _PostgresCursor:
    def __init__(self, cursor: Any):
        self._cursor = cursor
        self._columns: list[str] = []

    def execute(self, query: str, params: Optional[tuple[Any, ...]] = None):
        # Repository queries use SQLite qmark parameters. None of the SQL
        # strings contain literal question marks, so this is a safe dialect
        # translation for the shared repository API.
        _pg_call(self._cursor.execute, query.replace("?", "%s"), params or ())
        self._columns = [column.name for column in self._cursor.description or []]
        return self

    def fetchone(self):
        row = _pg_call(self._cursor.fetchone)
        return _PostgresRow(self._columns, row) if row is not None else None

    def fetchall(self):
        return [_PostgresRow(self._columns, row) for row in _pg_call(self._cursor.fetchall)]


class _PostgresConnection:
    """Small compatibility layer used only when DATABASE_URL is configured."""

    def __init__(self, connection: Any):
        self._connection = connection

    def cursor(self):
        return _PostgresCursor(_pg_call(self._connection.cursor))

    def execute(self, query: str, params: Optional[tuple[Any, ...]] = None):
        return self.cursor().execute(query, params)

    def commit(self) -> None:
        _pg_call(self._connection.commit)

    def close(self) -> None:
        self._connection.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, _exc, _traceback) -> bool:
        try:
            if exc_type is None:
                _pg_call(self._connection.commit)
            else:
                # Preserve the original operation error if the session has
                # already disconnected. Closing does not replay any write.
                try:
                    self._connection.rollback()
                except Exception:
                    pass
        finally:
            self._connection.close()
        return False


def get_db_connection(db_path: Optional[str] = None):
    """
    Returns a thread-safe connection to the embedded SQLite database
    with foreign keys and dict-like row factories enabled.
    """
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        try:
            import psycopg
        except ImportError as exc:  # pragma: no cover - deployment configuration guard
            raise RuntimeError("DATABASE_URL is configured but psycopg is not installed.") from exc
        return _PostgresConnection(_pg_call(psycopg.connect, database_url, connect_timeout=10))

    path = db_path or os.getenv("TRUSTLENS_DB_PATH", str(DEFAULT_DB_PATH))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")  # High-concurrency WAL mode
    return conn


def ensure_schema(db_path: Optional[str] = None) -> None:
    """Initialize per-file SQLite or the shared Postgres schema once per process.

    Deployment configuration is immutable for the process. A failed shared
    initialization is not cached, so later authorized access can retry.
    """
    global _PG_SCHEMA_READY
    if not using_postgres():
        _initialize_schema(db_path)
        return
    with _PG_SCHEMA_LOCK:
        if not _PG_SCHEMA_READY:
            _initialize_schema(None)
            _PG_SCHEMA_READY = True


def _initialize_schema(db_path: Optional[str] = None) -> None:
    """Create the existing additive schema in the selected backend."""
    conn = get_db_connection(db_path)
    try:
        _apply_schema(conn)
    finally:
        conn.close()
    logger.info("TrustLens knowledge schema initialized (backend=%s)", "postgres" if using_postgres() else "sqlite")


def _apply_schema(conn) -> None:
    """Apply existing additive DDL within the selected connection."""
    cursor = conn.cursor()

    # 1. Workspaces
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS workspaces (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        description TEXT,
        owner_user_id TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)
    # Additive migrations preserve existing local SQLite databases. Postgres
    # supports IF NOT EXISTS directly; SQLite needs a lightweight column probe.
    if using_postgres():
        cursor.execute("ALTER TABLE workspaces ADD COLUMN IF NOT EXISTS owner_user_id TEXT")
    else:
        cursor.execute("PRAGMA table_info(workspaces)")
        ws_columns = {row[1] for row in cursor.fetchall()}
        if "owner_user_id" not in ws_columns:
            cursor.execute("ALTER TABLE workspaces ADD COLUMN owner_user_id TEXT")

    # 2. Documents (User-uploaded files, notes, reports, CSVs)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS documents (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        title TEXT NOT NULL,
        filename TEXT NOT NULL,
        file_type TEXT NOT NULL,
        raw_content TEXT,
        authority_level TEXT DEFAULT 'MEDIUM',
        metadata_json TEXT DEFAULT '{}',
        content_hash TEXT,
        ingestion_status TEXT NOT NULL DEFAULT 'READY',
        ingestion_error TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    );
    """)
    # Additive migrations preserve existing user databases created before the
    # ingestion lifecycle and content-deduplication fields were introduced.
    if using_postgres():
        cursor.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS content_hash TEXT")
        cursor.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS ingestion_status TEXT NOT NULL DEFAULT 'READY'")
        cursor.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS ingestion_error TEXT")
    else:
        cursor.execute("PRAGMA table_info(documents)")
        doc_columns = {row[1] for row in cursor.fetchall()}
        if "content_hash" not in doc_columns:
            cursor.execute("ALTER TABLE documents ADD COLUMN content_hash TEXT")
        if "ingestion_status" not in doc_columns:
            cursor.execute("ALTER TABLE documents ADD COLUMN ingestion_status TEXT NOT NULL DEFAULT 'READY'")
        if "ingestion_error" not in doc_columns:
            cursor.execute("ALTER TABLE documents ADD COLUMN ingestion_error TEXT")

    # Owner-scoped evidence follow-ups preserve metadata and revision references,
    # not a duplicate corpus. Deleted sources remain visible as stale requests.
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS evidence_requests (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        source_id TEXT NOT NULL,
        source_revision TEXT NOT NULL,
        question TEXT NOT NULL,
        owner_label TEXT NOT NULL,
        due_date TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state IN ('OPEN','REPLY_RECORDED','CLOSED_REVIEWED')),
        reply_summary TEXT NOT NULL DEFAULT '',
        row_version INTEGER NOT NULL DEFAULT 1,
        create_hash TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS evidence_request_ops (
        ticket_id TEXT NOT NULL REFERENCES evidence_requests(id) ON DELETE CASCADE,
        operation_id TEXT NOT NULL,
        request_hash TEXT NOT NULL,
        resulting_version INTEGER NOT NULL,
        PRIMARY KEY (ticket_id, operation_id)
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_evidence_requests_workspace ON evidence_requests(workspace_id, created_at)")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS calendar_handoffs (
        ticket_id TEXT NOT NULL REFERENCES evidence_requests(id) ON DELETE CASCADE,
        request_version INTEGER NOT NULL,
        event_id TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('PENDING_UNKNOWN','CONFIRMED')),
        PRIMARY KEY(ticket_id)
    )
    """)

    # Append-only decisions; one human decision per reviewed request.
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS decision_records (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        ticket_id TEXT NOT NULL REFERENCES evidence_requests(id) ON DELETE CASCADE,
        request_version INTEGER NOT NULL,
        source_id TEXT NOT NULL,
        source_revision TEXT NOT NULL,
        outcome TEXT NOT NULL CHECK(outcome IN ('PROCEED','HOLD','STOP')),
        rationale TEXT NOT NULL,
        next_action TEXT NOT NULL,
        responsible_label TEXT NOT NULL,
        review_date TEXT NOT NULL,
        create_hash TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(workspace_id, ticket_id)
    )
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_decision_records_workspace ON decision_records(workspace_id,created_at)")

    # 3. Document Chunks (Precise passage coordinates)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chunks (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        document_id TEXT NOT NULL,
        chunk_index INTEGER NOT NULL,
        text TEXT NOT NULL,
        location_info TEXT, -- e.g. "Section 2.1", "Row 42", "Page 5"
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
        FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
    );
    """)

    # 4. Knowledge Graph: Entities
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS entities (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        name TEXT NOT NULL,
        normalized_name TEXT NOT NULL,
        entity_type TEXT NOT NULL, -- Person, Org, Product, Project, Metric, Concept, Event
        aliases_json TEXT DEFAULT '[]',
        metadata_json TEXT DEFAULT '{}',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    );
    """)

    # 5. Knowledge Graph: Relationships
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS relationships (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        source_entity_id TEXT NOT NULL,
        target_entity_id TEXT NOT NULL,
        relation_type TEXT NOT NULL, -- founded, mentions, depends_on, contradicts, supports, part_of
        evidence_text TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
        FOREIGN KEY (source_entity_id) REFERENCES entities(id) ON DELETE CASCADE,
        FOREIGN KEY (target_entity_id) REFERENCES entities(id) ON DELETE CASCADE
    );
    """)

    # 6. Claim Graph: Atomic Factual Claims
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS claims (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        document_id TEXT,
        statement TEXT NOT NULL,
        normalized_statement TEXT,
        claim_type TEXT DEFAULT 'FACTUAL',
        status TEXT DEFAULT 'UNRESOLVED', -- SUPPORTED, PARTIALLY_SUPPORTED, CONTRADICTED, UNSUPPORTED, UNRESOLVED
        confidence REAL DEFAULT 0.5,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
        FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
    );
    """)

    # 7. Evidence Graph: First-class Evidentiary Links
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS evidence (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        claim_id TEXT NOT NULL,
        document_id TEXT NOT NULL,
        chunk_id TEXT,
        exact_passage TEXT NOT NULL,
        location_ref TEXT, -- e.g. "Page 3, Paragraph 2", "Row 15, Column 'Revenue'"
        relationship_type TEXT DEFAULT 'SUPPORTS', -- SUPPORTS, CONTRADICTS, QUALIFIES
        strength REAL DEFAULT 0.8,
        explanation TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
        FOREIGN KEY (claim_id) REFERENCES claims(id) ON DELETE CASCADE,
        FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
        FOREIGN KEY (chunk_id) REFERENCES chunks(id) ON DELETE CASCADE
    );
    """)

    # 8. Chronological Timeline Events
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS events (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        document_id TEXT,
        title TEXT NOT NULL,
        date_str TEXT NOT NULL,
        timestamp_val REAL,
        description TEXT,
        location_ref TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
        FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
    );
    """)

    # 9. User-Controlled Semantic Memory & Rules
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS semantic_rules (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        rule_type TEXT NOT NULL, -- term_definition, entity_alias, authority_override, constraint
        rule_key TEXT NOT NULL,
        rule_value TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    );
    """)

    # 10. Data Analyst: Structured Dataset Profiles
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS dataset_profiles (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        document_id TEXT NOT NULL,
        row_count INTEGER NOT NULL,
        col_count INTEGER NOT NULL,
        columns_json TEXT NOT NULL,
        profile_json TEXT NOT NULL,
        insights_json TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
        FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
    );
    """)

    # 11. Chunk Embeddings (lightweight persistent vector store for workspace RAG)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chunk_embeddings (
        chunk_id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        embedding BYTEA NOT NULL,
        dim INTEGER NOT NULL,
        model TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
    );
    """)

    # 12. Generic intelligence-graph projection. Canonical document, claim,
    # evidence, entity and event tables remain the source of truth; these
    # tables only make their evidence-backed relationships queryable as a
    # normalized graph without requiring a separate graph database.
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS graph_nodes (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        node_type TEXT NOT NULL,
        label TEXT NOT NULL,
        reference_type TEXT NOT NULL,
        reference_id TEXT NOT NULL,
        metadata_json TEXT NOT NULL DEFAULT '{}',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
        UNIQUE(workspace_id, reference_type, reference_id)
    );
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS graph_edges (
        id TEXT PRIMARY KEY,
        workspace_id TEXT NOT NULL,
        source_node_id TEXT NOT NULL,
        target_node_id TEXT NOT NULL,
        relation_type TEXT NOT NULL,
        confidence REAL NOT NULL DEFAULT 0.0,
        provenance_type TEXT NOT NULL DEFAULT 'HEURISTIC',
        evidence_document_id TEXT,
        evidence_chunk_id TEXT,
        explanation TEXT NOT NULL DEFAULT '',
        metadata_json TEXT NOT NULL DEFAULT '{}',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
        FOREIGN KEY (source_node_id) REFERENCES graph_nodes(id) ON DELETE CASCADE,
        FOREIGN KEY (target_node_id) REFERENCES graph_nodes(id) ON DELETE CASCADE
    );
    """)

    # Indexes for lightning fast workspace-scoped lookups
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_docs_workspace ON documents(workspace_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_docs_workspace_hash ON documents(workspace_id, content_hash);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chunks_workspace ON chunks(workspace_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_entities_workspace ON entities(workspace_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_claims_workspace ON claims(workspace_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_evidence_claim ON evidence(claim_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_events_workspace ON events(workspace_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_rules_workspace ON semantic_rules(workspace_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_chunk_embeddings_workspace ON chunk_embeddings(workspace_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_graph_nodes_workspace_type ON graph_nodes(workspace_id, node_type);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_graph_nodes_reference ON graph_nodes(workspace_id, reference_type, reference_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_graph_edges_workspace ON graph_edges(workspace_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_graph_edges_source ON graph_edges(workspace_id, source_node_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_graph_edges_target ON graph_edges(workspace_id, target_node_id);")

    conn.commit()


# Backward-compatible alias for callers that referenced the old name.
init_knowledge_schema = ensure_schema
