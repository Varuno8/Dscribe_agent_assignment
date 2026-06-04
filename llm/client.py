"""Provider-agnostic LLM facade. Picks the first available provider (Groq → Gemini →
OpenRouter, or LLM_PROVIDER override) and exposes generate_structured / generate_text.
Structured output: native response_schema on Gemini; JSON mode + pydantic validation on
the OpenAI-compatible providers. All errors normalize to LLMError so the controller can
retry / fall back to the offline decider.
"""
from __future__ import annotations

import json
from typing import Any, Optional, Type

from pydantic import BaseModel

from core.config import Config
from llm import gemini, openai_compat
from llm.gemini import _extract_json

_BASE_URLS = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
}


class LLMError(RuntimeError):
    pass


def _compact_schema(schema: Type[BaseModel]) -> str:
    """A small, model-friendly description of the required JSON shape (the full JSON-Schema
    with $defs overwhelms small models). Falls back to the raw schema if anything goes wrong.
    """
    try:
        js = schema.model_json_schema()
        defs = js.get("$defs", {})

        def fields(obj: dict) -> dict:
            return {name: _type_of(spec, defs) for name, spec in obj.get("properties", {}).items()}

        lines = ["The TOP-LEVEL object must have these fields: " + json.dumps(fields(js))]
        for k, v in defs.items():
            lines.append(f"where a {k} object = " + json.dumps(fields(v)))
        return "\n".join(lines)
    except Exception:
        return json.dumps(schema.model_json_schema())


def _type_of(spec: dict, defs: dict) -> Any:
    if "$ref" in spec:
        return spec["$ref"].split("/")[-1]
    if spec.get("type") == "array":
        return [_type_of(spec.get("items", {}), defs)]
    if "anyOf" in spec:
        return "|".join(_type_of(s, defs) if isinstance(s, dict) else str(s) for s in spec["anyOf"])
    if "enum" in spec:
        return "one of " + "/".join(map(str, spec["enum"]))
    return spec.get("type", "any")


class LLMClient:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.provider: Optional[str] = None
        self.model = ""
        self._key = ""
        self._gemini = None
        self._select()

    def _select(self) -> None:
        cfg = self.cfg
        order = [cfg.llm_provider] if cfg.llm_provider else ["groq", "gemini", "openrouter"]
        for p in order:
            if p == "groq" and cfg.groq_api_key:
                self.provider, self.model, self._key = "groq", cfg.groq_model, cfg.groq_api_key
                return
            if p == "openrouter" and cfg.openrouter_api_key:
                self.provider, self.model, self._key = "openrouter", cfg.openrouter_model, cfg.openrouter_api_key
                return
            if p == "gemini" and cfg.gemini_available:
                client = gemini.get_gemini_client(cfg)
                if client is not None:
                    self.provider, self._gemini, self.model = "gemini", client, cfg.gemini_model
                    return

    @property
    def available(self) -> bool:
        return self.provider is not None

    @property
    def compact(self) -> bool:
        """Token-constrained providers (free-tier Groq/OpenRouter) need a smaller prompt."""
        return self.provider in ("groq", "openrouter")

    def generate_structured(self, system: str, content: str, schema: Type[BaseModel],
                            *, model: Optional[str] = None) -> BaseModel:
        if self.provider == "gemini":
            try:
                return gemini.generate_structured(self._gemini, self.cfg, system, content, schema, model=model)
            except Exception as e:
                raise LLMError(str(e))
        if self.provider in ("groq", "openrouter"):
            prompt = (content + "\n\nRespond with ONE valid JSON object and nothing else (no prose, "
                      "no markdown fences, no wrapper keys). The object's own keys must be the "
                      "TOP-LEVEL fields described here:\n" + _compact_schema(schema))
            try:
                txt = openai_compat.chat(_BASE_URLS[self.provider], self._key, model or self.model,
                                         system, prompt, json_mode=True, timeout=90)
            except Exception as e:
                raise LLMError(str(e))
            try:
                obj = json.loads(_extract_json(txt))
                if isinstance(obj, dict) and len(obj) == 1 and "_root" in obj:
                    obj = obj["_root"]          # some models echo the descriptor wrapper
                return schema.model_validate(obj)
            except Exception as e:
                raise LLMError(f"structured parse failed: {e}; raw={txt[:200]}")
        raise LLMError("no LLM provider available")

    def generate_text(self, system: str, content: str, *, model: Optional[str] = None) -> str:
        if self.provider == "gemini":
            try:
                return gemini.generate_text(self._gemini, self.cfg, system, content, model=model)
            except Exception as e:
                raise LLMError(str(e))
        if self.provider in ("groq", "openrouter"):
            try:
                return openai_compat.chat(_BASE_URLS[self.provider], self._key, model or self.model,
                                          system, content, timeout=90)
            except Exception as e:
                raise LLMError(str(e))
        raise LLMError("no LLM provider available")


def get_llm_client(cfg: Config) -> LLMClient:
    c = LLMClient(cfg)
    print(f"[llm] provider = {c.provider or 'none (offline deterministic decider)'}"
          + (f" · model = {c.model}" if c.provider else ""))
    return c
