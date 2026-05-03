import logging
import time
import httpx
from app.config import settings

logger = logging.getLogger(__name__)

# Simple in-memory TTL cache: key → (timestamp, result)
_cache: dict[str, tuple[float, list[dict]]] = {}


async def query(sparql: str, cache_key: str) -> list[dict]:
    now = time.monotonic()
    if cache_key in _cache:
        ts, result = _cache[cache_key]
        if now - ts < settings.cache_ttl:
            return result

    headers = {
        "Accept": "application/sparql-results+json",
        "User-Agent": "EtymologyMap/1.0 (https://github.com/your-repo; contact@example.com)",
    }
    async with httpx.AsyncClient(timeout=settings.sparql_timeout) as client:
        response = await client.get(
            settings.sparql_endpoint,
            params={"query": sparql, "format": "json"},
            headers=headers,
        )
        if not response.is_success:
            logger.error("Wikidata %s: %s", response.status_code, response.text[:500])
        response.raise_for_status()

    bindings: list[dict] = response.json()["results"]["bindings"]
    _cache[cache_key] = (now, bindings)
    return bindings


def _val(binding: dict, key: str) -> str | None:
    entry = binding.get(key)
    return entry["value"] if entry else None


def _qid(uri: str | None) -> str | None:
    if uri is None:
        return None
    return uri.rsplit("/", 1)[-1]
