"""Who is using DHRA: student, researcher or educator. A role changes what the home page puts first, nothing else.

No page, route or permission depends on it: every role can open every page, and the menu is the same for all. A role is a
presentation preference, kept in a cookie and, for a signed-in account, with the account. Only these three values are
ever accepted.

Each path is a list of (page, translation key) in the order a person in that role usually needs it. The pages must exist
(a test opens every one).
"""

from __future__ import annotations

ROLES = ("student", "researcher", "educator")

PATHS: dict[str, tuple[tuple[str, str], ...]] = {
    "student": (
        ("/ingest", "roles.step_add_source"),
        ("/chat", "roles.step_ask"),
        ("/evidence", "roles.step_search"),
        ("/support", "roles.step_check"),
        ("/claims", "roles.step_claims"),
        ("/teaching", "roles.step_exercises"),
    ),
    "researcher": (
        ("/sources", "roles.step_sources"),
        ("/discovery", "roles.step_discover"),
        ("/review", "roles.step_screen"),
        ("/claims", "roles.step_claims"),
        ("/table", "roles.step_table"),
        ("/flow", "roles.step_flow"),
        ("/standards", "roles.step_export"),
    ),
    "educator": (
        ("/teaching", "roles.step_exercises"),
        ("/presentation", "roles.step_slides"),
        ("/projects", "roles.step_share"),
        ("/ingest", "roles.step_add_source"),
        ("/support", "roles.step_check"),
        ("/claims", "roles.step_examples"),
    ),
}


def normalize(value: object) -> str:
    """The role if it is one of the three, else the empty string."""
    text = value.strip().lower() if isinstance(value, str) else ""
    return text if text in ROLES else ""
