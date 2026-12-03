"""Which configured server models a signed-in person may use."""

from __future__ import annotations

import os
from typing import Any

from dhra.web.import_routes import is_admin
from dhra.web.oidc import Provider, membership_gate


def may_use(model_id: str, account: Any, providers: dict[str, Provider], environ: dict[str, str] | None = None) -> bool:
    """DHRA_MEMBERS_ONLY_MODELS: ids from DHRA_LLM_MODELS / DHRA_OCR_MODELS
    (`default` is the DHRA_GLM_* model) reserved for accounts connected to a
    sign-in that checks institutional membership, and for administrators.
    Unlisted models, and everything when the variable is unset, stay open to
    whoever may use the site."""
    env = os.environ if environ is None else environ
    reserved = {m.strip() for m in env.get("DHRA_MEMBERS_ONLY_MODELS", "").split(",") if m.strip()}
    if model_id not in reserved:
        return True
    return account is not None and (bool(membership_gate(account.identities, providers)) or is_admin(account, environ))
