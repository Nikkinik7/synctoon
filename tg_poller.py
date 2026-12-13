import os
import json
import time
import pathlib
import subprocess
import urllib.request
import urllib.parse
import urllib.error

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
STATE_FILE = pathlib.Path(".tg_offset.json")
SUGGESTIONS_FILE = pathlib.Path("output/suggestions.json")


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


def save_offset(next_offset):
    STATE_FILE.write_text(json.dumps({"offset": next_offset}), encoding="utf-8")
    try:
        tg_api("getUpdates", {"offset": next_offset, "timeout": 1})
    except Exception:
        pass


def lookup_suggestion_number(text):
    cleaned = text.strip().rstrip(".!")
    if not cleaned.isdigit():
        return None
    num = int(cleaned)
    if num < 1 or num > 12:
        return None
    if not SUGGESTIONS_FILE.exists():
        return None
    try:
        data = json.loads(SUGGESTIONS_FILE.read_text(encoding="utf-8"))
        for item in data.get("items", []):
            if int(item.get("num", -1)) == num:
                return item
    except Exception as e:
        print("Suggestions read error:", e)
    return None


def fetch_updates_safely(offset):
    try:
        tg_api("deleteWebhook", {"drop_pending_updates": "false"})
    except Exception:
        pass

    for attempt in range(3):
        try:
            return tg_api("getUpdates", {"offset": offset, "timeout": 3})
        except urllib.error.HTTPError as e:
            if e.code == 409 and attempt < 2:
                print(f"409 Conflict detected (attempt {attempt + 1}/3). Waiting 4s for other poller to finish...")
                time.sleep(4)
                continue
            raise


def main():
    offset = 0
    if STATE_FILE.exists():
        try:
            offset = json.loads(STATE_FILE.read_text(encoding="utf-8")).get("offset", 0)
        except Exception:
            offset = 0

    res = fetch_updates_safely(offset)
    updates = res.get("result", [])
    if not updates:
        print("No new messages in Telegram.")
        return

    max_update_id = max(u["update_id"] for u in updates) + 1
    save_offset(max_update_id)

    for upd in updates:
        msg = upd.get("message") or upd.get("edited_message") or {}
        chat_id = msg.get("chat", {}).get("id")
        text = (msg.get("text") or "").strip()
        caption = (msg.get("caption") or "").strip()

        if not chat_id:
            continue

        if text.lower() in ["hi", "hello", "/start"]:
            send_msg(
                chat_id,
                "✅ GitHub Direct Poller സജീവമാണ്! "
                "ഓരോ മണിക്കൂറിലും വരുന്ന 12 ടോപ്പിക്കുകളിൽ നിന്ന് നമ്പർ (1–12) റിപ്ലൈ ചെയ്യാം, "
                "20MB-യിൽ താഴെയുള്ള വീഡിയോ നേരിട്ടും, 20MB-യിൽ കൂടുതലുള്ള വീഡിയോ Google Drive ലിങ്ക് ആയും അയക്കാം."
            )
            continue

        stamp = time.strftime("%Y%m%d_%H%M%S")
        child_env = os.environ.copy()
        child_env["TELEGRAM_CHAT_ID"] = str(chat_id)

        # 1. Google Drive / Direct Video URL അയച്ചാൽ (30MB+ വീഡിയോകൾക്ക്) -> scripts/yt_upload.py
        if text and ("drive.google.com" in text or text.startswith(("http://", "https://"))):
            parts = text.split(None, 1)
            raw_url = parts[0].strip()
            topic_hint = parts[1].strip() if len(parts) > 1 else ""
            video_name = f"yt_{stamp}"

            topic_msg = f"ടോപ്പിക്ക്: '{topic_hint[:60]}'" if topic_hint else "വീഡിയോയിൽ നിന്ന് ടോപ്പിക്ക് കണ്ടെത്തുന്നു"
            send_msg(
                chat_id,
                f"🔗 വീഡിയോ ലിങ്ക് ലഭിച്ചു! ({topic_msg}) ഒറിജിനൽ ക്വാളിറ്റിയിൽ SEO ടൈറ്റിലോടെ YouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യുന്നു..."
            )

            payload = {
                "video_url": raw_url,
                "caption": topic_hint,
                "video_name": video_name,
                "chat_id": str(chat_id)
            }
            child_env["CAPTION"] = topic_hint
            child_env["VIDEO_NAME"] = video_name
            child_env["INPUT_VIDEO_URL"] = raw_url
            child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)

            subprocess.run(["python3", "-u", "scripts/yt_upload.py"], env=child_env, check=True)
            continue

        # 2. നേരിട്ട് വീഡിയോ അയച്ചാൽ (< 20MB) -> scripts/yt_upload.py
        video = msg.get("video") or msg.get("document") or msg.get("animation")
        if video and video.get("file_id"):
            file_id = video["file_id"]
            file_name = video.get("file_name", f"yt_{stamp}.mp4")
            video_name = f"yt_{stamp}"

            topic_hint = caption
            topic_msg = f"ടോപ്പിക്ക്: '{caption[:60]}'" if caption else "വീഡിയോയിൽ നിന്ന് ടോപ്പിക്ക് കണ്ടെത്തുന്നു"
            send_msg(
                chat_id,
                f"📤 വീഡിയോ ലഭിച്ചു! ({topic_msg}) SEO ടൈറ്റിലും ഹാഷ്‌ടാഗും ഉണ്ടാക്കി YouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യുന്നു..."
            )

            payload = {
                "file_id": file_id,
                "file_name": file_name,
                "caption": topic_hint,
                "video_name": video_name,
                "chat_id": str(chat_id)
            }
            child_env["FILE_ID"] = file_id
            child_env["FILE_NAME"] = file_name
            child_env["CAPTION"] = topic_hint
            child_env["VIDEO_NAME"] = video_name
            child_env["INPUT_VIDEO_URL"] = file_id
            child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)

            subprocess.run(["python3", "-u", "scripts/yt_upload.py"], env=child_env, check=True)
            continue

        # 3. സജഷൻ നമ്പർ (1-12) അല്ലെങ്കിൽ സ്ക്രിപ്റ്റ് ടെക്സ്റ്റ് അയച്ചാൽ -> scripts/audio_gen.py
        if text:
            picked = lookup_suggestion_number(text)
            if picked:
                topic_text = picked["title"]
                category_name = picked["category"]
                send_msg(
                    chat_id,
                    f"🎯 നമ്പർ #{picked['num']} ({category_name}) തിരഞ്ഞെടുത്തു: {topic_text}\n"
                    f"Hook → Value → Solution → CTA സ്ക്രിപ്റ്റും, ഓഡിയോയും, Claude അനിമേഷൻ പ്രോംപ്റ്റും തയ്യാറാക്കുന്നു..."
                )
            else:
                topic_text = text
                category_name = ""
                send_msg(
                    chat_id,
                    f"🎧 സ്ക്രിപ്റ്റ്/ടോപ്പിക്ക് ലഭിച്ചു ({len(text)} അക്ഷരങ്ങൾ). "
                    f"സ്ക്രിപ്റ്റും, ഓഡിയോയും, Claude അനിമേഷൻ പ്രോംപ്റ്റും നിർമ്മിക്കുന്നു..."
                )

            video_name = f"tg_story_{stamp}"
            payload = {
                "story": topic_text,
                "prompt": topic_text,
                "category": category_name,
                "video_name": video_name,
                "chat_id": str(chat_id)
            }
            child_env["STORY_TEXT"] = topic_text
            child_env["INPUT_TEXT"] = topic_text
            child_env["TOPIC_CATEGORY"] = category_name
            child_env["VIDEO_NAME"] = video_name
            child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)

            subprocess.run(["python3", "-u", "scripts/audio_gen.py"], env=child_env, check=True)


if __name__ == "__main__":
    main()
