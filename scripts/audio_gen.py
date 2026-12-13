import base64
import json
import os
import re
import wave
from typing import Dict, List, Optional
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
                    timeout=150,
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


def clean_voiceover_script(text: str) -> str:
    """Ensure no top title or parenthetical notes remain; start directly with the Malayalam story."""
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    while lines:
        first = lines[0]
        if (
            first.startswith("#")
            or first.startswith("**")
            or (first.startswith("(") and first.endswith(")"))
            or (first.startswith("[") and first.endswith("]"))
            or re.match(r"^(script|voiceover|title|hook|note|കുറിപ്പ്)\s*[:\-]", first, re.I)
        ):
            lines.pop(0)
        else:
            break
    cleaned = "\n\n".join(lines).strip()
    cleaned = re.sub(r"\*+", "", cleaned)
    return cleaned.strip()


def clean_video_prompt(text: str) -> str:
    """Start directly at ### Character Reference Sheet (For Consistency), stripping any top title/notes."""
    idx = text.find("### Character Reference Sheet")
    if idx != -1:
        return text[idx:].strip()

    lines = [ln.rstrip() for ln in text.strip().splitlines()]
    while lines:
        first = lines[0].strip()
        if not first:
            lines.pop(0)
            continue
        if (
            first.startswith("# ")
            or (first.startswith("(") and first.endswith(")"))
            or (first.startswith("*") and first.endswith("*") and not first.startswith("* **"))
            or first == "---"
        ):
            lines.pop(0)
        else:
            break
    return "\n".join(lines).strip()


def parse_package(raw: str, raw_input: str) -> Dict[str, str]:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            if isinstance(obj, dict):
                spoken = clean_voiceover_script(str(obj.get("spoken_script") or ""))
                anim_prompt = clean_video_prompt(str(obj.get("animation_prompt") or ""))
                if spoken and anim_prompt:
                    return {
                        "spoken_script": spoken,
                        "animation_prompt": anim_prompt,
                    }
        except Exception:
            pass

    clean_spoken = clean_voiceover_script(re.sub(r"\[.*?\]|\(.*?\)", "", raw))
    return {
        "spoken_script": clean_spoken[:2500] or raw_input,
        "animation_prompt": (
            "### Character Reference Sheet (For Consistency)\n"
            f"* **Main Subject:** Consistent 2D Studio Ghibli-inspired vintage anime art style character/object design for {raw_input}.\n\n"
            "---\n\n"
            "### Scene 1: Opening Hook (0:00 - 0:15)\n"
            "* **Characters:** Main character in expressive opening pose.\n"
            "* **Facial Expressions & Details:** Expressive dark eyes, subtle eyebrow movement, natural mouth lip-sync, lifelike hand gestures.\n"
            f"* **Background & Objects:** Detailed Kerala / contextual background matching {raw_input}, warm atmospheric lighting.\n"
            "* **AI Prompt:**\n"
            f"  > `2D Studio Ghibli-inspired vintage anime art style, vertical 9:16 framing, cinematic establishing shot for {raw_input}, rich background details, warm lighting, smooth camera movement, 4k.`"
        ),
    }


def generate_script_and_animation_prompt(keys: List[str], raw_input: str, category: str = "") -> Dict[str, str]:
    cat_line = f"Category: {category}\n" if category else ""
    prompt = (
        "You are a master Malayalam storyteller, viral short-video scriptwriter, and 2D animation prompt architect.\n"
        f"{cat_line}Topic / Script Input:\n{raw_input}\n\n"
        "You must return a JSON object with TWO fields: `spoken_script` and `animation_prompt`.\n\n"
        "=========================================================\n"
        "1. STRICT RULES FOR `spoken_script` (PURE MALAYALAM VOICEOVER):\n"
        "=========================================================\n"
        "- Start IMMEDIATELY with the very first spoken sentence of the story. DO NOT include any heading (`# ...`), title, or parenthetical note (`(കുറിപ്പ്: ...)`) at the top.\n"
        "- Length: Rich, deeply emotional/engaging 50 seconds to 2 minutes (140 to 230 Malayalam words). Never rush or summarize.\n"
        "- Pacing: Start with a gripping hook (under 12 words, no 'ഹായ് ഗയ്സ്' or 'നമസ്കാരം'), unfold the story/memories/working-principle/comedy in vivid detail with natural pauses (`...`), deliver a strong emotional/funny/informative climax, and end with a natural thought-provoking closing line/CTA.\n"
        "- Output ONLY clean spoken Malayalam text ready to copy-paste directly into ElevenLabs or TTS. NO emojis, NO markdown asterisks (`**`), NO stage directions in brackets.\n\n"
        "=========================================================\n"
        "2. STRICT RULES FOR `animation_prompt` (EXACT SCENE-BY-SCENE REFERENCE FORMAT):\n"
        "=========================================================\n"
        "- DO NOT include any top document title (`# Detailed AI Animation Prompts...`) or top note (`*(Note: ...)*`).\n"
        "- Start DIRECTLY with `### Character Reference Sheet (For Consistency)` and follow this EXACT markdown structure:\n\n"
        "### Character Reference Sheet (For Consistency)\n"
        "* **[Character/Object Name]:** Detailed age, skin tone, hair style, exact outfit/colors, accessories (or if Working Principle/Open View, exact mechanical cutaway parts and materials) to stay identical across every scene.\n\n"
        "---\n\n"
        "### Scene 1: [Scene Title] (0:00 - 0:12)\n"
        "* **Characters:** [Number & names of characters, or 0 characters for scenery/object shot]\n"
        "* **Facial Expressions & Details:** [Exact eye expression, eyebrows, nose, mouth movement/lip-sync, wrinkles/blush, exact hand gestures, posture, or internal cutaway moving parts]\n"
        "* **Background & Objects:** [Detailed setting, lighting, weather, props, colors]\n"
        "* **AI Prompt:**\n"
        "  > `2D Studio Ghibli-inspired vintage anime art style, vertical 9:16, [complete rich visual prompt describing camera shot, characters, expressions, lighting, background, mood, 4k].`\n\n"
        "- Include 5 to 6 sequential scenes covering the full 55–90 second duration of the Malayalam voiceover script so every part of the story has a matching detailed scene.\n\n"
        "Return ONLY valid JSON with these exact two keys:\n"
        '{"spoken_script": "pure Malayalam voiceover starting directly with sentence 1", '
        '"animation_prompt": "starts directly with ### Character Reference Sheet (For Consistency)"}'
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
                                return
                    last_err = RuntimeError(f"TTS {voice} HTTP {resp.status_code}: {resp.text[:200]}")
                except Exception as e:
                    last_err = e
    raise RuntimeError(f"All Gemini TTS attempts failed: {last_err}")


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    if not token or not chat_id:
        return
    chunks = [text[i:i + 3900] for i in range(0, len(text), 3900)]
    for chunk in chunks:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data={"chat_id": chat_id, "text": chunk},
            timeout=30,
        )


def send_telegram_audio(token: str, chat_id: str, audio_path: str) -> None:
    if not token or not chat_id or not os.path.exists(audio_path):
        return
    with open(audio_path, "rb") as f:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendAudio",
            data={"chat_id": chat_id},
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

    with open("output/script.txt", "w", encoding="utf-8") as f:
        f.write(spoken_script)
    with open("output/animation_prompt.txt", "w", encoding="utf-8") as f:
        f.write(anim_prompt)

    wav_path = "output/audio.wav"
    call_gemini_tts_wav(keys, spoken_script, wav_path)

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    # 1. Pure Voiceover Script (no top heading/notes)
    send_telegram_message(bot_token, chat_id, spoken_script)
    # 2. Generated Audio File
    send_telegram_audio(bot_token, chat_id, wav_path)
    # 3. Exact Reference Style Detailed Video Prompt (starts directly at ### Character Reference Sheet)
    send_telegram_message(bot_token, chat_id, anim_prompt)

    print("Voiceover script, audio file, and reference-style video prompt sent separately.")


if __name__ == "__main__":
    main()
