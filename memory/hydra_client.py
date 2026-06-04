"""Thin wrapper isolating the HydraDB SDK. Every method is try/except → degrade, and
the exact SDK method names (which vary by version) are resolved defensively here, so a
HydraDB outage or a missing package never breaks a run — callers just get None/empty.
"""
from __future__ import annotations

from typing import Any, Optional


class HydraClient:
    def __init__(self, api_key: Optional[str], tenant_id: str):
        self.tenant_id = tenant_id
        self.enabled = False
        self._client: Any = None
        if not api_key:
            return
        try:
            from hydra_db import HydraDB  # type: ignore
            self._client = HydraDB(token=api_key)
            self.enabled = True
        except Exception as e:
            print(f"[hydra] disabled (sdk/init unavailable: {e}); using local seed only.")

    def _resolve(self, *names: str):
        """Find the first attribute path that exists on the client (SDK names vary)."""
        for path in names:
            obj = self._client
            ok = True
            for part in path.split("."):
                obj = getattr(obj, part, None)
                if obj is None:
                    ok = False
                    break
            if ok and callable(obj):
                return obj
        return None

    def add_memory(self, sub_tenant_id: str, text: str) -> Optional[str]:
        if not self.enabled:
            return None
        try:
            fn = self._resolve("upload.add_memory", "memories.add_memory", "add_memory")
            if fn is None:
                return None
            resp = fn(tenant_id=self.tenant_id, sub_tenant_id=sub_tenant_id,
                      memories=[{"text": text, "infer": False}], upsert=True)
            results = (resp or {}).get("results") if isinstance(resp, dict) else None
            return results[0].get("source_id") if results else "queued"
        except Exception as e:
            print(f"[hydra] add_memory failed: {e}")
            return None

    def recall(self, sub_tenant_id: str, query: str, max_results: int = 5) -> dict:
        """Return {'chunks': [...], 'paths': [...]}; empty on any failure."""
        if not self.enabled:
            return {"chunks": [], "paths": []}
        try:
            fn = self._resolve("recall.full_recall", "full_recall",
                               "recall.recall_preferences", "recall_preferences")
            if fn is None:
                return {"chunks": [], "paths": []}
            resp = fn(tenant_id=self.tenant_id, sub_tenant_id=sub_tenant_id,
                      query=query, max_results=max_results)
            data = (resp or {}).get("data", {}) if isinstance(resp, dict) else {}
            chunks = [c.get("content", "") for c in data.get("chunks", [])]
            paths = data.get("graph_context", {}).get("query_paths", [])
            return {"chunks": chunks, "paths": paths}
        except Exception as e:
            msg = str(e)
            if "NOT_FOUND" not in msg and "404" not in msg:  # a missing tenant is expected/quiet
                print(f"[hydra] recall failed: {msg[:120]}")
            return {"chunks": [], "paths": []}
