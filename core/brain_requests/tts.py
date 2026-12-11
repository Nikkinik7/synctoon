"""Gemini TTS synthesis with Model-First, Key-Second fallback across up to 5 keys.

Tries the highest-priority model across all provided Gemini API keys first;
if quota/rate limits or model availability issues occur across keys, steps down
to the next model and retries across the keys. Also automatically falls back
across voices if a voice name is empty or rejected.

Returns a Gentle-shaped dict {"transcript": text, "words": [...]}.
"""
import base64
import json
import os
import re
import struct
from typing import List, Optional, Tuple

import requests

from utils.env import load_env

load_env()

# Highest-priority model first, then lower-tier / fallback models (no image models)
MODEL_PRIORITY: List[str] = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-pro-preview-tts",
    "gemini-2.5-flash-preview-tts",
]

# Automatic voice fallback list (tries available voices if none specified or rejected)
VOICE_FALLBACK_LIST: List[str] = [
    "Puck",
    "Aoede",
    "Charon",
    "Kore",
    "Fenrir",
    "Leda",
]


def get_gemini_api_keys() -> List[str]:
    """Collect up to 5 Gemini API keys from environment variables."""
    keys: List[str] = []

    multi = os.environ.get("GEMINI_API_KEYS", "")
    if multi:
        for part in multi.replace("\n", ",").split(","):
            k = part.strip()
            if k and k not in keys:
                keys.append(k)

    for idx in range(1, 6):
        for env_name in (f"GEMINI_API_KEY_{idx}", f"GEMINI_KEY_{idx}"):
            val = os.environ.get(env_name, "").strip()
            if val and val not in keys:
                keys.append(val)

    for fallback_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.environ.get(fallback_name, "").strip()
        if val and val not in keys:
            keys.append(val)

    return keys[:5]


def _is_retryable_error(status_code: Optional[int], message: str) -> bool:
    low = (message or "").lower()
    if status_code in (400, 403, 404, 429, 500, 502, 503, 504):
        return True
    retry_markers = (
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
        "empty voice name",
        "invalid argument",
        "voice",
    )
    return any(m in low for m in retry_markers)


def _pcm_to_wav_bytes(
    pcm_bytes: bytes,
    sample_rate: int = 24000,
    channels: int = 1,
    bits_per_sample: int = 16,
) -> bytes:
    byte_rate = sample_rate * channels * (bits_per_sample // 8)
    block_align = channels * (bits_per_sample // 8)
    data_size = len(pcm_bytes)
    riff_size = 36 + data_size
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        riff_size,
        b"WAVE",
        b"fmt ",
        16,
        1,  # PCM
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits_per_sample,
        b"data",
        data_size,
    )
    return header + pcm_bytes


def _estimate_words_alignment(text: str, duration_sec: float = 12.0) -> dict:
    """Create Gentle-shaped word timings for downstream pipeline compatibility."""
    tokens: List[Tuple[str, int, int]] = []
    for match in re.finditer(r"\S+", text):
        raw = match.group(0)
        cleaned = re.sub(r"^[^\w]+|[^\w]+$", "", raw, flags=re.UNICODE)
        if cleaned:
            tokens.append((cleaned, match.start(), match.end()))

    if not tokens:
        return {"transcript": text, "words": []}

    weights = [max(1, len(w)) for w, _, _ in tokens]
    total_weight = sum(weights)
    cursor = 0.0
    words = []

    for (word_text, start_off, end_off), weight in zip(tokens, weights):
        seg_dur = max(0.08, duration_sec * (weight / total_weight))
        w_start = round(cursor, 3)
        w_end = round(min(duration_sec, cursor + seg_dur), 3)
        if w_end <= w_start:
            w_end = round(w_start + 0.08, 3)
        cursor = w_end

        words.append(
            {
                "word": word_text,
                "alignedWord": word_text,
                "case": "success",
                "start": w_start,
                "end": w_end,
                "startOffset": start_off,
                "endOffset": end_off,
            }
        )

    return {"transcript": text, "words": words}


def _call_gemini_tts(api_key: str, model_name: str, text: str, voice_name: str) -> Tuple[bytes, str]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": f"Read the following narration clearly with natural pacing:\n\n{text}"
                    }
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": voice_name,
                    }
                }
            },
        },
    }

    resp = requests.post(url, headers=headers, json=payload, timeout=180)
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:400]}")

    data = resp.json()
    for cand in data.get("candidates", []):
        parts = cand.get("content", {}).get("parts", [])
        for part in parts:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                raw = base64.b64decode(inline["data"])
                mime = (inline.get("mimeType") or inline.get("mime_type") or "audio/L16;rate=24000").lower()
                if "pcm" in mime or "l16" in mime:
                    rate_match = re.search(r"rate=(\d+)", mime)
                    sample_rate = int(rate_match.group(1)) if rate_match else 24000
                    return _pcm_to_wav_bytes(raw, sample_rate=sample_rate), "audio/wav"
                return raw, mime

    raise RuntimeError("No audio returned in Gemini response.")


def _collect_models(model_id: Optional[str] = None) -> List[str]:
    models: List[str] = []
    for candidate in (
        model_id,
        os.environ.get("GEMINI_TTS_MODEL", ""),
        os.environ.get("GEMINI_MODEL", ""),
    ):
        if candidate and candidate.strip() and candidate.strip() not in models:
            models.append(candidate.strip())

    fallback_env = os.environ.get("GEMINI_FALLBACK_MODELS", "")
    if fallback_env:
        for part in fallback_env.replace("\n", ",").split(","):
            m = part.strip()
            if m and m not in models:
                models.append(m)

    for m in MODEL_PRIORITY:
        if m not in models:
            models.append(m)

    return models


def _collect_voices(voice_id: Optional[str] = None) -> List[str]:
    voices: List[str] = []
    for candidate in (voice_id, os.environ.get("GEMINI_TTS_VOICE", "")):
        if candidate and candidate.strip() and candidate.strip() not in voices:
            voices.append(candidate.strip())

    for v in VOICE_FALLBACK_LIST:
        if v not in voices:
            voices.append(v)

    return voices


def synthesize(text: str, out_mp3: str, voice_id: Optional[str] = None, model_id: Optional[str] = None) -> dict:
    """Synthesize narration audio using Model-First, Key-Second fallback across up to 5 keys."""
    api_keys = get_gemini_api_keys()
    if not api_keys:
        raise RuntimeError(
            "No Gemini API keys configured. Set GEMINI_API_KEYS or GEMINI_API_KEY_1..5."
        )

    voices = _collect_voices(voice_id=voice_id)
    models = _collect_models(model_id=model_id)

    audio_bytes: Optional[bytes] = None
    last_error: Optional[Exception] = None

    # Model-first, key-second, and automatic voice fallback
    for model_name in models:
        for voice_name in voices:
            for idx, key in enumerate(api_keys, start=1):
                try:
                    print(f"[TTS] Trying model={model_name} | voice={voice_name} | key #{idx}/{len(api_keys)}")
                    audio_bytes, _mime = _call_gemini_tts(key, model_name, text, voice_name)
                    print(f"[TTS] Success using model={model_name} | voice={voice_name} | key #{idx}")
                    break
                except Exception as exc:
                    last_error = exc
                    err_str = str(exc)
                    match = re.search(r"HTTP\s+(\d+)", err_str)
                    code = int(match.group(1)) if match else None
                    print(f"[TTS] Failed model={model_name} | voice={voice_name} | key #{idx}: {err_str[:200]}")
                    if _is_retryable_error(code, err_str):
                        continue
                    raise
            if audio_bytes is not None:
                break
        if audio_bytes is not None:
            break

    if audio_bytes is None:
        raise RuntimeError(f"All TTS models, voices, and API keys failed. Last error: {last_error}")

    os.makedirs(os.path.dirname(os.path.abspath(out_mp3)), exist_ok=True)
    with open(out_mp3, "wb") as f:
        f.write(audio_bytes)

    word_count = max(1, len(re.findall(r"\S+", text)))
    est_duration = max(2.0, word_count / 2.2)
    alignment = _estimate_words_alignment(text, duration_sec=est_duration)

    alignment_path = os.path.splitext(out_mp3)[0] + ".alignment.json"
    with open(alignment_path, "w", encoding="utf-8") as f:
        json.dump(alignment, f, indent=2, ensure_ascii=False)

    return alignment
