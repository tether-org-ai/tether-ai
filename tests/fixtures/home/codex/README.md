# Codex fixtures

`0.177.4/` holds two real Codex CLI 0.177.4 sessions, run in a throwaway folder and made anonymous with
`tether dev scrub` (see `docs/formats/codex.md`), with their `session_index.jsonl` names. The system prompt and the
`world_state` snapshots are emptied. `config.toml` and the skill are written by hand. Neither session has a tool call
(task 10.1.1 of the v0.2 map); the reader's tool handling is tested with hand-built records.

Do not edit the sessions by hand; to add data, scrub more.
