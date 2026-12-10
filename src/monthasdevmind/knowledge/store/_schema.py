"""The approved SQLite v1 schema. No connections are opened here."""

APPLICATION_ID = 0x4D444D4B
MAX_DATABASE_BYTES = 1024**3

DDL = (
    """CREATE TABLE store_meta (
        singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
        repository_id TEXT NOT NULL,
        store_id TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK(revision >= 0),
        policy_fingerprint TEXT NOT NULL,
        alias_schema INTEGER NOT NULL CHECK(alias_schema = 1)
    ) STRICT""",
    """CREATE TABLE embedding_spaces (
        space_id INTEGER PRIMARY KEY,
        provider TEXT NOT NULL,
        model TEXT NOT NULL,
        version TEXT NOT NULL,
        dimension INTEGER NOT NULL CHECK(dimension BETWEEN 1 AND 2048),
        normalization TEXT NOT NULL,
        UNIQUE(provider, model, version, dimension, normalization),
        UNIQUE(space_id, dimension)
    ) STRICT""",
    """CREATE TABLE documents (
        path TEXT PRIMARY KEY COLLATE BINARY CHECK(length(CAST(path AS BLOB)) BETWEEN 1 AND 4096),
        alias_key TEXT NOT NULL UNIQUE COLLATE BINARY,
        content_hash TEXT NOT NULL,
        size_bytes INTEGER NOT NULL CHECK(size_bytes BETWEEN 0 AND 1048576),
        pipeline_fingerprint TEXT NOT NULL,
        generation INTEGER NOT NULL CHECK(generation > 0),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        language TEXT,
        strategy TEXT,
        fallback_reason TEXT,
        chunk_count INTEGER NOT NULL CHECK(chunk_count BETWEEN 0 AND 10000),
        symbol_count INTEGER NOT NULL CHECK(symbol_count BETWEEN 0 AND 32768),
        space_id INTEGER REFERENCES embedding_spaces(space_id),
        metadata TEXT NOT NULL CHECK(length(CAST(metadata AS BLOB)) BETWEEN 2 AND 16384),
        UNIQUE(path, generation),
        UNIQUE(path, generation, space_id)
    ) STRICT""",
    """CREATE TABLE symbols (
        path TEXT NOT NULL,
        generation INTEGER NOT NULL,
        symbol_index INTEGER NOT NULL CHECK(symbol_index >= 0),
        parent_index INTEGER CHECK(parent_index >= 0 AND parent_index < symbol_index),
        symbol_name TEXT NOT NULL,
        symbol_kind TEXT NOT NULL,
        start_offset INTEGER NOT NULL,
        end_offset INTEGER NOT NULL,
        start_line INTEGER NOT NULL,
        end_line INTEGER NOT NULL,
        header_end_offset INTEGER NOT NULL,
        doc_start_offset INTEGER,
        doc_end_offset INTEGER,
        doc_start_line INTEGER,
        doc_end_line INTEGER,
        PRIMARY KEY(path, generation, symbol_index),
        FOREIGN KEY(path, generation) REFERENCES documents(path, generation) ON DELETE CASCADE,
        FOREIGN KEY(path, generation, parent_index)
            REFERENCES symbols(path, generation, symbol_index) ON DELETE CASCADE
    ) STRICT""",
    """CREATE TABLE chunks (
        chunk_id TEXT PRIMARY KEY COLLATE BINARY,
        path TEXT NOT NULL,
        generation INTEGER NOT NULL,
        ordinal INTEGER NOT NULL CHECK(ordinal >= 0),
        start_offset INTEGER NOT NULL CHECK(start_offset >= 0),
        end_offset INTEGER NOT NULL CHECK(end_offset > start_offset),
        content TEXT NOT NULL CHECK(length(CAST(content AS BLOB)) BETWEEN 1 AND 1048576),
        content_hash TEXT NOT NULL,
        start_line INTEGER,
        end_line INTEGER,
        symbol_index INTEGER,
        UNIQUE(path, generation, ordinal),
        UNIQUE(path, generation, chunk_id, content_hash),
        FOREIGN KEY(path, generation) REFERENCES documents(path, generation) ON DELETE CASCADE,
        FOREIGN KEY(path, generation, symbol_index)
            REFERENCES symbols(path, generation, symbol_index) ON DELETE CASCADE
    ) STRICT""",
    """CREATE TABLE vectors (
        chunk_id TEXT PRIMARY KEY,
        path TEXT NOT NULL,
        generation INTEGER NOT NULL,
        content_hash TEXT NOT NULL,
        space_id INTEGER NOT NULL,
        dimension INTEGER NOT NULL,
        codec_version INTEGER NOT NULL CHECK(codec_version = 1),
        payload BLOB NOT NULL CHECK(length(payload) = 8 * dimension),
        FOREIGN KEY(path, generation, chunk_id, content_hash)
            REFERENCES chunks(path, generation, chunk_id, content_hash) ON DELETE CASCADE,
        FOREIGN KEY(path, generation, space_id)
            REFERENCES documents(path, generation, space_id) ON DELETE CASCADE,
        FOREIGN KEY(space_id, dimension) REFERENCES embedding_spaces(space_id, dimension)
    ) STRICT""",
)

EXPECTED_SCHEMA = {ddl.split()[2]: ddl for ddl in DDL}
