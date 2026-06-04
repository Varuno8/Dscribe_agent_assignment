"""Gemini (Vertex AI) client: service-account auth, structured + text generation,
and a 429/503 model-fallback chain. Degrades to None if credentials are missing or
init fails — callers treat a None client / LLMError as a recoverable tool failure.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Optional, Type

from pydantic import BaseModel

from core.config import Config

_RETRYABLE = ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE", "500", "INTERNAL", "DEADLINE", "TIMEOUT")
_CLIENT: Any = None


class LLMError(RuntimeError):
    pass


def _normalize_pem(raw: str) -> str:
    """Repair a copy-pasted PEM key: outer quotes, literal \\n line breaks, and stray
    backslash artifacts (e.g. \\y, \\K) that creep in during copy/paste. Base64 ignores
    internal whitespace, so stripping lone backslashes reconstructs valid key material.
    """
    key = raw.strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in ("'", '"'):
        key = key[1:-1]
    key = key.replace("\\n", "\n").replace("\\r", "")
    lines = [ln.replace("\\", "").rstrip() for ln in key.split("\n")]
    return "\n".join(ln for ln in lines if ln) + "\n"


def _extract_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start:end + 1]
    return text


def _is_retryable(err: Exception) -> bool:
    s = str(err).upper()
    return any(tok in s for tok in _RETRYABLE)


def _build_credentials(cfg: Config):
    from google.oauth2 import service_account
    info = {
        "type": "service_account",
        "project_id": cfg.google_project_id,
        "private_key": _normalize_pem(cfg.google_private_key or ""),
        "client_email": cfg.google_client_email,
        "token_uri": "https://oauth2.googleapis.com/token",
    }
    return service_account.Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )


def get_gemini_client(cfg: Config):
    """Return a cached Vertex client, or None if unavailable (degraded mode)."""
    global _CLIENT
    if _CLIENT is not None:
        return _CLIENT
    if not cfg.gemini_available:
        print("[gemini] credentials absent — running with the offline deterministic decider.")
        return None
    try:
        from google import genai
        # Prefer a Developer API key (simplest) when present; else Vertex service account.
        if cfg.gemini_api_key:
            _CLIENT = genai.Client(api_key=cfg.gemini_api_key)
        else:
            creds = _build_credentials(cfg)
            _CLIENT = genai.Client(
                vertexai=True,
                project=cfg.google_project_id,
                location=cfg.vertex_location,
                credentials=creds,
            )
        return _CLIENT
    except Exception as e:  # pragma: no cover - depends on live creds
        print(f"[gemini] client init failed ({e}); running with the offline deterministic decider.")
        return None


def _models_for(cfg: Config, model: Optional[str]) -> list[str]:
    primary = model or cfg.gemini_model
    chain = [primary]
    if cfg.gemini_fallback_model and cfg.gemini_fallback_model not in chain:
        chain.append(cfg.gemini_fallback_model)
    return chain


def generate_structured(
    client: Any, cfg: Config, system: str, contents: str,
    schema: Type[BaseModel], *, model: Optional[str] = None,
) -> BaseModel:
    """Return an instance of `schema` from Gemini structured output, with model fallback."""
    if client is None:
        raise LLMError("gemini client unavailable")
    from google.genai import types as gtypes

    last_err: Optional[Exception] = None
    for m in _models_for(cfg, model):
        for attempt in range(3):
            try:
                resp = client.models.generate_content(
                    model=m,
                    contents=contents,
                    config=gtypes.GenerateContentConfig(
                        system_instruction=system,
                        response_mime_type="application/json",
                        response_schema=schema,
                        temperature=0.0,
                    ),
                )
                parsed = getattr(resp, "parsed", None)
                if isinstance(parsed, schema):
                    return parsed
                text = getattr(resp, "text", "") or ""
                if text.strip():
                    return schema.model_validate_json(_extract_json(text))
                raise LLMError("empty response")
            except Exception as e:
                last_err = e
                if _is_retryable(e):
                    time.sleep(0.6 * (attempt + 1))
                    continue
                break  # non-retryable -> try next model
    raise LLMError(f"structured generation failed: {last_err}")


def generate_text(
    client: Any, cfg: Config, system: str, contents: str, *, model: Optional[str] = None,
) -> str:
    if client is None:
        raise LLMError("gemini client unavailable")
    from google.genai import types as gtypes

    last_err: Optional[Exception] = None
    for m in _models_for(cfg, model):
        for attempt in range(3):
            try:
                resp = client.models.generate_content(
                    model=m,
                    contents=contents,
                    config=gtypes.GenerateContentConfig(
                        system_instruction=system, temperature=0.0,
                    ),
                )
                return getattr(resp, "text", "") or ""
            except Exception as e:
                last_err = e
                if _is_retryable(e):
                    time.sleep(0.6 * (attempt + 1))
                    continue
                break
    raise LLMError(f"text generation failed: {last_err}")
