-- Where an imported session came from (SDD 9.5, FR-SHR-06). It lives here and not in index.db so it survives an
-- index rebuild; the scanner copies shared_by and shared_at into the session's row.
CREATE TABLE shared_imports (
  session_key TEXT PRIMARY KEY,        -- the key the index gives the new session
  package_id TEXT NOT NULL,
  shared_by TEXT NOT NULL,
  shared_at TEXT NOT NULL,
  source_agent TEXT NOT NULL,
  repo_key TEXT,
  commit_sha TEXT,
  operation_id TEXT REFERENCES operations(id),
  imported_at TEXT NOT NULL
);
CREATE INDEX shared_imports_by_operation ON shared_imports(operation_id);
CREATE INDEX shared_imports_by_package ON shared_imports(package_id);
