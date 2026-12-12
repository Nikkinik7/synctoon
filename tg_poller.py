import os
import json
import time
import pathlib
import subprocess
import urllib.request
import urllib.parse

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
STATE_FILE = pathlib.Path(".tg_offset.json")

def tg_api(method, params=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    if params:
        data = urllib.parse.urlencode(params).encode("utf-8")
        req = urllib.request.Request(url, data=data)
    else:
        req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))

def send_msg(chat_id, text):
    try:
        tg_api("sendMessage", {"chat_id": chat_id, "text": text[:3500]})
    except Exception as e:
        print("Send error:", e)

def main():
    offset = 0
    if STATE_FILE.exists():
        try:
            offset = json.loads(STATE_FILE.read_text(encoding="utf-8")).get("offset", 0)
        except Exception:
            offset = 0

    res = tg_api("getUpdates", {"offset": offset, "timeout": 5})
    updates = res.get("result", [])
    if not updates:
        print("No new messages in Telegram.")
        return

    max_update_id = offset
    for upd in updates:
        uid = upd["update_id"]
        if uid >= max_update_id:
            max_update_id = uid + 1

        msg = upd.get("message") or upd.get("edited_message") or {}
        chat_id = msg.get("chat", {}).get("id")
        text = (msg.get("text") or "").strip()
        caption = (msg.get("caption") or "").strip()

        if not chat_id:
            continue

        if text.lower() in ["hi", "hello", "/start"]:
            send_msg(chat_id, "✅ GitHub Direct Poller സജീവമാണ്! സ്ക്രിപ്റ്റോ വീഡിയോയോ അയക്കാം.")
            continue

        stamp = time.strftime("%Y%m%d_%H%M%S")
        child_env = os.environ.copy()
        child_env["TELEGRAM_CHAT_ID"] = str(chat_id)

        # 1. വീഡിയോ അയച്ചാൽ -> scripts/upload.py റൺ ചെയ്യുന്നു
        video = msg.get("video") or msg.get("document") or msg.get("animation")
        if video and video.get("file_id"):
            file_id = video["file_id"]
            file_name = video.get("file_name", f"yt_{stamp}.mp4")
            video_name = f"yt_{stamp}"
            send_msg(chat_id, "📤 വീഡിയോ ലഭിച്ചു! SEO ടൈറ്റിലും ഹാഷ്‌ടാഗും ഉണ്ടാക്കി YouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യുന്നു...")

            payload = {
                "file_id": file_id,
                "file_name": file_name,
                "caption": caption,
                "video_name": video_name,
                "chat_id": str(chat_id)
            }
            child_env["FILE_ID"] = file_id
            child_env["FILE_NAME"] = file_name
            child_env["CAPTION"] = caption
            child_env["VIDEO_NAME"] = video_name
            child_env["INPUT_VIDEO_URL"] = file_id
            child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)

            subprocess.run(["python3", "-u", "scripts/upload.py"], env=child_env, check=True)
            continue

        # 2. സ്ക്രിപ്റ്റ് ടെക്സ്റ്റ് അയച്ചാൽ -> scripts/audio_gen.py റൺ ചെയ്യുന്നു
        if text:
            video_name = f"tg_story_{stamp}"
            pathlib.Path("story.txt").write_text(text, encoding="utf-8")
            send_msg(chat_id, f"🎧 സ്ക്രിപ്റ്റ് ലഭിച്ചു ({len(text)} അക്ഷരങ്ങൾ). Gemini TTS വഴി ഓഡിയോ നിർമ്മിക്കുന്നു...")

            payload = {
                "story": text,
                "prompt": text,
                "video_name": video_name,
                "chat_id": str(chat_id)
            }
            child_env["STORY_TEXT"] = text
            child_env["INPUT_TEXT"] = text
            child_env["VIDEO_NAME"] = video_name
            child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)

            subprocess.run(["python3", "-u", "scripts/audio_gen.py"], env=child_env, check=True)

    STATE_FILE.write_text(json.dumps({"offset": max_update_id}), encoding="utf-8")

if __name__ == "__main__":
    main()
