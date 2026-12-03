"""Which configured server models a signed-in person may use."""

from __future__ import annotations

import os
from typing import Any

from dhra.institution import institutional, is_academic
from dhra.web.oidc import Provider


def may_use(model_id: str, account: Any, providers: dict[str, Provider], environ: dict[str, str] | None = None, *,
            base_url: str = "", location: str = "", single_user: bool = False) -> bool:
    """Institutional models (see dhra.institution) are for academic accounts
    only; DHRA_MEMBERS_ONLY_MODELS reserves further ids (from DHRA_LLM_MODELS /
    DHRA_OCR_MODELS, `default` being the DHRA_GLM_* model) the same way.
    Everything else stays open to whoever may use the site. `single_user`: an
    installation without accounts, used by the person who runs it."""
    env = os.environ if environ is None else environ
    reserved = {m.strip() for m in env.get("DHRA_MEMBERS_ONLY_MODELS", "").split(",") if m.strip()}
    if model_id not in reserved and not institutional(base_url, location, env):
        return True
    return single_user or is_academic(account, providers, env)
