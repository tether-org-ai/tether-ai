-- The single admin and their sign-in sessions (SDD 11.2.5, FR-AUTH-01..07).
CREATE TABLE admin (
  id INTEGER PRIMARY KEY CHECK (id = 1),  -- at most one row: one admin
  username TEXT NOT NULL,
  password_hash TEXT NOT NULL,            -- Argon2id encoded hash, never the password
  created_at TEXT NOT NULL,
  password_changed_at TEXT NOT NULL
);
CREATE TABLE auth_sessions (
  id_hash TEXT PRIMARY KEY,               -- sha256 of the cookie value, never the value
  created_at TEXT NOT NULL,
  last_seen_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  user_agent TEXT,
  client_addr TEXT
);
CREATE INDEX auth_sessions_by_expiry ON auth_sessions(expires_at);
