"""Minimal OpenAI-compatible chat client (Groq / OpenRouter) over urllib — no extra deps,
and we control the User-Agent header (Groq sits behind Cloudflare, which 403s the default
Python user-agent). Supports JSON mode for structured output.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

# A browser-like UA is required to get past Groq's Cloudflare edge.
_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
_RETRYABLE = {408, 409, 429, 500, 502, 503, 504}


class OpenAICompatError(RuntimeError):
    pass


def _post(url: str, key: str, payload: dict, timeout: int) -> dict:
    body = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=body, headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "User-Agent": _UA,
        "HTTP-Referer": "https://localhost/discharge-agent",
        "X-Title": "discharge-agent",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def chat(base_url: str, key: str, model: str, system: str, content: str,
         *, json_mode: bool = False, timeout: int = 60, max_tokens: int = 1536) -> str:
    payload: dict = {
        "model": model,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": content}],
        "temperature": 0.0,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    last = "unknown error"
    for attempt in range(3):
        try:
            data = _post(f"{base_url}/chat/completions", key, payload, timeout)
            return data["choices"][0]["message"].get("content", "") or ""
        except urllib.error.HTTPError as e:
            txt = e.read().decode()[:200]
            last = f"HTTP {e.code}: {txt}"
            if e.code in _RETRYABLE:
                time.sleep(0.8 * (attempt + 1))
                continue
            break
        except Exception as e:
            last = f"{type(e).__name__}: {e}"
            time.sleep(0.8 * (attempt + 1))
    raise OpenAICompatError(last)
