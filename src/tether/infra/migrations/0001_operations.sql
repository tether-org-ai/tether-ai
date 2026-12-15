-- The journal of every change Tether.ai makes to agent files (SDD 8.5).
CREATE TABLE operations (
  id TEXT PRIMARY KEY,                -- ULID: sorts by time
  kind TEXT NOT NULL,
  title TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('applying', 'applied', 'failed', 'rolled_back', 'undone')),
  plan_json TEXT NOT NULL,
  snapshot_id TEXT,
  result_json TEXT,
  error TEXT,
  undo_of TEXT REFERENCES operations(id),
  started_at TEXT NOT NULL,
  finished_at TEXT
);
CREATE INDEX operations_by_time ON operations(started_at DESC);
