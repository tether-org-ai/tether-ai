"""Which profile names the account of a session: the one shown for it, and the one the account filter and facet match.

The transcripts of every account sit in one config folder, so the folder's own profile (and its current login) says
little about who ran a session. The account of a session is, in this order:

1. the Claude Desktop account whose folder lists it (if several list it, the one that also ran it, then the first);
2. the account the transcript names as having run it (`account_uuid`), through a profile of that account;
3. the profile that holds the transcript.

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
