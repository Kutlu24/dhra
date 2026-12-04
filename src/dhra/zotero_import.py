"""Reading a Zotero library (read-only, one request, the key is not kept)."""

from __future__ import annotations

import re

import requests

from dhra.interchange.zotero import from_zotero_item
from dhra.repo import DHRARepo

API = "https://api.zotero.org"
LIMIT = 50


class ZoteroError(Exception):
    pass


def fetch_items(library_type: str, library_id: str, api_key: str, *, start: int = 0, session: requests.Session | None = None) -> list[dict]:
    if library_type not in ("users", "groups") or not re.fullmatch(r"\d{1,12}", library_id):
        raise ZoteroError("Give a numeric Zotero library id.")
    if api_key and not re.fullmatch(r"[A-Za-z0-9]{10,64}", api_key):
        raise ZoteroError("This does not look like a Zotero API key.")
    headers = {"Zotero-API-Version": "3", **({"Zotero-API-Key": api_key} if api_key else {})}
    try:
        resp = (session or requests.Session()).get(f"{API}/{library_type}/{library_id}/items/top", headers=headers, timeout=30,
                                                   allow_redirects=False, params={"limit": LIMIT, "start": max(0, start), "format": "json"})
        resp.raise_for_status()
        rows = resp.json()
        return [row["data"] for row in rows]
    except requests.exceptions.RequestException as exc:
        status = getattr(exc.response, "status_code", None)
        raise ZoteroError(f"Zotero did not answer ({'HTTP ' + str(status) if status else type(exc).__name__}).") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise ZoteroError("Zotero sent an unexpected reply.") from exc


def import_items(repo: DHRARepo, items: list[dict], *, library: str, room=lambda size: None) -> tuple[int, int]:
    """(added, already there). Each record becomes a source whose text is its
    title and abstract -- bibliography, not the work itself."""
    known = {i.acquisition.original_reference for i in repo.projection().items.values()}
    added = skipped = 0
    for data in items:
        if data.get("itemType") in ("note", "attachment", "annotation"):
            continue
        reference = f"zotero://{library}/{str(data.get('key', ''))[:20]}"
        if reference in known:
            skipped += 1
            continue
        text = "\n\n".join(str(data[k])[:20_000] for k in ("title", "abstractNote") if data.get(k))
        if not text:
            continue
        if room(len(text.encode())) is not None:
            break
        item_id = repo.acquire_item(text.encode("utf-8"), source_id="zotero", method="zotero_import", access_basis="unknown",
                                    media_type="text/plain", original_reference=reference)
        repo.create_representation(item_id=item_id, kind="bibliographic_record", producer="zotero", producer_version="api-v3", text=text)
        for assertion in from_zotero_item(data, asserted_by=f"zotero:{library}"):
            repo.add_assertion(subject_item_id=item_id, **{**assertion, "value": str(assertion["value"])[:500],
                                                           "original_expression": str(assertion["original_expression"])[:500]})
        known.add(reference)
        added += 1
    return added, skipped
