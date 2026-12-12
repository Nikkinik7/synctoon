import base64
import json
import os
import wave
from typing import List, Optional
import requests


def get_api_keys() -> List[str]:
    keys: List[str] = []
    bulk = os.environ.get("GEMINI_API_KEYS", "")
    for part in bulk.replace("\n", ",").split(","):
        k = part.strip()
        if k and k not in keys:
            keys.append(k)
    for name in [
        "GEMINI_API_KEY_1",
        "GEMINI_API_KEY_2",
        "GEMINI_API_KEY_3",
        "GEMINI_API_KEY_4",
        "GEMINI_API_KEY_5",
    ]:
        k = os.environ.get(name, "").strip()
        if k and k not in keys:
            keys.append(k)
    return keys


def call_gemini_text(keys: List[str], prompt: str) -> str:
    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    last_err: Optional[Exception] = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for key in keys:
            try:
                resp = requests.post(
                    f"{url}?key={key}",
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                    timeout=60,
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
    """Detect whether input is already a script (multi-line or dialogue/lines) vs a short topic/prompt."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) >= 2:
        return True
    if len(text.split()) >= 35:
        return True
    if any(":" in ln or "—" in ln or "-" in ln[:4] for ln in lines):
        return True
    return False


def prepare_script(keys: List[str], raw_input: str) -> str:
    if is_full_script(raw_input):
        # User already gave a script: preserve narration vs dialogue style as-is, only clean formatting
        prompt = (
            "Clean up formatting of the following script while preserving its exact style "
            "(whether it is narration, dialogue, or a mix of both). "
            "Do not force narration on dialogue or dialogue on narration. "
            "Remove stage directions in brackets, asterisks, or emojis so it reads naturally as audio.\n\n"
            f"Script:\n{raw_input}"
        )
    else:
        # User gave a topic/prompt: generate a script using whichever format (narration or dialogue) fits best
        prompt = (
            "Write a short, engaging script for the topic below. "
            "Choose whichever format fits the topic best—narration or dialogue—and clearly structure it that way. "
            "Keep the spoken lines natural and avoid stage directions in brackets or asterisks.\n\n"
            f"Topic:\n{raw_input}"
        )
    return call_gemini_text(keys, prompt)


def call_gemini_tts_wav(keys: List[str], spoken_text: str, out_wav: str) -> None:
    models = ["gemini-2.5-flash-preview-tts"]
    voices = ["Puck", "Aoede", "Kore"]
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

    raw_input = os.environ.get("INPUT_TEXT", "").strip()
    if not raw_input:
        payload_raw = os.environ.get("EVENT_PAYLOAD", "")
        if payload_raw and payload_raw != "null":
            payload = json.loads(payload_raw)
            raw_input = str(
                payload.get("story") or payload.get("prompt") or payload.get("text") or ""
            ).strip()

    if not raw_input:
        raise RuntimeError("No topic, prompt, or script received.")

    os.makedirs("output", exist_ok=True)

    script_text = prepare_script(keys, raw_input)
    with open("output/script.txt", "w", encoding="utf-8") as f:
        f.write(script_text)

    wav_path = "output/audio.wav"
    call_gemini_tts_wav(keys, script_text, wav_path)

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    send_telegram_message(bot_token, chat_id, f"📝 Script:\n\n{script_text}")
    send_telegram_audio(bot_token, chat_id, wav_path, "🎧 Generated Audio")
    print("Script and audio generated and sent to Telegram.")


if __name__ == "__main__":
    main()
