"""Which profile names the account of a session: the one shown for it, and the one the account filter and facet match.

The transcripts of every account sit in one config folder, so the folder's own profile (and its current login) says
little about who ran a session. The account of a session is, in this order:

1. the Claude Desktop account whose folder lists it (if several list it, the one that also ran it, then the first);
2. the account the transcript names as having run it (`account_uuid`), through a profile of that account;
3. the profile that holds the transcript.

A label given to one profile of an account names the account on its other profiles too.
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


def unnamed_account(profile: str) -> str:
    """SQL for the name of the profile aliased `profile` when nothing names its account (no e-mail, display name or
    label, but an account uuid): "Desktop account", or "Account" for a folder of another kind, and the uuid's first 8
    characters. NULL otherwise."""
    return (
        f"CASE WHEN {profile}.email IS NULL AND {profile}.display_name IS NULL AND {profile}.account_uuid IS NOT NULL "
        f"AND {label_of(profile)} IS NULL THEN "
        f"CASE {profile}.kind WHEN 'desktop-account' THEN 'Desktop account ' ELSE 'Account ' END "
        f"|| substr({profile}.account_uuid, 1, 8) END"
    )


def facet_name(profile: str) -> str:
    """SQL for what the account filter shows for the profile aliased `profile`: "label · e-mail" (the display name when
    there is no label), or the unnamed account's short id. NULL when the filter's own value, the e-mail, says it all."""
    who = f"coalesce({label_of(profile)}, {profile}.display_name)"
    return (
        f"CASE WHEN {profile}.email IS NOT NULL AND {who} IS NOT NULL THEN {who} || ' · ' || {profile}.email "
        f"ELSE {unnamed_account(profile)} END"
    )


def label_of(profile: str) -> str:
    """SQL for the label of the profile aliased `profile`, or of another profile of the same account."""
    return (
        f"coalesce({profile}.label, (SELECT x.label FROM profiles x WHERE x.account_uuid = {profile}.account_uuid "  # noqa: S608 - an alias written in this package
        "AND x.label IS NOT NULL ORDER BY x.id LIMIT 1))"
    )
