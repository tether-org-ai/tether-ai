"""Which profile names the account of a session: the one shown for it, and the one the account filter and facet match.

The transcripts of every account sit in one config folder, so the folder's own profile (and its current login) says
little about who ran a session. The account of a session is, in this order:

1. the Claude Desktop account whose folder lists it (if several list it, the one that also ran it, then the first);
2. the account the transcript names as having run it (`account_uuid`), through a profile of that account;
3. the profile that holds the transcript.

Claude Desktop's own list holds only the first kind, so the account filter keeps the two apart (`ACCOUNT_FACETS`): a
Desktop account offers exactly the sessions it lists, and the rest are offered under their Claude Code folder.

The name shown for it is the profile's `title` (`account_titles`): the account's own name, or `Account1`, `Account2`...
"""

# The sessions table `s` is named only in WHERE clauses: SQLite before 3.41 (Debian 12's, the Docker image's)
# refuses a column of an outer query inside a subquery's ORDER BY.
RESOLVED_PROFILE = """coalesce(
    (SELECT q.id FROM json_each(s.listed_in) j JOIN profiles q ON q.id = j.value
       WHERE q.account_uuid IS s.account_uuid ORDER BY j.key LIMIT 1),
    (SELECT q.id FROM json_each(s.listed_in) j JOIN profiles q ON q.id = j.value ORDER BY j.key LIMIT 1),
    (SELECT q.id FROM profiles q WHERE s.account_uuid IS NOT NULL AND q.account_uuid = s.account_uuid
       ORDER BY (q.email IS NULL), (q.kind != 'config-dir'), q.id LIMIT 1),
    s.profile_id)"""
"""SQL for the id of the profile naming a session's account, for a query that names the sessions table `s`."""


def facet_name(profile: str) -> str:
    """SQL for what the account filter shows for the profile aliased `profile`: "title · e-mail", or the title alone
    when the account has no e-mail on file."""
    return (
        f"CASE WHEN {profile}.email IS NOT NULL THEN {profile}.title || ' · ' || {profile}.email "
        f"ELSE {profile}.title END"
    )


IN_DESKTOP = "EXISTS (SELECT 1 FROM json_each(s.listed_in) j JOIN profiles q ON q.id = j.value)"
"""SQL that is true of a session some Claude Desktop account lists, for a query that names the sessions table `s`."""

HELD_BY = (
    "(EXISTS (SELECT 1 FROM json_each(s.listed_in) j WHERE j.value = ?) "  # noqa: S608 - fixed fragments
    "OR (? IN (SELECT s.profile_id UNION SELECT h.value FROM json_each(s.history_profiles) h) "
    f"AND NOT {IN_DESKTOP}))"
)
"""SQL for the sessions counted under one profile id (given twice): those a Desktop account lists, or those of a folder
that no Desktop account lists. A session of a shared history counts for every folder that shares it."""

_OTHER_AGENTS = "(SELECT DISTINCT agent FROM profiles WHERE kind = 'desktop-account')"


def _folder_row(profile: str, folder: str) -> str:
    """The account filter's value and name of a session in a config folder: `profile` is the alias of the profile that
    names its account, `folder` the SQL for the folder's profile id."""
    return (
        f"CASE WHEN d.agent IS NULL THEN coalesce({profile}.email, {profile}.display_name, {folder}) "
        f"ELSE {folder} END, "
        f"CASE WHEN d.agent IS NULL THEN {facet_name(profile)} "
        f"WHEN {folder} = 'claude:~/.claude' THEN 'Claude Code' "
        f"ELSE 'Claude Code · ' || substr({folder}, length(s.agent) + 2) END"
    )


ACCOUNT_FACETS = f"""
    SELECT s.key, q.id AS value, {facet_name("q")} AS name
      FROM sessions s, json_each(s.listed_in) j JOIN profiles q ON q.id = j.value
      WHERE s.hidden = 0 AND s.archived = 0
    UNION ALL
    SELECT s.key, {_folder_row("p", "s.profile_id")}
      FROM sessions s JOIN profiles p ON p.id = {RESOLVED_PROFILE}
      LEFT JOIN {_OTHER_AGENTS} d ON d.agent = s.agent
      WHERE s.hidden = 0 AND s.archived = 0 AND s.history_profiles = '[]' AND NOT {IN_DESKTOP}
    UNION ALL
    SELECT s.key, {_folder_row("p", "p.id")}
      FROM sessions s, json_each(s.history_profiles) h JOIN profiles p ON p.id = h.value
      LEFT JOIN {_OTHER_AGENTS} d ON d.agent = s.agent
      WHERE s.hidden = 0 AND s.archived = 0 AND NOT {IN_DESKTOP}"""  # noqa: S608 - fixed fragments
"""SQL for the account filter's value and name of each session the list shows: one row per Desktop account that lists
it, else one row, or one for each folder that shares its history. Only Claude has Desktop accounts; the sessions of
another agent go by the account's e-mail or name."""
