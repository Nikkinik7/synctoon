import os
import re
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
PENDING_MD_FILE = pathlib.Path("output/pending_seo.md")
PENDING_UPLOAD_FILE = pathlib.Path("output/pending_upload.json")
PENDING_TARGET_FILE = pathlib.Path("output/pending_target.json")

TARGET_LABELS = {
    "all": "All 3 (YT + FB + IG)",
    "yt_ig": "YT + IG",
    "yt_fb": "YT + FB",
    "fb_ig": "FB + IG",
    "yt": "YT Only",
    "fb": "FB Only",
    "ig": "IG Only",
}


def tg_api(method, params=None):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    if params:
        payload = {
            k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
            for k, v in params.items()
        }
        data = urllib.parse.urlencode(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data)
    else:
        req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_msg(chat_id, text, reply_markup=None):
    try:
        params = {"chat_id": chat_id, "text": text[:3500]}
        if reply_markup is not None:
            params["reply_markup"] = reply_markup
        tg_api("sendMessage", params)
    except Exception as e:
        print("Send error:", e)


def answer_callback(callback_query_id, text=""):
    try:
        tg_api(
            "answerCallbackQuery",
            {"callback_query_id": callback_query_id, "text": text[:180]},
        )
    except Exception as e:
        print("Callback answer error:", e)


def build_target_keyboard():
    return {
        "inline_keyboard": [
            [
                {"text": "All 3 (YT+FB+IG)", "callback_data": "target:all"},
            ],
            [
                {"text": "YT + IG", "callback_data": "target:yt_ig"},
                {"text": "YT + FB", "callback_data": "target:yt_fb"},
                {"text": "FB + IG", "callback_data": "target:fb_ig"},
            ],
            [
                {"text": "YT Only", "callback_data": "target:yt"},
                {"text": "FB Only", "callback_data": "target:fb"},
                {"text": "IG Only", "callback_data": "target:ig"},
            ],
        ]
    }


def save_offset(next_offset):
    STATE_FILE.write_text(json.dumps({"offset": next_offset}), encoding="utf-8")
    print(f"Saved offset -> {next_offset}")


def download_tg_file(file_id, out_path):
    info = tg_api("getFile", {"file_id": file_id})
    tg_path = info.get("result", {}).get("file_path")
    if not tg_path:
        return False
    dl_url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{tg_path}"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(dl_url, str(out_path))
    return out_path.exists() and out_path.stat().st_size > 0


def run_meta_upload(child_env, video_source, caption, md_path="", targets="fb,ig"):
    if not pathlib.Path("meta_upload.py").exists():
        print("meta_upload.py not found in repository root; skipping Meta upload.")
        return

    meta_env = child_env.copy()
    meta_env["VIDEO_SOURCE"] = video_source
    meta_env["REEL_CAPTION"] = caption
    meta_env["UPLOAD_TARGETS"] = targets
    if md_path:
        meta_env["SEO_MD_PATH"] = md_path

    subprocess.run(["python3", "-u", "meta_upload.py"], env=meta_env, check=True)


def load_pending_md_text():
    if PENDING_MD_FILE.exists():
        try:
            return PENDING_MD_FILE.read_text(encoding="utf-8", errors="ignore").strip()
        except Exception as e:
            print("Pending MD read error:", e)
    return ""


def try_sync_file_from_git(rel_path):
    p = pathlib.Path(rel_path)
    if p.exists():
        return True
    try:
        subprocess.run(["git", "fetch", "origin", "main"], check=False, timeout=20)
        r = subprocess.run(
            ["git", "show", f"origin/main:{rel_path}"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if r.returncode == 0 and r.stdout:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(r.stdout, encoding="utf-8")
            print(f"Restored {rel_path} from origin/main")
            return True
    except Exception as exc:
        print(f"Git sync error for {rel_path}:", exc)
    return p.exists()


def save_pending_target(target_key, chat_id, cq=None):
    msg_obj = (cq or {}).get("message") or {}
    msg_text = msg_obj.get("text") or ""
    url_match = re.search(r"URL:\s*(https?://\S+)", msg_text)
    fid_match = re.search(r"FILE_ID:\s*(\S+)", msg_text)

    payload = {
        "target_key": target_key,
        "chat_id": str(chat_id),
        "url": url_match.group(1).strip() if url_match else "",
        "file_id": fid_match.group(1).strip() if fid_match else "",
        "saved_at": int(time.time()),
    }
    PENDING_TARGET_FILE.parent.mkdir(parents=True, exist_ok=True)
    PENDING_TARGET_FILE.write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Saved pending target -> {payload}")
    return payload


def load_pending_target():
    if try_sync_file_from_git(str(PENDING_TARGET_FILE)):
        try:
            return json.loads(PENDING_TARGET_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            print("Pending target read error:", e)
    return None


def load_pending_upload(target_info=None, stamp=None):
    if try_sync_file_from_git(str(PENDING_UPLOAD_FILE)):
        try:
            return json.loads(PENDING_UPLOAD_FILE.read_text(encoding="utf-8"))
        except Exception as e:
            print("Pending upload read error:", e)

    if target_info:
        stamp = stamp or time.strftime("%Y%m%d_%H%M%S")
        chat_id = target_info.get("chat_id", "")
        raw_url = (target_info.get("url") or "").strip()
        file_id = (target_info.get("file_id") or "").strip()
        md_path = str(PENDING_MD_FILE) if try_sync_file_from_git(str(PENDING_MD_FILE)) else ""
        thumb_path = str(PENDING_THUMB_FILE) if try_sync_file_from_git(str(PENDING_THUMB_FILE)) else ""

        if raw_url:
            return {
                "chat_id": str(chat_id),
                "source_type": "url",
                "raw_source": raw_url,
                "caption": load_pending_md_text(),
                "thumbnail_path": thumb_path,
                "seo_md_path": md_path,
                "video_name": f"yt_{stamp}",
            }
        if file_id:
            return {
                "chat_id": str(chat_id),
                "source_type": "file",
                "raw_source": file_id,
                "file_name": f"yt_{stamp}.mp4",
                "caption": load_pending_md_text(),
                "thumbnail_path": thumb_path,
                "seo_md_path": md_path,
                "video_name": f"yt_{stamp}",
            }
    return None


def execute_pending_upload(pending_data, target_key):
    chat_id = pending_data["chat_id"]
    source_type = pending_data["source_type"]
    raw_source = pending_data["raw_source"]
    file_name = pending_data.get("file_name", "video.mp4")
    effective_caption = pending_data.get("caption", "")
    thumb_path = pending_data.get("thumbnail_path", "")
    md_path = pending_data.get("seo_md_path", "")
    video_name = pending_data.get("video_name", f"yt_{time.strftime('%Y%m%d_%H%M%S')}")

    target_map = {
        "all": ("yt", "fb,ig"),
        "yt_ig": ("yt", "ig"),
        "yt_fb": ("yt", "fb"),
        "fb_ig": ("", "fb,ig"),
        "yt": ("yt", ""),
        "fb": ("", "fb"),
        "ig": ("", "ig"),
    }
    yt_mode, meta_targets = target_map.get(target_key, ("yt", "fb,ig"))
    label = TARGET_LABELS.get(target_key, target_key)

    send_msg(chat_id, f"🚀 {label} തിരഞ്ഞെടുത്തു! അപ്‌ലോഡ് ആരംഭിക്കുന്നു...")

    child_env = os.environ.copy()
    child_env["TELEGRAM_CHAT_ID"] = str(chat_id)
    child_env["CAPTION"] = effective_caption
    child_env["THUMBNAIL_PATH"] = thumb_path
    child_env["SEO_MD_PATH"] = md_path
    child_env["VIDEO_NAME"] = video_name

    local_video_path = pathlib.Path(f"output/{video_name}.mp4")
    video_for_meta = raw_source

    if source_type == "url":
        payload = {
            "video_url": raw_source,
            "caption": effective_caption,
            "thumbnail_path": thumb_path,
            "seo_md_path": md_path,
            "video_name": video_name,
            "chat_id": str(chat_id),
        }
        child_env["INPUT_VIDEO_URL"] = raw_source
        child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)
    else:
        payload = {
            "file_id": raw_source,
            "file_name": file_name,
            "caption": effective_caption,
            "thumbnail_path": thumb_path,
            "seo_md_path": md_path,
            "video_name": video_name,
            "chat_id": str(chat_id),
        }
        child_env["FILE_ID"] = raw_source
        child_env["FILE_NAME"] = file_name
        child_env["INPUT_VIDEO_URL"] = raw_source
        child_env["EVENT_PAYLOAD"] = json.dumps(payload, ensure_ascii=False)

    try:
        if yt_mode == "yt":
            subprocess.run(
                ["python3", "-u", "scripts/yt_upload.py"], env=child_env, check=True
            )

        if meta_targets:
            if source_type == "file":
                if download_tg_file(raw_source, local_video_path):
                    video_for_meta = str(local_video_path)
            run_meta_upload(
                child_env,
                video_for_meta,
                effective_caption,
                md_path=md_path,
                targets=meta_targets,
            )
    except Exception as exc:
        send_msg(chat_id, f"❌ Upload error ({label}): {exc}")
        raise
    finally:
        if local_video_path.exists():
            local_video_path.unlink(missing_ok=True)

    for p in (PENDING_THUMB_FILE, PENDING_MD_FILE, PENDING_UPLOAD_FILE, PENDING_TARGET_FILE):
        if p.exists():
            p.unlink(missing_ok=True)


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

    params = {
        "offset": offset,
        "timeout": 3,
        "allowed_updates": ["message", "edited_message", "callback_query"],
    }

    for attempt in range(3):
        try:
            return tg_api("getUpdates", params)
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
            offset = int(json.loads(STATE_FILE.read_text(encoding="utf-8")).get("offset", 0))
        except Exception:
            offset = 0

    print(f"Polling Telegram with offset={offset}")
    res = fetch_updates_safely(offset)
    updates = res.get("result", [])
    next_offset = offset

    if updates:
        print(f"Received {len(updates)} updates.")

        for upd in updates:
            upd_id = int(upd.get("update_id", 0))
            stamp = time.strftime("%Y%m%d_%H%M%S")
            cq = upd.get("callback_query")

            if cq:
                cq_id = cq.get("id")
                data = (cq.get("data") or "").strip()
                chat_id = cq.get("message", {}).get("chat", {}).get("id")
                print(f"Callback update_id={upd_id} data={data} chat_id={chat_id}")

                if data.startswith("target:") and chat_id:
                    target_key = data.split(":", 1)[1]
                    answer_callback(
                        cq_id, f"Selected: {TARGET_LABELS.get(target_key, target_key)}"
                    )
                    target_info = save_pending_target(target_key, chat_id, cq=cq)
                    pending_data = load_pending_upload(target_info=target_info, stamp=stamp)

                    if pending_data:
                        execute_pending_upload(pending_data, target_key)
                    else:
                        print("Queued target; waiting for pending_upload.json on next run.")
                        send_msg(
                            chat_id,
                            f"✅ {TARGET_LABELS.get(target_key, target_key)} ക്യൂ ചെയ്തു. വീഡിയോ/ലിങ്ക് റെഡിയാകുമ്പോൾ അപ്‌ലോഡ് തുടങ്ങും.",
                        )
                next_offset = max(next_offset, upd_id + 1)
                save_offset(next_offset)
                continue

            msg = upd.get("message") or upd.get("edited_message") or {}
            chat_id = msg.get("chat", {}).get("id")
            text = (msg.get("text") or "").strip()
            caption = (msg.get("caption") or "").strip()

            if not chat_id:
                next_offset = max(next_offset, upd_id + 1)
                save_offset(next_offset)
                continue

            if text.lower() in ["hi", "hello", "/start"]:
                send_msg(
                    chat_id,
                    "✅ YTReelBot സജീവമാണ്!\n"
                    "• 1–12 നമ്പർ അയച്ചാൽ സ്ക്രിപ്റ്റ് + ഓഡിയോ + വീഡിയോ പ്രോംപ്റ്റ് കിട്ടും.\n"
                    "• തംബ്‌നെയിൽ ഫോട്ടോ → .md ഫയൽ → വീഡിയോ / Drive ലിങ്ക് അയച്ചാൽ താഴെ ബട്ടണുകൾ വരും; ഏത് പ്ലാറ്റ്‌ഫോമിലേക്ക് വേണമെന്ന് തിരഞ്ഞെടുക്കാം.",
                )
                next_offset = max(next_offset, upd_id + 1)
                save_offset(next_offset)
                continue

            photos = msg.get("photo")
            if photos:
                best_photo = photos[-1]
                if download_tg_file(best_photo["file_id"], PENDING_THUMB_FILE):
                    print(f"Saved thumbnail -> {PENDING_THUMB_FILE}")
                    send_msg(
                        chat_id,
                        "🖼️ തംബ്‌നെയിൽ ഫോട്ടോ സേവ് ചെയ്തു! ഇനി .md ഫയലോ വീഡിയോ / Drive ലിങ്കോ അയക്കൂ.",
                    )
                next_offset = max(next_offset, upd_id + 1)
                save_offset(next_offset)
                continue

            doc = msg.get("document")
            if doc and doc.get("file_id"):
                doc_name = (doc.get("file_name") or "").lower()
                if doc_name.endswith((".md", ".txt")):
                    if download_tg_file(doc["file_id"], PENDING_MD_FILE):
                        print(f"Saved SEO doc -> {PENDING_MD_FILE}")
                        send_msg(
                            chat_id,
                            f"📄 SEO ഫയൽ ({doc.get('file_name')}) സേവ് ചെയ്തു! ഇനി വീഡിയോ അല്ലെങ്കിൽ Drive ലിങ്ക് അയക്കൂ.",
                        )
                    next_offset = max(next_offset, upd_id + 1)
                    save_offset(next_offset)
                    continue

            if text and (
                "drive.google.com" in text or text.startswith(("http://", "https://"))
            ):
                parts = text.split(None, 1)
                raw_url = parts[0].strip()
                inline_caption = parts[1].strip() if len(parts) > 1 else ""
                md_text = load_pending_md_text()
                md_path = str(PENDING_MD_FILE) if PENDING_MD_FILE.exists() else ""
                thumb_path = str(PENDING_THUMB_FILE) if PENDING_THUMB_FILE.exists() else ""

                pending_data = {
                    "chat_id": str(chat_id),
                    "source_type": "url",
                    "raw_source": raw_url,
                    "caption": inline_caption or md_text,
                    "thumbnail_path": thumb_path,
                    "seo_md_path": md_path,
                    "video_name": f"yt_{stamp}",
                }
                PENDING_UPLOAD_FILE.parent.mkdir(parents=True, exist_ok=True)
                PENDING_UPLOAD_FILE.write_text(
                    json.dumps(pending_data, ensure_ascii=False), encoding="utf-8"
                )
                print(f"Wrote {PENDING_UPLOAD_FILE} for url={raw_url}")

                send_msg(
                    chat_id,
                    f"🔗 വീഡിയോ ലിങ്ക് സേവ് ചെയ്തു! ഏത് പ്ലാറ്റ്‌ഫോമിലേക്കാണ് പോസ്റ്റ് ചെയ്യേണ്ടതെന്ന് തിരഞ്ഞെടുക്കൂ:\nURL: {raw_url}",
                    reply_markup=build_target_keyboard(),
                )
                next_offset = max(next_offset, upd_id + 1)
                save_offset(next_offset)
                continue

            video = msg.get("video") or msg.get("document") or msg.get("animation")
            if video and video.get("file_id"):
                file_id = video["file_id"]
                file_name = video.get("file_name", f"yt_{stamp}.mp4")
                md_text = load_pending_md_text()
                md_path = str(PENDING_MD_FILE) if PENDING_MD_FILE.exists() else ""
                thumb_path = str(PENDING_THUMB_FILE) if PENDING_THUMB_FILE.exists() else ""

                pending_data = {
                    "chat_id": str(chat_id),
                    "source_type": "file",
                    "raw_source": file_id,
                    "file_name": file_name,
                    "caption": caption or md_text,
                    "thumbnail_path": thumb_path,
                    "seo_md_path": md_path,
                    "video_name": f"yt_{stamp}",
                }
                PENDING_UPLOAD_FILE.parent.mkdir(parents=True, exist_ok=True)
                PENDING_UPLOAD_FILE.write_text(
                    json.dumps(pending_data, ensure_ascii=False), encoding="utf-8"
                )
                print(f"Wrote {PENDING_UPLOAD_FILE} for file_id={file_id}")

                send_msg(
                    chat_id,
                    f"📤 വീഡിയോ സേവ് ചെയ്തു! ഏത് പ്ലാറ്റ്‌ഫോമിലേക്കാണ് പോസ്റ്റ് ചെയ്യേണ്ടതെന്ന് തിരഞ്ഞെടുക്കൂ:\nFILE_ID: {file_id}",
                    reply_markup=build_target_keyboard(),
                )
                next_offset = max(next_offset, upd_id + 1)
                save_offset(next_offset)
                continue

            if text:
                child_env = os.environ.copy()
                child_env["TELEGRAM_CHAT_ID"] = str(chat_id)
                picked = lookup_suggestion_number(text)
                if picked:
                    topic_text = picked["title"]
                    category_name = picked["category"]
                    send_msg(
                        chat_id,
                        f"🎯 നമ്പർ #{picked['num']} ({category_name}) തിരഞ്ഞെടുത്തു: {topic_text}\n"
                        f"വോയിസ് ഓവർ സ്ക്രിപ്റ്റും, ഓഡിയോയും, സീൻ-ബൈ-സീൻ വീഡിയോ പ്രോംപ്റ്റും തയ്യാറാക്കുന്നു...",
                    )
                else:
                    topic_text = text
                    category_name = ""
                    send_msg(
                        chat_id,
                        f"🎧 ടോപ്പിക്ക് ലഭിച്ചു ({len(text)} അക്ഷരങ്ങൾ). "
                        f"വോയിസ് ഓവർ സ്ക്രിപ്റ്റും, ഓഡിയോയും, വീഡിയോ പ്രോംപ്റ്റും നിർമ്മിക്കുന്നു...",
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

                subprocess.run(
                    ["python3", "-u", "scripts/audio_gen.py"], env=child_env, check=True
                )

            next_offset = max(next_offset, upd_id + 1)
            save_offset(next_offset)

    # പുതിയ update ഇല്ലെങ്കിലും, മുൻപ് ക്യൂ ആയ target-ഉം upload-ഉം ഉണ്ടെങ്കിൽ അടുത്ത cron-ൽ അപ്‌ലോഡ് ചെയ്യും
    target_info = load_pending_target()
    if target_info and target_info.get("target_key"):
        pending_data = load_pending_upload(target_info=target_info)
        if pending_data:
            print(f"Executing queued target={target_info['target_key']}")
            execute_pending_upload(pending_data, target_info["target_key"])
            return

    if not updates:
        print("No new messages in Telegram.")


if __name__ == "__main__":
    main()
