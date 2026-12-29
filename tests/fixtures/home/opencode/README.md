# OpenCode fixtures

`2.5.1/` holds the database of real OpenCode 2.5.1 sessions. They were made in a container without a network, with an
empty home and a scripted model, and then made anonymous with `tether dev scrub` (see `docs/formats/opencode.md`). They
hold text, reasoning, tool calls that worked and failed, an image, a sub-agent, a fork, compactions, a model switch, an
archived session and an MCP call. No login was ever made: the `credential` table and the other secret tables are empty.
`opencode.jsonc` and the skill are written by hand, with a planted value in place of each secret.

Do not edit the database by hand; to add data, scrub more.
