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
PENDING_THUMB_FILE = pathlib.Path("output/pending_thumb.jpg")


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


def download_tg_photo(file_id, out_path):
    info = tg_api("getFile", {"file_id": file_id})
    tg_path = info.get("result", {}).get("file_path")
    if not tg_path:
        return False
    dl_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{tg_path}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(dl_url, str(out_path))
    return out_path.exists() and out_path.stat().st_size > 0


def download_tg_video(file_id, out_path):
    info = tg_api("getFile", {"file_id": file_id})
    tg_path = info.get("result", {}).get("file_path")
    if not tg_path:
        return False
    dl_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{tg_path}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(dl_url, str(out_path))
    return out_path.exists() and out_path.stat().st_size > 0


def run_meta_upload(child_env, video_source, caption):
    if not pathlib.Path("meta_upload.py").exists():
        print("meta_upload.py not found in repository root; skipping Meta upload.")
        return

    meta_env = child_env.copy()
    meta_env["VIDEO_SOURCE"] = video_source
    meta_env["REEL_CAPTION"] = caption
    meta_env.setdefault("META_API_VERSION", "v27.0")

    try:
        subprocess.run(["python3", "-u", "meta_upload.py"], env=meta_env, check=True)
    except subprocess.CalledProcessError as e:
        print(f"meta_upload.py exited with status {e.returncode}")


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
                print(f"409 Conflict detected (attempt {attempt + 1}/3). Waiting 4s...")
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
                "✅ GitHub Direct Poller സജീവമാണ്!\n"
                "• 1–12 നമ്പർ അയച്ചാൽ സ്ക്രിപ്റ്റ് + ഓഡിയോ + വീഡിയോ പ്രോംപ്റ്റ് കിട്ടും.\n"
                "• തമ്പ്നെയിൽ ഫോട്ടോ അയച്ച ശേഷം വീഡിയോ (അല്ലെങ്കിൽ Google Drive ലിങ്ക്) കൂടെ SEO ക്യാപ്ഷൻ സഹിതം അയച്ചാൽ YouTube + Facebook/Instagram-ൽ പബ്ലിഷ് ചെയ്യും."
            )
            continue

        stamp = time.strftime("%Y%m%d_%H%M%S")
        child_env = os.environ.copy()
        child_env["TELEGRAM_CHAT_ID"] = str(chat_id)

        # 1. തമ്പ്നെയിൽ ഫോട്ടോ അയച്ചാൽ -> സേവ് ചെയ്തു വെക്കുന്നു
        photos = msg.get("photo")
        if photos:
            best_photo = photos[-1]
            if download_tg_photo(best_photo["file_id"], PENDING_THUMB_FILE):
                send_msg(chat_id, "🖼️ തമ്പ്നെയിൽ ഫോട്ടോ സേവ് ചെയ്തു! ഇനി വീഡിയോ (അല്ലെങ്കിൽ Google Drive ലിങ്ക്) ക്യാപ്ഷൻ സഹിതം അയക്കൂ.")
            continue

        # 2. Google Drive / Direct Video URL അയച്ചാൽ -> scripts/yt_upload.py + meta_upload.py
        if text and ("drive.google.com" in text or text.startswith(("http://", "https://"))):
            parts = text.split(None, 1)
            raw_url = parts[0].strip()
            inline_caption = parts[1].strip() if len(parts) > 1 else ""
            thumb_path = str(PENDING_THUMB_FILE) if PENDING_THUMB_FILE.exists() else ""

            topic_msg = "നിങ്ങളുടെ SEO ക്യാപ്ഷൻ വീഡിയോയുമായി താരതമ്യം ചെയ്ത്" if inline_caption else "വീഡിയോ കണ്ട്/കേട്ട് ഓട്ടോമാറ്റിക് SEO ഉണ്ടാക്കി"
            send_msg(chat_id, f"🔗 വീഡിയോ ലിങ്ക് ലഭിച്ചു! {topic_msg} YouTube-ലേക്കും Meta-യിലേക്കും അപ്‌ലോഡ് ചെയ്യുന്നു...")

            video_name = f"yt_{stamp}"
            payload = {
                "video_url": raw_url,
                "caption": inline_caption,
                "thumbnail_path": thumb_path,
                "video_name": video_name,
                "chat_id": str(chat_id),
            }
            child_env["CAPTION"] = inline_caption
            child_env["THUMBNAIL_PATH"] = thumb_path
            child_env["VIDEO_NAME"] = video_name
            child_env["INPUT_VIDEO_URL"] = raw_url
            child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)

            subprocess.run(["python3", "-u", "scripts/yt_upload.py"], env=child_env, check=True)
            run_meta_upload(child_env, raw_url, inline_caption)

            if PENDING_THUMB_FILE.exists():
                PENDING_THUMB_FILE.unlink(missing_ok=True)
            continue

        # 3. നേരിട്ട് വീഡിയോ അയച്ചാൽ (< 20MB) -> scripts/yt_upload.py + meta_upload.py
        video = msg.get("video") or msg.get("document") or msg.get("animation")
        if video and video.get("file_id"):
            file_id = video["file_id"]
            file_name = video.get("file_name", f"yt_{stamp}.mp4")
            video_name = f"yt_{stamp}"
            thumb_path = str(PENDING_THUMB_FILE) if PENDING_THUMB_FILE.exists() else ""
            local_video_path = pathlib.Path(f"output/{video_name}.mp4")

            topic_msg = "നിങ്ങളുടെ SEO ക്യാപ്ഷൻ വീഡിയോയുമായി താരതമ്യം ചെയ്ത്" if caption else "വീഡിയോ കണ്ട്/കേട്ട് ഓട്ടോമാറ്റിക് SEO ഉണ്ടാക്കി"
            send_msg(chat_id, f"📤 വീഡിയോ ലഭിച്ചു! {topic_msg} YouTube-ലേക്കും Meta-യിലേക്കും അപ്‌ലോഡ് ചെയ്യുന്നു...")

            payload = {
                "file_id": file_id,
                "file_name": file_name,
                "caption": caption,
                "thumbnail_path": thumb_path,
                "video_name": video_name,
                "chat_id": str(chat_id),
            }
            child_env["FILE_ID"] = file_id
            child_env["FILE_NAME"] = file_name
            child_env["CAPTION"] = caption
            child_env["THUMBNAIL_PATH"] = thumb_path
            child_env["VIDEO_NAME"] = video_name
            child_env["INPUT_VIDEO_URL"] = file_id
            child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)

            subprocess.run(["python3", "-u", "scripts/yt_upload.py"], env=child_env, check=True)

            if download_tg_video(file_id, local_video_path):
                run_meta_upload(child_env, str(local_video_path), caption)
                local_video_path.unlink(missing_ok=True)

            if PENDING_THUMB_FILE.exists():
                PENDING_THUMB_FILE.unlink(missing_ok=True)
            continue

        # 4. സജഷൻ നമ്പർ (1-12) അല്ലെങ്കിൽ കഥ/ടോപ്പിക്ക് അയച്ചാൽ -> scripts/audio_gen.py
        if text:
            picked = lookup_suggestion_number(text)
            if picked:
                topic_text = picked["title"]
                category_name = picked["category"]
                send_msg(
                    chat_id,
                    f"🎯 നമ്പർ #{picked['num']} ({category_name}) തിരഞ്ഞെടുത്തു: {topic_text}\n"
                    f"വോയിസ് ഓവർ സ്ക്രിപ്റ്റും, ഓഡിയോയും, സീൻ-ബൈ-സീൻ വീഡിയോ പ്രോംപ്റ്റും തയ്യാറാക്കുന്നു..."
                )
            else:
                topic_text = text
                category_name = ""
                send_msg(
                    chat_id,
                    f"🎧 ടോപ്പിക്ക് ലഭിച്ചു ({len(text)} അക്ഷരങ്ങൾ). "
                    f"വോയിസ് ഓവർ സ്ക്രിപ്റ്റും, ഓഡിയോയും, വീഡിയോ പ്രോംപ്റ്റും നിർമ്മിക്കുന്നു..."
                )

            video_name = f"tg_story_{stamp}"
            payload = {
                "story": topic_text,
                "prompt": topic_text,
                "category": category_name,
                "video_name": video_name,
                "chat_id": str(chat_id),
            }
            child_env["STORY_TEXT"] = topic_text
            child_env["INPUT_TEXT"] = topic_text
            child_env["TOPIC_CATEGORY"] = category_name
            child_env["VIDEO_NAME"] = video_name
            child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)

            subprocess.run(["python3", "-u", "scripts/audio_gen.py"], env=child_env, check=True)


if __name__ == "__main__":
    main()
