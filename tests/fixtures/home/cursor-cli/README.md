# Cursor CLI and Cursor fixtures

`cursor-cli/2.0.21/` holds sessions of the real Cursor CLI 2.0.21. They were made in a container without a network, with
an empty home, no login and a scripted model (see `docs/formats/cursor.md`). They hold text, thinking, tool calls that
worked and failed, a picture, a to-do list, a second model, a fork, a sub-agent and a compaction; one is marked archived.
Cursor's own prompts were replaced by short texts and the paths changed, and every content hash was made again.

`cursor/3.35.11/` is **built, not recorded**: the same messages in the tables and rows of the desktop app, as the report
describes them. One chat's messages are missing on purpose (only its text mirror is left), one is archived, one was never
used, and one is a sub-agent.

The CLI's `auth.json` is built too, in the shape of a sign-in through Cursor.

Every secret is a planted value. Do not edit the databases by hand.
