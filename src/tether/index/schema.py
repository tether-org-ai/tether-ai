"""index.db schema (SDD 7.1). It is a cache: a version mismatch deletes the file and rebuilds it, so there are
no migrations."""

SCHEMA_VERSION = 12  # 12: where a session's text is; 11: shared history; 10: the preview is the latest message

PRAGMAS = (
    "PRAGMA busy_timeout = 30000",  # the scan, the watcher and requests share the file; wait for each other. First,
    # so that the statements below wait too when another process (the server, a command) has the file
    "PRAGMA journal_mode = WAL",
    "PRAGMA synchronous = NORMAL",  # a cache: speed over durability
    "PRAGMA foreign_keys = ON",
)

TABLES = (
    "CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
    """CREATE TABLE profiles (
      id TEXT PRIMARY KEY, agent TEXT NOT NULL, kind TEXT NOT NULL, root TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
      account_uuid TEXT, org_uuid TEXT, email TEXT, display_name TEXT, org_name TEXT,
      agent_version TEXT, writable INTEGER NOT NULL DEFAULT 0, detected_at TEXT NOT NULL)""",
    """CREATE TABLE sessions (
      key TEXT PRIMARY KEY, agent TEXT NOT NULL, profile_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
      native_id TEXT NOT NULL, title TEXT, cwd TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
      message_count INTEGER NOT NULL, size_bytes INTEGER NOT NULL, est_tokens INTEGER,
      preview TEXT,               -- the latest message, on one line, at most 160 characters
      models TEXT NOT NULL,       -- JSON array
      surfaces TEXT NOT NULL,     -- JSON array, in order of first use
      account_uuid TEXT, archived INTEGER NOT NULL DEFAULT 0,
      listed_in TEXT NOT NULL,    -- JSON array of profile ids (Desktop accounts that list the session)
      history_profiles TEXT NOT NULL DEFAULT '[]',  -- JSON array of profile ids that share the history it is in
      sources TEXT NOT NULL,      -- JSON array of SessionSource
      fingerprint TEXT NOT NULL, hidden INTEGER NOT NULL DEFAULT 0,
      shared_by TEXT, shared_at TEXT,
      indexed_at TEXT NOT NULL)""",
    "CREATE INDEX sessions_by_updated ON sessions(updated_at DESC)",
    "CREATE INDEX sessions_by_profile ON sessions(profile_id, updated_at DESC)",
    "CREATE INDEX sessions_by_cwd ON sessions(cwd)",
    """CREATE VIRTUAL TABLE messages_fts USING fts5(
      text, session_key UNINDEXED, message_id UNINDEXED, role UNINDEXED, ts UNINDEXED,
      tokenize = 'unicode61 remove_diacritics 2')""",
    # Which rows of messages_fts are a session's. That table can only be searched by its text, so finding them by
    # session_key would read all of it, and a scan has to for every session.
    """CREATE TABLE message_rows (
      session_key TEXT PRIMARY KEY, first_row INTEGER NOT NULL, last_row INTEGER NOT NULL)""",
    "CREATE INDEX message_rows_by_last ON message_rows(last_row)",
    """CREATE TABLE skills (
      key TEXT PRIMARY KEY, agent TEXT NOT NULL, profile_id TEXT NOT NULL, scope TEXT NOT NULL, project TEXT,
      name TEXT NOT NULL, description TEXT, path TEXT NOT NULL, content_hash TEXT NOT NULL,
      plugin TEXT, place TEXT,    -- for a plugin's skill: the plugin, and the folder its column stands for
      indexed_at TEXT NOT NULL)""",
    """CREATE TABLE mcp_entries (
      key TEXT PRIMARY KEY, agent TEXT NOT NULL, profile_id TEXT NOT NULL, scope TEXT NOT NULL, project TEXT,
      source TEXT NOT NULL, name TEXT NOT NULL, transport TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
      plugin TEXT, place TEXT,    -- for a plugin's server: the plugin, and the folder its column stands for
      spec_masked TEXT NOT NULL, spec_hash TEXT NOT NULL, indexed_at TEXT NOT NULL)""",
)
