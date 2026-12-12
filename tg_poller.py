import os
import json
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
            send_msg(chat_id, "✅ GitHub Direct Poller സജീവമാണ്! എത്ര വലിയ സ്ക്രിപ്റ്റും ഇനി അയക്കാം.")
            continue

        # വീഡിയോ അയച്ചാൽ
        video = msg.get("video") or msg.get("document")
        if video and video.get("file_id"):
            send_msg(chat_id, "📤 വീഡിയോ GitHub-ൽ ലഭിച്ചു! YouTube upload തുടങ്ങുന്നു...")
            pathlib.Path("video_task.json").write_text(
                json.dumps({
                    "chat_id": chat_id,
                    "file_id": video["file_id"],
                    "file_name": video.get("file_name", "video.mp4"),
                    "caption": caption
                }, ensure_ascii=False),
                encoding="utf-8"
            )
            # നിങ്ങളുടെ YouTube upload സ്ക്രിപ്റ്റ് ഉണ്ടെങ്കിൽ താഴെയുള്ള വരി അൺകമന്റ് ചെയ്യുക:
            # subprocess.run(["python3", "upload_youtube.py"], check=True)
            continue

        # വലിയ സ്ക്രിപ്റ്റ് ടെക്സ്റ്റ് അയച്ചാൽ
        if text:
            pathlib.Path("story.txt").write_text(text, encoding="utf-8")
            send_msg(chat_id, f"🎧 സ്ക്രിപ്റ്റ് ലഭിച്ചു ({len(text)} അക്ഷരങ്ങൾ). story.txt ആയി സേവ് ചെയ്തു!")
            # നിങ്ങളുടെ ഓഡിയോ ജനറേഷൻ സ്ക്രിപ്റ്റിന്റെ പേര് താഴെ കൊടുക്കുക (ഉദാ: main.py / generate_audio.py):
            # subprocess.run(["python3", "main.py"], check=True)

    STATE_FILE.write_text(json.dumps({"offset": max_update_id}), encoding="utf-8")

if __name__ == "__main__":
    main()
