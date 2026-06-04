"""Long-term clinical reference memory. Backed by local seed JSON (always available,
offline) and OPTIONALLY enriched by HydraDB recall (graph_context for related facts).

THE FIREWALL: everything this module returns is reference/interpretation only. It never
produces a patient_doc EvidenceRef, so it can never become the source of a patient slot.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Optional

from core.config import Config
from core.constants import HYDRA_REFERENCE_SUBTENANT
from memory.hydra_client import HydraClient


class LongTermMemory:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.abbrev = self._load(cfg.seed_dir / "abbreviations.json")
        self.lab_ranges = self._load(cfg.seed_dir / "lab_ranges.json")
        self.hydra = HydraClient(cfg.hydra_api_key, cfg.hydra_tenant_id)

    @staticmethod
    def _load(path: Path) -> dict:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    # ---- interpretation lookups (reference only) ---------------------------
    def expand_abbreviation(self, abbr: str) -> str:
        key = (abbr or "").strip().upper()
        if key in self.abbrev:
            return f"{abbr} = {self.abbrev[key]}"
        # try HydraDB graph recall for a related expansion
        r = self.hydra.recall(HYDRA_REFERENCE_SUBTENANT, f"expand abbreviation {abbr}", 3)
        if r["chunks"]:
            return f"{abbr} ≈ {r['chunks'][0]} (hydradb, reference only)"
        return f"{abbr} = (no expansion found; do not guess)"

    def lookup_lab_range(self, test: str) -> str:
        key = (test or "").strip().lower()
        for name, rng in self.lab_ranges.items():
            if name in key or key in name:
                return f"{test}: reference {rng.get('low')}–{rng.get('high')} {rng.get('unit','')}".strip()
        return f"{test}: (no reference range on file; reference only, never a source)"

    # ---- advisory recall injected into the decide context ------------------
    def recall_for(self, focus: str, terms: list[str]) -> str:
        """Build a small advisory block of expansions/ranges for the current focus.
        Marked clearly as REFERENCE ONLY so the model never cites it as a source.
        """
        lines: list[str] = []
        for t in terms[:8]:
            up = t.strip().upper()
            if up in self.abbrev:
                lines.append(f"- {t} = {self.abbrev[up]}")
        # HydraDB graph_context: pull *related* facts (similarity != relevance)
        r = self.hydra.recall(HYDRA_REFERENCE_SUBTENANT, focus, 4)
        for path in r.get("paths", [])[:4]:
            try:
                src = path["source"]["name"]; rel = path["relation"]["canonical_predicate"]
                tgt = path["target"]["name"]
                lines.append(f"- (graph) {src} —{rel}→ {tgt}")
            except Exception:
                continue
        if not lines:
            return ""
        return "## REFERENCE (interpretation only — NEVER cite as a source for a value):\n" + "\n".join(lines)

    # ---- best-effort episodic mirror (Part-2 substrate) --------------------
    def mirror_async(self, patient_id: str, row: dict) -> None:
        if not self.hydra.enabled or row is None:
            return
        def _run():
            try:
                self.hydra.add_memory(patient_id, json.dumps(row, ensure_ascii=False)[:4000])
            except Exception:
                pass
        threading.Thread(target=_run, daemon=True).start()
