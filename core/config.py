"""Configuration loader. Reads medical_agent/.env (keys stay out of the repo);
process environment overrides .env. Never raises on a missing file.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # medical_agent/
ENV_PATH = ROOT / ".env"


def _load_env_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data
    try:
        from dotenv import dotenv_values  # type: ignore
        for k, v in dotenv_values(str(path)).items():
            if v is not None:
                data[k] = v
        if data:
            return data
    except Exception:
        pass
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        data[key] = val
    return data


def _pick(data: dict[str, str], key: str, default: str | None = None) -> str | None:
    return os.environ.get(key, data.get(key, default))


@dataclass
class Config:
    google_client_email: str | None
    google_private_key: str | None
    google_project_id: str | None
    gemini_api_key: str | None
    gemini_model: str
    gemini_resolver_model: str
    gemini_fallback_model: str
    vertex_location: str
    groq_api_key: str | None
    groq_model: str
    openrouter_api_key: str | None
    openrouter_model: str
    llm_provider: str | None
    hydra_api_key: str | None
    hydra_tenant_id: str
    step_cap: int
    no_progress_limit: int
    tool_max_retries: int
    root: Path
    data_dir: Path
    patients_dir: Path
    runs_dir: Path
    seed_dir: Path

    def patient_dir(self, patient_id: str) -> Path:
        return self.patients_dir / patient_id

    @property
    def gemini_available(self) -> bool:
        return bool(self.gemini_api_key or
                    (self.google_client_email and self.google_private_key and self.google_project_id))


def load_config() -> Config:
    env = _load_env_file(ENV_PATH)

    def g(key: str, default: str | None = None) -> str | None:
        return _pick(env, key, default)

    return Config(
        google_client_email=g("GOOGLE_CLIENT_EMAIL"),
        google_private_key=g("GOOGLE_PRIVATE_KEY"),
        google_project_id=g("GOOGLE_PROJECT_ID"),
        gemini_api_key=g("GEMINI_API_KEY") or g("GOOGLE_API_KEY"),
        gemini_model=g("GEMINI_MODEL", "gemini-3-flash-preview") or "gemini-3-flash-preview",
        gemini_resolver_model=g("GEMINI_RESOLVER_MODEL", "gemini-3.1-flash-lite") or "gemini-3.1-flash-lite",
        gemini_fallback_model=g("GEMINI_FALLBACK_MODEL", "gemini-2.5-pro") or "gemini-2.5-pro",
        vertex_location=g("VERTEX_LOCATION", "global") or "global",
        groq_api_key=g("GROQ_API_KEY"),
        groq_model=g("GROQ_MODEL", "llama-3.1-8b-instant") or "llama-3.1-8b-instant",
        openrouter_api_key=g("OPENROUTER_API_KEY"),
        openrouter_model=g("OPENROUTER_MODEL", "openai/gpt-4o") or "openai/gpt-4o",
        llm_provider=g("LLM_PROVIDER"),
        hydra_api_key=g("hydraB_api_key") or g("HYDRA_DB_API_KEY"),
        hydra_tenant_id=g("HYDRA_TENANT_ID", "discharge-agent") or "discharge-agent",
        step_cap=int(g("STEP_CAP", "24") or "24"),
        no_progress_limit=int(g("NO_PROGRESS_LIMIT", "3") or "3"),
        tool_max_retries=int(g("TOOL_MAX_RETRIES", "2") or "2"),
        root=ROOT,
        data_dir=ROOT / "data",
        patients_dir=ROOT / "data" / "patients",
        runs_dir=ROOT / "runs",
        seed_dir=ROOT / "seed",
    )
