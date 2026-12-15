"""Recorded transmission links between sources: which source says it came from which.

A link is only what the store already records: a source whose recorded provenance (`original_reference`) names another
source of this store by its id. Nothing is inferred from similar wording. A chain is followed from a source towards what
it names, and ends safely: at a source that names nothing ("end of recorded chain", which does not mean it is a primary
source), at a loop, or at a reference to a source that is not in this store. Explicit `references` can be given for
callers that know the links from elsewhere.
"""

from __future__ import annotations

END = "end of recorded chain"
LOOP = "loop"
MISSING = "source not in this store"


def recorded_references(projection, item_ids: list[str]) -> dict[str, str]:
    """{item_id: the id of another source in the store that its provenance names}. The first by id if several."""
    known = sorted(projection.items)
    found = {}
    for item_id in item_ids:
        reference = projection.items[item_id].acquisition.original_reference or ""
        named = [other for other in known if other != item_id and other in reference]
        if named:
            found[item_id] = named[0]
    return found


def transmission_chains(projection, item_ids: list[str], references: dict[str, str] | None = None) -> dict[str, dict]:
    references = recorded_references(projection, item_ids) if references is None else references
    chains = {}
    for item_id in sorted(item_ids):
        chain, end, current = [item_id], END, item_id
        while current in references:
            nxt = references[current]
            if nxt in chain:
                end = LOOP
                break
            if nxt not in projection.items:
                end = MISSING
                break
            chain.append(nxt)
            current = nxt
        chains[item_id] = {"chain": chain, "end": end}
    return chains
