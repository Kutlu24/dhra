"""Who may use the institution's own models.

University hardware is not open to the public: members of the institution
(an account connected to a sign-in that checks affiliation), administrators
and academic accounts the operator has admitted. A model counts as
institutional when the operator declares it so, or when it is served from an
institutional host -- so forgetting the declaration does not open it.
"""

from __future__ import annotations

import os
from typing import Any
from urllib.parse import urlparse

DEFAULT_HOSTS = "unibe.ch"


def institutional(base_url: str = "", location: str = "", environ: dict[str, str] | None = None) -> bool:
    env = os.environ if environ is None else environ
    if location == "institutional":
        return True
    host = (urlparse(base_url or "").hostname or "").lower()
    domains = [d.strip().lower().lstrip(".") for d in (env.get("DHRA_INSTITUTIONAL_HOSTS") or DEFAULT_HOSTS).split(",") if d.strip()]
    return any(host == d or host.endswith("." + d) for d in domains)


def is_academic(account: Any, providers: dict, environ: dict[str, str] | None = None) -> bool:
    from dhra.web.import_routes import is_admin
    from dhra.web.oidc import membership_gate

    if account is None:
        return False
    return bool(getattr(account, "academic", False) or membership_gate(account.identities, providers)) or is_admin(
        account, os.environ if environ is None else environ)
