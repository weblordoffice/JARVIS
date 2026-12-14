"""Tenant- & permission-isolated TTL read cache for CRM API GET calls with write invalidation."""

from __future__ import annotations

import copy
import hashlib
import os
import threading
import time
from collections import OrderedDict
from typing import Any

_NON_CACHEABLE_PREFIXES = (
    "/api/v1/messages/email-inbox",
    "/api/v1/operations",
    "/api/v1/calendar/",
    "/api/v1/health",
)

_LONG_TTL_PATHS = {
    "/api/v1/leads/meta",
    "/api/v1/copilot/tools",
    "/api/v1/channels/status",
}


class CrmReadCache:
    """Thread-safe bounded LRU+TTL cache strictly scoped by (company_id, token_hash)."""

    def __init__(self, max_entries: int = 1500) -> None:
        self._lock = threading.Lock()
        self._max_entries = max(100, int(max_entries))
        self._store: OrderedDict[tuple[Any, ...], tuple[float, dict[str, Any]]] = OrderedDict()
        self._hits = 0
        self._misses = 0

    def is_enabled(self) -> bool:
        if os.getenv("CRM_READ_CACHE_FORCE") == "1":
            return True
        if os.getenv("PYTEST_CURRENT_TEST"):
            return False
        raw = os.getenv("CRM_READ_CACHE_TTL_SECONDS", "45").strip()
        try:
            return int(raw) > 0
        except ValueError:
            return True

    def _ttl_for_path(self, path: str) -> int:
        try:
            base_ttl = max(0, int(os.getenv("CRM_READ_CACHE_TTL_SECONDS", "45")))
        except ValueError:
            base_ttl = 45
        if base_ttl <= 0:
            return 0
        if path in _LONG_TTL_PATHS:
            return max(base_ttl, 180)
        return base_ttl

    def should_cache(self, method: str, path: str) -> bool:
        if str(method or "").upper() != "GET" or not self.is_enabled():
            return False
        return not any(path.startswith(prefix) for prefix in _NON_CACHEABLE_PREFIXES)

    @staticmethod
    def _make_key(company_id: int | None, crm_token: str, path: str, params: dict[str, Any] | None) -> tuple[Any, ...]:
        cid = int(company_id or 0)
        tok_hash = hashlib.sha256((crm_token or "").encode("utf-8")).hexdigest()[:16]
        norm_params = tuple(sorted((str(k), str(v)) for k, v in (params or {}).items() if v is not None and v != ""))
        return (cid, tok_hash, path, norm_params)

    def get(
        self, *, company_id: int | None, crm_token: str, path: str, params: dict[str, Any] | None
    ) -> dict[str, Any] | None:
        if not self.should_cache("GET", path):
            return None
        key = self._make_key(company_id, crm_token, path, params)
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return None
            exp, payload = entry
            if exp <= now:
                self._store.pop(key, None)
                self._misses += 1
                return None
            self._store.move_to_end(key)
            self._hits += 1
            return copy.deepcopy(payload)

    def set(
        self,
        *,
        company_id: int | None,
        crm_token: str,
        path: str,
        params: dict[str, Any] | None,
        data: dict[str, Any],
    ) -> None:
        if not self.should_cache("GET", path) or not isinstance(data, dict):
            return
        ttl = self._ttl_for_path(path)
        if ttl <= 0:
            return
        key = self._make_key(company_id, crm_token, path, params)
        exp = time.monotonic() + ttl
        with self._lock:
            self._store[key] = (exp, copy.deepcopy(data))
            self._store.move_to_end(key)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)

    def invalidate_company(self, company_id: int | None) -> int:
        """Evict all cached reads for a specific company after a CRM mutation."""
        cid = int(company_id or 0)
        removed = 0
        with self._lock:
            keys = [k for k in self._store.keys() if k[0] == cid]
            for k in keys:
                self._store.pop(k, None)
                removed += 1
        return removed

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._hits = 0
            self._misses = 0

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self._hits + self._misses
            hit_rate = round((self._hits / total) * 100.0, 1) if total > 0 else 0.0
            return {
                "enabled": self.is_enabled(),
                "entries": len(self._store),
                "hits": self._hits,
                "misses": self._misses,
                "hit_rate_pct": hit_rate,
            }


crm_read_cache = CrmReadCache()
