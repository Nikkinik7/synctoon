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


def call_gemini_text(keys: List[str], prompt: str) -> str:
    models = ["gemini-2.5-flash", "gemini-3.5-flash-lite"]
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


def is_full_script(text: str) -> bool:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return len(lines) >= 3 or len(text) >= 250


def clean_voiceover_script(text: str) -> str:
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
    cleaned = re.sub(r"\[.*?\]|\*+", "", cleaned)
    return cleaned.strip()


def clean_video_prompt(text: str) -> str:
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


def build_voiceover_and_prompt(keys: List[str], raw_input: str, category: str = "") -> Dict[str, str]:
    cat_line = f"Category: {category}\n" if category else ""

    if is_full_script(raw_input):
        spoken_script = clean_voiceover_script(raw_input)
    else:
        script_prompt = (
            "Write a deeply engaging Malayalam voiceover script (140 to 220 words) for a 60-90 second animated short.\n"
            f"{cat_line}Topic: {raw_input}\n\n"
            "Rules:\n"
            "- Start DIRECTLY with the very first spoken sentence (no title, no heading, no bracketed notes, no 'ഹായ് ഗയ്സ്').\n"
            "- Use natural pauses (`...`), strong opening hook, vivid emotional/nostalgic/informative/funny storytelling, and a closing thought-provoking question.\n"
            "- Output ONLY plain Malayalam spoken text without emojis, asterisks, or stage directions."
        )
        spoken_script = clean_voiceover_script(call_gemini_text(keys, script_prompt))

    anim_request = (
        "Create a detailed scene-by-scene 2D animation prompt for the Malayalam voiceover script below.\n"
        f"{cat_line}Voiceover Script:\n{spoken_script}\n\n"
        "STRICT FORMAT RULES:\n"
        "- Do NOT include any top title (`# ...`) or top note (`*(Note: ...)*`).\n"
        "- Start DIRECTLY with `### Character Reference Sheet (For Consistency)` followed by 5 to 6 sequential scenes matching the script.\n"
        "- Use this exact structure:\n\n"
        "### Character Reference Sheet (For Consistency)\n"
        "* **[Character/Object Name]:** Detailed age, skin tone, hair style, exact outfit/colors, accessories (or cutaway mechanical parts) to stay identical across every scene.\n\n"
        "---\n\n"
        "### Scene 1: [Scene Title] (0:00 - 0:12)\n"
        "* **Characters:** [Number & names of characters, or 0 characters]\n"
        "* **Facial Expressions & Details:** [Exact eye expression, eyebrows, nose, mouth movement, hand gestures, posture]\n"
        "* **Background & Objects:** [Detailed setting, lighting, weather, props, colors]\n"
        "* **AI Prompt:**\n"
        "  > `2D Studio Ghibli-inspired vintage anime art style, vertical 9:16, [complete rich visual prompt, 4k].`\n\n"
        "Output ONLY this markdown starting directly with `### Character Reference Sheet (For Consistency)`."
    )
    anim_prompt = clean_video_prompt(call_gemini_text(keys, anim_request))
    return {"spoken_script": spoken_script, "animation_prompt": anim_prompt}


def split_text_chunks(text: str, max_chars: int = 380) -> List[str]:
    paragraphs = [p.strip() for p in text.splitlines() if p.strip()]
    chunks: List[str] = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) + 1 <= max_chars:
            current = f"{current} {para}".strip()
        else:
            if current:
                chunks.append(current)
            if len(para) <= max_chars:
                current = para
            else:
                sentences = re.split(r"(?<=[.?!])\s+", para)
                sub = ""
                for s in sentences:
                    if len(sub) + len(s) + 1 <= max_chars:
                        sub = f"{sub} {s}".strip()
                    else:
                        if sub:
                            chunks.append(sub)
                        sub = s
                current = sub
    if current:
        chunks.append(current)
    return chunks or [text[:max_chars]]


def tts_single_chunk(keys: List[str], chunk_text: str) -> bytes:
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
                        "contents": [{"parts": [{"text": chunk_text}]}],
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
                                return base64.b64decode(inline["data"])
                    last_err = RuntimeError(f"TTS {voice} HTTP {resp.status_code}: {resp.text[:180]}")
                except Exception as e:
                    last_err = e
    raise RuntimeError(f"All Gemini TTS attempts failed: {last_err}")


def call_gemini_tts_wav(keys: List[str], spoken_text: str, out_wav: str) -> None:
    chunks = split_text_chunks(spoken_text, max_chars=380)
    all_pcm = bytearray()
    for idx, chunk in enumerate(chunks, 1):
        print(f"Synthesizing TTS chunk {idx}/{len(chunks)} ({len(chunk)} chars)...")
        pcm = tts_single_chunk(keys, chunk)
        all_pcm.extend(pcm)

    with wave.open(out_wav, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(bytes(all_pcm))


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
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    try:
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

        pkg = build_voiceover_and_prompt(keys, raw_input, category=category)
        spoken_script = pkg["spoken_script"]
        anim_prompt = pkg["animation_prompt"]

        with open("output/script.txt", "w", encoding="utf-8") as f:
            f.write(spoken_script)
        with open("output/animation_prompt.txt", "w", encoding="utf-8") as f:
            f.write(anim_prompt)

        wav_path = "output/audio.wav"
        call_gemini_tts_wav(keys, spoken_script, wav_path)

        send_telegram_message(bot_token, chat_id, spoken_script)
        send_telegram_audio(bot_token, chat_id, wav_path)
        send_telegram_message(bot_token, chat_id, anim_prompt)
        print("Voiceover script, audio file, and video prompt sent successfully.")

    except Exception as exc:
        err_msg = f"❌ Audio/Prompt generation failed:\n{exc}"
        print(err_msg)
        send_telegram_message(bot_token, chat_id, err_msg)
        raise


if __name__ == "__main__":
    main()
