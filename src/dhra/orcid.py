"""ORCID iDs for the people named in a store, checked by their check digit
(ISO 7064 mod 11-2). Nothing is looked up at orcid.org: that the iD belongs to
the person is their own statement."""

from __future__ import annotations

import re

from dhra.repo import DHRARepo


def clean(value: str) -> str:
    """"0000-0002-1825-0097" from an iD or its https://orcid.org/ address."""
    text = re.sub(r"^https?://(www\.)?orcid\.org/", "", value.strip(), flags=re.IGNORECASE).rstrip("/").upper()
    digits = text.replace("-", "")
    if not re.fullmatch(r"\d{15}[\dX]", digits):
        raise ValueError("An ORCID iD has the form 0000-0002-1825-0097.")
    total = 0
    for d in digits[:15]:
        total = (total + int(d)) * 2
    check = (12 - total % 11) % 11
    if digits[15] != ("X" if check == 10 else str(check)):
        raise ValueError("The check digit of this ORCID iD is wrong.")
    return "-".join(digits[i:i + 4] for i in range(0, 16, 4))


def record(repo: DHRARepo, *, person: str, value: str, actor: str) -> str:
    person = " ".join(person.split())
    if not person or len(person) > 200:
        raise ValueError("A name is needed.")
    iD = clean(value) if value.strip() else ""  # empty takes it back
    repo.events.append("person.identified", person=person, orcid=iD, actor=actor)
    return iD


def known(repo: DHRARepo) -> dict[str, str]:
    out: dict[str, str] = {}
    for e in repo.events.read_all():
        if e["type"] == "person.identified":
            out[e["person"]] = e["orcid"]
    return {k: v for k, v in out.items() if v}
