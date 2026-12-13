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
    models = [
        "gemini-3.5-flash-lite",
        "gemini-3-flash",
        "gemini-2.5-flash",
    ]
    last_err: Optional[Exception] = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for idx, key in enumerate(keys, start=1):
            try:
                resp = requests.post(
                    f"{url}?key={key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=120,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    if text:
                        print(f"Text generated successfully using {model} (key #{idx}).")
                        return text
                else:
                    err_msg = f"{model} (key #{idx}) HTTP {resp.status_code}: {resp.text[:200]}"
                    print(f"Attempt failed: {err_msg}")
                    last_err = RuntimeError(err_msg)
            except Exception as e:
                print(f"Attempt exception on {model} (key #{idx}): {e}")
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

    clean_spoken = re.sub(r"\[.*?\]|\*.*?\*", "", raw).strip()
    return {
        "text_hook": raw_input[:45],
        "spoken_script": clean_spoken[:2500] or raw_input,
        "animation_prompt": (
            f"Vertical 9:16 2D animated story video (60 to 120 seconds) in Malayalam context for: {raw_input}. "
            "Start immediately with a strong visual hook, no 'hi guys' intro, deeply expressive character faces, "
            "natural hand gestures, emotional pauses, rich detailed surroundings, and consistent character styling throughout."
        ),
    }


def generate_script_and_animation_prompt(keys: List[str], raw_input: str, category: str = "") -> Dict[str, str]:
    cat_line = f"Category: {category}\n" if category else ""
    prompt = (
        "You are a master Malayalam storyteller, viral short-video scriptwriter, and 2D animation director.\n"
        f"{cat_line}Topic / Script Input:\n{raw_input}\n\n"
        "TARGET LENGTH & DEPTH (VERY IMPORTANT):\n"
        "- Do NOT rush or summarize the story in 2-3 lines! Write a rich, deeply immersive, detailed script that takes **50 seconds to 2 minutes (140 to 230 Malayalam words)** to narrate naturally without dragging.\n"
        "- Immerse the listener completely in the exact mood of the category:\n"
        "  * If Sentimental or Emotional: Build real human depth—describe small physical gestures (holding trembling hands, eyes welling up, nostalgic silence), vivid memories from the past, heartfelt conversation, and an emotional realization that touches the heart.\n"
        "  * If Nostalgia (80s/90s): Paint sensory details of old Kerala childhood—rain on tiled roofs, school days, simple joys, old snacks, and innocent friendships.\n"
        "  * If Working Principle / Open View: Walk step-by-step inside the machine/device (cutaway view), explaining clearly how each internal component works together from start to finish.\n"
        "  * If Fact / Reason: Build curiosity, bust common myths, and explain the fascinating science or real-life reason clearly with relatable examples.\n"
        "  * If Comedy: Build up a relatable funny situation with witty back-and-forth dialogue, escalating confusion, and a hilarious final punchline.\n\n"
        "STRICT VIRAL STRUCTURE (HOOK -> VALUE -> SOLUTION -> CTA):\n"
        "1. NO boring intro like 'ഹായ് ഗയ്സ്', 'നമസ്കാരം', or channel greetings. Start directly on frame 1.\n"
        "2. HOOK (First 3 seconds): A sharp, gripping opening sentence under 12 words (using a mistake, number, surprising result, deep question, or secret).\n"
        "3. VALUE (Middle 40–90 seconds): Unfold the story, emotions, memories, or inner mechanics in rich, engaging detail with zero filler.\n"
        "4. SOLUTION / CLIMAX: Deliver the emotional payoff, key insight, or comedy punchline.\n"
        "5. CTA (Ending): End with ONE natural, compelling call-to-action (a meaningful question to spark comments, or a reason to share with someone special).\n\n"
        "FORMATTING RULES FOR spoken_script:\n"
        "- Write in natural, expressive spoken Malayalam so Gemini TTS reads it with real emotion and rhythm.\n"
        "- Output ONLY the spoken narration/dialogue lines. NO emojis, NO markdown asterisks (**), NO bracketed stage directions like [crying] or (music).\n"
        "- Avoid writing dashes attached to Malayalam suffixes (write '2000-ത്തിൽ' instead of '2000-യിൽ' or write numbers clearly in Malayalam words if needed so TTS pronounces them smoothly).\n\n"
        "STRICT RULES FOR animation_prompt (for Claude 2D animation skill):\n"
        "- Write ONE single unified, detailed animation prompt (no section headers like 'Scene 1/2/3' and no timestamps like '0:00-0:05') for a 9:16 vertical animated video lasting 60 to 120 seconds.\n"
        "- Include: Strong Visual Hook in the opening moment, exact Malayalam Text Hook overlay, consistent character outfits/appearances, detailed emotional facial expressions, natural hand movements (e.g., holding hands, wiping tears, pointing at cutaway parts), rich Kerala/contextual backgrounds, and a closing visual matching the CTA.\n\n"
        "Return ONLY valid JSON with keys:\n"
        '{"text_hook": "short catchy Malayalam screen hook", '
        '"spoken_script": "detailed 140-230 word Malayalam script ready for TTS", '
        '"animation_prompt": "single unified detailed animation prompt for Claude"}'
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
            for idx, key in enumerate(keys, start=1):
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
                    resp = requests.post(f"{url}?key={key}", json=payload, timeout=150)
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
                                print(f"Audio generated successfully using {model} voice={voice} (key #{idx}).")
                                return
                    err_msg = f"TTS {voice} (key #{idx}) HTTP {resp.status_code}: {resp.text[:200]}"
                    print(f"TTS attempt failed: {err_msg}")
                    last_err = RuntimeError(err_msg)
                except Exception as e:
                    print(f"TTS exception on {voice} (key #{idx}): {e}")
                    last_err = e
    raise RuntimeError(f"All Gemini TTS attempts failed: {last_err}")


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    if not token or not chat_id:
        return
    chunks = [text[i:i + 3800] for i in range(0, len(text), 3800)]
    for chunk in chunks:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat_id, "text": chunk},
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
            timeout=120,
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
    print("Detailed script, audio, and animation prompt generated and sent to Telegram.")


if __name__ == "__main__":
    main()
