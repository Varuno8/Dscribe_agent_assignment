"""MOCK drug-interaction lookup over the discharge medication set, backed by seed/drug_db.json.

Maps brand names to generics, finds pairwise interactions, and notes high-risk drugs present.
Supports an injectable failure so the retry/fallback path (hard requirement 8) is testable.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_DB_CACHE: dict | None = None

# dosage-form words to strip so a med string normalizes to just the drug name
_FORM = ("TABLET", "TABS", "TAB", "INJECTION", "INJ", "CAPSULE", "CAPS", "CAP",
         "SYRUP", "SYP", "INF", "IV")


def _clean_name(raw: str) -> str:
    """'TAB. ENTR( | 1-0-1 3 DAYS' -> 'ENTR'  (drop dose after |, form prefix, punctuation)."""
    s = raw.split("|")[0].upper()
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    tokens = [t for t in s.split() if t]
    while tokens and tokens[0] in _FORM:
        tokens.pop(0)
    # keep only leading alphabetic name tokens; drop trailing dose/frequency tokens
    name_tokens: list[str] = []
    for t in tokens:
        if any(ch.isdigit() for ch in t):
            break
        name_tokens.append(t)
    return " ".join(name_tokens or tokens).strip()


def _load_db(seed_dir: Path) -> dict:
    global _DB_CACHE
    if _DB_CACHE is None:
        try:
            _DB_CACHE = json.loads((seed_dir / "drug_db.json").read_text(encoding="utf-8"))
        except Exception:
            _DB_CACHE = {"aliases": {}, "interactions": [], "high_risk_classes": {}}
    return _DB_CACHE


def _to_generic(name: str, aliases: dict[str, str]) -> str:
    up = _clean_name(name)
    for brand, generic in aliases.items():
        if brand.upper() in up:
            return generic.lower()
    return up.lower() or name.strip().lower()


def lookup(drugs: list[str], seed_dir: Path, *, simulate_failure: bool = False) -> dict:
    if simulate_failure:
        raise TimeoutError("drug-interaction service timed out")
    db = _load_db(seed_dir)
    aliases = db.get("aliases", {})
    generics = [_to_generic(d, aliases) for d in drugs if d and d.strip()]
    gset = set(generics)

    interactions: list[dict] = []
    for inter in db.get("interactions", []):
        if inter.get("a") in gset and inter.get("b") in gset:
            interactions.append({
                "drugs": [inter["a"], inter["b"]],
                "severity": inter.get("severity", "unknown"),
                "note": inter.get("note", ""),
            })

    high_risk: list[dict] = []
    for g in gset:
        note = db.get("high_risk_classes", {}).get(g)
        if note:
            high_risk.append({"drug": g, "note": note})

    return {"interactions": interactions, "high_risk": high_risk,
            "checked": sorted(gset)}


def high_risk_note(drug: str, seed_dir: Path) -> str | None:
    """Return a high-risk note for a single drug (e.g. a critical drug stopped at discharge)."""
    db = _load_db(seed_dir)
    g = _to_generic(drug, db.get("aliases", {}))
    return db.get("high_risk_classes", {}).get(g)
