# What comes after v0.1.0

Agreed with the maintainer on 17 December 2026.

## Intent

Version 0.2 lets people change and move their sessions without ever losing one. It is release R2 of the SRS
(section 12), built as the design document describes (SDD 20.2). This note records only the order of the work.

## Order

1. **Close v0.1.0.** Tick the map and the roadmap.
2. **Release 0.1.1.** Read compacted Claude sessions in full. v0.1.0 follows `parentUuid` only, so everything
   before the latest compaction is missing from the viewer and the export. The tests get a compacted session.
3. **Write the v0.2 implementation map.** Codex reading comes first, then the safety engine (plans, snapshots,
   journal, undo), then one write feature at a time.

## Goals

- No write feature is built on a reader that loses history.
- Codex stays in v0.2, both for reading and for the two-way transfer with Claude Code.

## Not goals

- The other agents' read adapters (Cursor, OpenCode, Antigravity, Copilot). They stay read-only in v0.2, so they
  do not block it.
- A new design for the write side. The SRS and the SDD already have one.

## Approaches

| Approach | For | Against |
| --- | --- | --- |
| Codex reading first, then v0.2 as specified (chosen) | Moving work between agents ships in v0.2; no requirement changes | Writes arrive later; needs real Codex test sessions |
| v0.2 for Claude only, Codex and transfer later | Writes arrive sooner | Drops the transfer between agents and changes the SRS |

The first was chosen by the maintainer.

## Needs from the maintainer

- Real Codex test sessions, as listed in `docs/formats/test-sessions.md`.
- The go-ahead for each release.

## Left to the map

- Whether Codex reading ships as its own 0.1.x release or inside 0.2.0.
