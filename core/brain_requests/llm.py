"""LLM dispatch with Model-First, Key-Second fallback across up to 5 Gemini API keys."""
import json
import os
import re
import subprocess
import time
from typing import List, Optional

import requests

from utils.env import load_env

load_env()

DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5"
GEMINI_MODEL_PRIORITY: List[str] = [
    "gemini-3.5-flash-lite",
]
DEFAULT_OPENAI_BASE_URL = "http://localhost:11434/v1"
DEFAULT_OPENAI_MODEL = "llama3.2"


def _sleep_seconds(provider: str) -> float:
    env_val = os.environ.get("LLM_SLEEP_SECONDS")
    if env_val:
        return float(env_val)
    return 2.0 if provider == "gemini" else 0.0


def _get_gemini_keys() -> List[str]:
    keys: List[str] = []

    multi = os.environ.get("GEMINI_API_KEYS", "")
    if multi:
        for part in multi.replace("\n", ",").split(","):
            k = part.strip()
            if k and k not in keys:
                keys.append(k)

    for idx in range(1, 6):
        for name in (f"GEMINI_API_KEY_{idx}", f"GEMINI_KEY_{idx}"):
            val = os.environ.get(name, "").strip()
            if val and val not in keys:
                keys.append(val)

    for single_name in ("GOOGLE_API_KEY", "GEMINI_API_KEY"):
        val = os.environ.get(single_name, "").strip()
        if val and val not in keys:
            keys.append(val)

    return keys[:5]


def _is_retryable_error(status_code: Optional[int], err_text: str) -> bool:
    low = (err_text or "").lower()
    if status_code in (400, 403, 404, 429, 500, 502, 503, 504):
        return True
    markers = (
        "resource_exhausted",
        "quota",
        "rate limit",
        "too many requests",
        "exceeded",
        "not found",
        "not supported",
        "unavailable",
        "overloaded",
        "deadline",
        "timed out",
    )
    return any(m in low for m in markers)


def _collect_gemini_models() -> List[str]:
    models: List[str] = []

    for env_name in ("GEMINI_MODEL", "LLM_MODEL"):
        val = os.environ.get(env_name, "").strip()
        if val and val not in models:
            models.append(val)

    fallback_env = os.environ.get("GEMINI_FALLBACK_MODELS", "")
    if fallback_env:
        for part in fallback_env.replace("\n", ",").split(","):
            m = part.strip()
            if m and m not in models:
                models.append(m)

    for m in GEMINI_MODEL_PRIORITY:
        if m not in models:
            models.append(m)

    return models


def _complete_anthropic(prompt: str, system: Optional[str]) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    model = os.environ.get("LLM_MODEL") or DEFAULT_ANTHROPIC_MODEL
    kwargs = {
        "model": model,
        "max_tokens": 4096,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        kwargs["system"] = system
    response = client.messages.create(**kwargs)
    return "".join(block.text for block in response.content if block.type == "text")


def _complete_gemini(prompt: str, system: Optional[str]) -> str:
    keys = _get_gemini_keys()
    if not keys:
        raise RuntimeError(
            "No Gemini API keys found. Set GEMINI_API_KEYS or GEMINI_API_KEY_1..5."
        )

    models = _collect_gemini_models()
    last_err: Optional[Exception] = None

    # Model-first, key-second fallback
    for model_name in models:
        for idx, api_key in enumerate(keys, start=1):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            headers = {
                "x-goog-api-key": api_key,
                "Content-Type": "application/json",
            }
            body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
            if system:
                body["systemInstruction"] = {"parts": [{"text": system}]}

            try:
                print(f"[LLM] Trying model={model_name} | key #{idx}/{len(keys)}")
                resp = requests.post(url, headers=headers, json=body, timeout=120)
                if resp.status_code != 200:
                    raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")
                data = resp.json()
                candidates = data.get("candidates") or []
                parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
                text_parts = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
                combined = "".join(text_parts).strip()
                if not combined:
                    raise RuntimeError("Empty text returned in Gemini LLM response.")
                print(f"[LLM] Success using model={model_name} | key #{idx}")
                return combined
            except Exception as exc:
                last_err = exc
                err_str = str(exc)
                m_code = re.search(r"HTTP\s+(\d+)", err_str)
                code = int(m_code.group(1)) if m_code else None
                print(f"[LLM] Failed model={model_name} | key #{idx}: {err_str[:180]}")
                if _is_retryable_error(code, err_str):
                    continue
                raise

    raise RuntimeError(f"All Gemini LLM models and API keys failed. Last error: {last_err}")


def _complete_openai(prompt: str, system: Optional[str]) -> str:
    base_url = os.environ.get("LLM_BASE_URL") or DEFAULT_OPENAI_BASE_URL
    model = os.environ.get("LLM_MODEL") or DEFAULT_OPENAI_MODEL
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    headers = {"Content-Type": "application/json"}
    api_key = os.environ.get("OPENAI_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    resp = requests.post(
        f"{base_url.rstrip('/')}/chat/completions",
        json={"model": model, "messages": messages},
        headers=headers,
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def _complete_claude_cli(prompt: str, system: Optional[str]) -> str:
    full_prompt = f"{system}\n\n{prompt}" if system else prompt
    model = os.environ.get("LLM_MODEL") or "sonnet"
    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)
    result = subprocess.run(
        [
            "claude",
            "-p",
            "--output-format",
            "json",
            "--model",
            model,
            "--setting-sources",
            "",
            "--strict-mcp-config",
            full_prompt,
        ],
        capture_output=True,
        text=True,
        timeout=180,
        cwd="/tmp",
        env=env,
    )
    if result.returncode != 0:
        raise RuntimeError(f"claude -p failed (exit {result.returncode}): {result.stderr}")
    envelope = json.loads(result.stdout)
    return envelope["result"]


_PROVIDERS = {
    "anthropic": _complete_anthropic,
    "gemini": _complete_gemini,
    "openai": _complete_openai,
    "claude-cli": _complete_claude_cli,
}


def complete(prompt: str, system: str | None = None) -> str:
    """Dispatch a single-turn completion to the provider set by LLM_PROVIDER."""
    provider = os.environ.get("LLM_PROVIDER", "gemini").lower()
    if provider not in _PROVIDERS:
        raise ValueError(f"Unknown LLM_PROVIDER '{provider}'; expected one of {list(_PROVIDERS)}")

    text = _PROVIDERS[provider](prompt, system)

    sleep_for = _sleep_seconds(provider)
    if sleep_for:
        time.sleep(sleep_for)

    return text
