-- Which session a transfer made from which (SDD 9.2, FR-SES-11), so sending the same session again updates the session
-- that was made instead of making a second one. One row for each applied transfer or update; undoing one removes its
-- row, so the earlier row is the answer again. It lives here and not in index.db so an index rebuild does not lose it.
CREATE TABLE transfers (
  operation_id TEXT PRIMARY KEY REFERENCES operations(id),
  source_key TEXT NOT NULL,            -- the session that was sent
  target_profile_id TEXT NOT NULL,     -- where it was sent
  target_key TEXT NOT NULL,            -- the session made there
  content_hash TEXT NOT NULL,          -- of the transcript as Tether.ai wrote it: a different one means it was continued
  transferred_at TEXT NOT NULL
);
CREATE INDEX transfers_by_source ON transfers(source_key, target_profile_id, transferred_at);
