import base64
import json
import os
import re
import wave
from typing import Any, Dict, List, Optional
import requests


def get_api_keys() -> List[str]:
    keys: List[str] = []
    for name in [
        "GEMINI_API_KEYS",
        "GEMINI_API_KEY",
        "GEMINI_API_KEY_1",
        "GEMINI_API_KEY_2",
        "GEMINI_API_KEY_3",
        "GEMINI_API_KEY_4",
        "GEMINI_API_KEY_5",
    ]:
        raw = os.environ.get(name, "")
        for part in raw.replace("\n", ",").split(","):
            k = part.strip()
            if k and k not in keys:
                keys.append(k)
    return keys


def call_gemini_json_or_text(keys: List[str], prompt: str) -> str:
    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    last_err: Optional[Exception] = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for key in keys:
            try:
                resp = requests.post(
                    f"{url}?key={key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=90,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    if text:
                        return text
                else:
                    last_err = RuntimeError(f"{model} HTTP {resp.status_code}: {resp.text[:200]}")
            except Exception as e:
                last_err = e
    raise RuntimeError(f"All Gemini text attempts failed: {last_err}")


def parse_package(raw: str, raw_input: str) -> Dict[str, str]:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            if isinstance(obj, dict):
                spoken = str(obj.get("spoken_script") or "").strip()
                anim_prompt = str(obj.get("animation_prompt") or "").strip()
                text_hook = str(obj.get("text_hook") or "").strip()
                if spoken and anim_prompt:
                    return {
                        "text_hook": text_hook,
                        "spoken_script": spoken,
                        "animation_prompt": anim_prompt,
                    }
        except Exception:
            pass

    # Fallback if JSON wasn't cleanly returned
    clean_spoken = re.sub(r"\[.*?\]|\*.*?\*", "", raw).strip()
    return {
        "text_hook": raw_input[:45],
        "spoken_script": clean_spoken[:1200] or raw_input,
        "animation_prompt": (
            f"Vertical 9:16 2D animated short video in Malayalam context for: {raw_input}. "
            "Start immediately with a strong visual hook and open-view or expressive character action, "
            "no 'hi guys' intro, smooth natural movement, consistent character design and colors throughout."
        ),
    }


def generate_script_and_animation_prompt(keys: List[str], raw_input: str, category: str = "") -> Dict[str, str]:
    cat_line = f"Category: {category}\n" if category else ""
    prompt = (
        "You are a viral Malayalam short-video (Reels/YouTube Shorts) scriptwriter and 2D animation prompt director.\n"
        f"{cat_line}Topic / Script Input:\n{raw_input}\n\n"
        "STRICT RULES FOR SPOKEN SCRIPT (spoken_script - this will be read aloud as TTS audio):\n"
        "1. Language: Natural, engaging Malayalam (use spoken Malayalam words where appropriate so TTS sounds human and emotional/funny/curious as fitting).\n"
        "2. NO boring intro like 'ഹായ് ഗയ്സ്', 'നമസ്കാരം', or channel intros. Start directly with the hook.\n"
        "3. Follow the exact viral structure: HOOK -> VALUE -> SOLUTION -> CTA.\n"
        "   - HOOK: Grab attention immediately in the first 3 seconds. Verbal hook MUST be under 12 words, using a mistake/mistake-warning, a specific number, a surprising result, a sharp question, or a hidden secret.\n"
        "   - VALUE: Explain the core emotion, nostalgia memory, reason/fact, open-view inner working, or funny situation clearly without filler.\n"
        "   - SOLUTION: Deliver a clear insight, resolution, inner working explanation, or punchline/payoff.\n"
        "   - CTA: End with ONE clear call-to-action (an easy meaningful comment question, or a natural reason to share/save).\n"
        "4. spoken_script must contain ONLY the spoken words (narration or dialogue lines). NO emojis, NO markdown asterisks (**), NO stage directions in brackets.\n\n"
        "STRICT RULES FOR ANIMATION PROMPT (animation_prompt - for Claude animation skill):\n"
        "1. Write a single rich, cohesive prompt (no timing labels like '0:00-0:03' and no 'Scene 1/2/3' headers) for a 9:16 vertical animated video.\n"
        "2. Include: Visual Hook in the first 3 seconds, exact Text Hook overlay text, consistent character/object/cutaway styling (if open-view/working principle, show clear cutaway/exploded inner parts; if comedy/emotional/nostalgia, show clear expressions, gestures, and props), smooth natural walking/hand motions, and closing visual matching the CTA.\n\n"
        "Return ONLY valid JSON with keys:\n"
        '{"text_hook": "short catchy Malayalam screen hook", '
        '"spoken_script": "clean Malayalam script ready for TTS", '
        '"animation_prompt": "single unified animation prompt for Claude"}'
    )
    raw = call_gemini_json_or_text(keys, prompt)
    return parse_package(raw, raw_input)


def call_gemini_tts_wav(keys: List[str], spoken_text: str, out_wav: str) -> None:
    models = ["gemini-2.5-flash-preview-tts"]
    preferred_voice = os.environ.get("GEMINI_TTS_VOICE", "").strip()
    voices = [v for v in [preferred_voice, "Puck", "Aoede", "Kore"] if v]
    last_err: Optional[Exception] = None

    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for voice in voices:
            for key in keys:
                try:
                    payload = {
                        "contents": [{"parts": [{"text": spoken_text}]}],
                        "generationConfig": {
                            "responseModalities": ["AUDIO"],
                            "speechConfig": {
                                "voiceConfig": {
                                    "prebuiltVoiceConfig": {"voiceName": voice}
                                }
                            },
                        },
                    }
                    resp = requests.post(f"{url}?key={key}", json=payload, timeout=90)
                    if resp.status_code == 200:
                        data = resp.json()
                        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                        for p in parts:
                            inline = p.get("inlineData") or p.get("inline_data")
                            if inline and inline.get("data"):
                                pcm_bytes = base64.b64decode(inline["data"])
                                with wave.open(out_wav, "wb") as wf:
                                    wf.setnchannels(1)
                                    wf.setsampwidth(2)
                                    wf.setframerate(24000)
                                    wf.writeframes(pcm_bytes)
                                return
                    last_err = RuntimeError(f"TTS {voice} HTTP {resp.status_code}: {resp.text[:200]}")
                except Exception as e:
                    last_err = e
    raise RuntimeError(f"All Gemini TTS attempts failed: {last_err}")


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    if not token or not chat_id:
        return
    requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={"chat_id": chat_id, "text": text[:4000]},
        timeout=30,
    )


def send_telegram_audio(token: str, chat_id: str, audio_path: str, caption: str) -> None:
    if not token or not chat_id or not os.path.exists(audio_path):
        return
    with open(audio_path, "rb") as f:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendAudio",
            data={"chat_id": chat_id, "caption": caption[:1000]},
            files={"audio": f},
            timeout=90,
        )


def main() -> None:
    keys = get_api_keys()
    if not keys:
        raise RuntimeError("No GEMINI_API_KEY configured.")

    category = os.environ.get("TOPIC_CATEGORY", "").strip()
    raw_input = os.environ.get("INPUT_TEXT", "").strip()
    if not raw_input:
        payload_raw = os.environ.get("EVENT_PAYLOAD", "")
        if payload_raw and payload_raw != "null":
            payload = json.loads(payload_raw)
            raw_input = str(
                payload.get("story") or payload.get("prompt") or payload.get("text") or ""
            ).strip()
            if not category:
                category = str(payload.get("category") or "").strip()

    if not raw_input:
        raise RuntimeError("No topic, prompt, or script received.")

    os.makedirs("output", exist_ok=True)

    pkg = generate_script_and_animation_prompt(keys, raw_input, category=category)
    spoken_script = pkg["spoken_script"]
    anim_prompt = pkg["animation_prompt"]
    text_hook = pkg["text_hook"]

    with open("output/script.txt", "w", encoding="utf-8") as f:
        f.write(spoken_script)
    with open("output/animation_prompt.txt", "w", encoding="utf-8") as f:
        f.write(anim_prompt)

    wav_path = "output/audio.wav"
    call_gemini_tts_wav(keys, spoken_script, wav_path)

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    hook_header = f"🎯 Text Hook: {text_hook}\n\n" if text_hook else ""
    send_telegram_message(bot_token, chat_id, f"📝 Script (Hook → Value → Solution → CTA):\n\n{hook_header}{spoken_script}")
    send_telegram_audio(bot_token, chat_id, wav_path, "🎧 Generated Audio")
    send_telegram_message(bot_token, chat_id, f"🎬 Claude Animation Prompt:\n\n{anim_prompt}")
    print("Script, audio, and animation prompt generated and sent to Telegram.")


if __name__ == "__main__":
    main()
