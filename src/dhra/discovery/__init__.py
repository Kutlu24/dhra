"""Academic literature discovery (Master 32-34, 47-49, 52-54).

Bibliographic metadata only: nothing here becomes evidence or enters the
corpus. Providers are keyless, so no request can be billed, and none is
queried unless the operator named it in DHRA_DISCOVERY_PROVIDERS.
"""

from dhra.discovery.model import Record, deduplicate
from dhra.discovery.providers import PROVIDERS, enabled_providers
from dhra.discovery.search import Outcome, SearchResult, search

__all__ = ["PROVIDERS", "Outcome", "Record", "SearchResult", "deduplicate", "enabled_providers", "search"]
