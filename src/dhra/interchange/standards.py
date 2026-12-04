"""The provenance chain as W3C PROV-O (JSON-LD) and the sources as Dublin Core
(Master section 18).

Both are descriptions: identifiers, checksums, who did what with which tool,
and catalogue statements. No source text, quotation or claim wording is put in,
so they can accompany a publication about material that may not be shared. For
a source not recorded as redistributable, its statements are left out too.
"""

from __future__ import annotations

import hashlib
import json
import re
from xml.sax.saxutils import escape, quoteattr

from dhra import orcid
from dhra.repo import DHRARepo

BASE = "urn:dhra:"
_DC = {"title": "title", "creator": "creator", "date": "date", "place": "coverage", "genre": "type", "language": "language"}
_XML_BAD = re.compile("[^\t\n\r -퟿-�\U00010000-\U0010ffff]")


def _slug(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def prov_jsonld(repo: DHRARepo) -> str:
    events = list(repo.events.read_all())
    projection = repo.projection()
    ids = orcid.known(repo)
    graph: dict[str, dict] = {}

    def agent(name: str, kind: str = "prov:Agent") -> str:
        iri = f"https://orcid.org/{ids[name]}" if name in ids else f"{BASE}agent:{_slug(name)}"
        graph.setdefault(iri, {"@id": iri, "@type": kind, "rdfs:label": name})
        return iri

    for item in projection.items.values():
        a = item.acquisition
        graph[f"{BASE}item:{item.item_id}"] = {
            "@id": f"{BASE}item:{item.item_id}", "@type": "prov:Entity", "dcterms:format": item.media_type,
            "dhra:sha256": item.blob_sha256, "dhra:acquisitionMethod": a.method, "dhra:accessBasis": a.access_basis,
            "prov:generatedAtTime": {"@value": a.retrieved_at.isoformat(), "@type": "xsd:dateTime"},
            **({"dcterms:license": a.licence_id} if a.licence_id else {}),
        }
    for rep in projection.representations.values():
        source = f"{BASE}rep:{rep.parent_rep_id}" if rep.parent_rep_id else f"{BASE}item:{rep.item_id}"
        graph[f"{BASE}rep:{rep.rep_id}"] = {
            "@id": f"{BASE}rep:{rep.rep_id}", "@type": "prov:Entity", "dhra:kind": rep.kind,
            "dhra:sha256": hashlib.sha256(rep.text.encode("utf-8")).hexdigest(),
            "prov:wasDerivedFrom": {"@id": source},
            "prov:wasAttributedTo": {"@id": agent(f"{rep.producer} {rep.producer_version}", "prov:SoftwareAgent" if rep.producer != "manual" else "prov:Agent")},
        }
    for e in events:
        if e["type"] == "model.invoked":
            iri = f"{BASE}activity:{e['seq']}"
            graph[iri] = {"@id": iri, "@type": "prov:Activity", "rdfs:label": e.get("purpose", ""),
                          "dhra:promptSha256": e.get("prompt_sha256", ""),
                          "prov:endedAtTime": {"@value": e["ts"], "@type": "xsd:dateTime"},
                          "prov:wasAssociatedWith": {"@id": agent(e.get("model", "unknown model"), "prov:SoftwareAgent")}}
        elif e["type"] == "claim.assessed":
            iri = f"{BASE}claim:{_slug(e['claim_id'])}"
            claim = projection.claims.get(e["claim_id"])
            if claim is None:
                continue
            cited = sorted({l.rep_id for l in (*claim.supporting, *claim.contradicting, *claim.negating)})
            graph[iri] = {"@id": iri, "@type": "prov:Entity", "dhra:status": claim.status.value,
                          "prov:wasDerivedFrom": [{"@id": f"{BASE}rep:{r}"} for r in cited]}
            if e.get("actor"):
                graph[iri]["prov:wasAttributedTo"] = {"@id": agent(e["actor"])}
    for name in ids:
        agent(name, "prov:Person")
    return json.dumps({"@context": {"prov": "http://www.w3.org/ns/prov#", "dcterms": "http://purl.org/dc/terms/",
                                    "rdfs": "http://www.w3.org/2000/01/rdf-schema#", "xsd": "http://www.w3.org/2001/XMLSchema#",
                                    "dhra": f"{BASE}terms:"},
                       "@graph": list(graph.values())}, ensure_ascii=False, indent=1)


def dublin_core(repo: DHRARepo) -> str:
    projection = repo.projection()
    ids = orcid.known(repo)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<records xmlns:dc="http://purl.org/dc/elements/1.1/">']

    def element(name: str, value: str, attributes: str = "") -> str:
        return f"    <dc:{name}{attributes}>{escape(_XML_BAD.sub('', value))}</dc:{name}>"

    for item_id in projection.active_item_ids():
        item = projection.items[item_id]
        a = item.acquisition
        shared = a.redistributable is True
        out.append(f"  <record id={quoteattr(item_id)}>")
        out.append(element("identifier", f"{BASE}item:{item_id}"))
        out.append(element("format", item.media_type))
        out.append(element("rights", a.licence_id or f"access basis: {a.access_basis}; redistribution not established" if not shared else a.licence_id or "redistributable"))
        if shared:
            out.append(element("source", a.original_reference or a.source_id))
            for assertion_id in projection.assertions_by_item.get(item_id, []):
                s = projection.assertions[assertion_id]
                if s.predicate in _DC:
                    value = s.original_expression or s.value
                    out.append(element(_DC[s.predicate], value))
                    if s.predicate == "creator" and value in ids:
                        out.append(element("creator", f"https://orcid.org/{ids[value]}"))
        out.append("  </record>")
    out.append("</records>")
    return "\n".join(out) + "\n"
