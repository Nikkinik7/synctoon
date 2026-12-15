import os
import sys
import json
import asyncio
import requests

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from ai_director_engine import call_gemini_text, build_video_from_story, WORK_DIR, OUTPUT_VIDEO
from youtube_uploader import upload_video_to_youtube

BOT_TOKEN = os.environ.get("CARTOON_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TG_BASE = "".join(["ht", "tps://", "api.telegram.org/bot", BOT_TOKEN])
TG_FILE_BASE = "".join(["ht", "tps://", "api.telegram.org/file/bot", BOT_TOKEN])

STATE_FILE = f"{WORK_DIR}/bot_state.json"

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"last_update_id": 0, "ideas": [], "current_story": "", "current_title": ""}

def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def send_tg_message(text, target_chat=None):
    cid = target_chat or CHAT_ID
    r = requests.post(f"{TG_BASE}/sendMessage", data={"chat_id": cid, "text": text[:4000]}, timeout=30)
    print(f"SendMessage status: {r.status_code}")

def answer_callback(callback_id, text=""):
    requests.post(f"{TG_BASE}/answerCallbackQuery", data={"callback_query_id": callback_id, "text": text}, timeout=15)

def send_hourly_ideas(target_chat=None):
    state = load_state()
    prompt = """
Generate 3 short, emotional, nostalgic, or moral Malayalam story ideas (each 2 sentences) suitable for a 45-second 2D animated YouTube Short.
Return ONLY valid JSON:
{"ideas": [{"title": "Malayalam & English SEO Title", "summary": "2-sentence Malayalam idea"}, ...]}
"""
    raw = call_gemini_text(prompt, expect_json=True)
    ideas = json.loads(raw)["ideas"][:3]
    state["ideas"] = ideas
    save_state(state)

    msg = "💡 പുതിയ 3 കാർട്ടൂൺ സ്റ്റോറി ഐഡിയകൾ തയ്യാറായി:\n\n"
    for i, item in enumerate(ideas, 1):
        msg += f"{i}️⃣ {item['title']}\n{item['summary']}\n\n"
    msg += "👉 ഏതെങ്കിലും ഒന്ന് തിരഞ്ഞെടുക്കാൻ 1, 2, അല്ലെങ്കിൽ 3 എന്ന് അയക്കുക. അല്ലെങ്കിൽ നിങ്ങളുടെ സ്വന്തം മലയാളം സ്ക്രിപ്റ്റ് നേരിട്ട് അയക്കുക!"
    send_tg_message(msg, target_chat=target_chat)

def expand_idea_to_script(idea_obj):
    prompt = f"""
Write a short, engaging Malayalam story script (4 to 5 sentences, ~45 seconds) based on this idea:
Title: {idea_obj['title']}
Idea: {idea_obj['summary']}

Rules:
- Use natural spoken Malayalam.
- Put double quotes "..." ONLY when a character speaks dialogue.
- Return ONLY the Malayalam story text, nothing else.
"""
    return call_gemini_text(prompt, expect_json=False).strip()

def modify_existing_story(old_story, instruction):
    prompt = f"""
Modify this Malayalam story according to the user's instruction while keeping it 4 to 5 sentences long. Keep double quotes "..." ONLY for spoken dialogue.
Original Story: {old_story}
User Modification Request: {instruction}

Return ONLY the updated Malayalam story text.
"""
    return call_gemini_text(prompt, expect_json=False).strip()

def download_telegram_file(file_id, save_path):
    r = requests.get(f"{TG_BASE}/getFile", params={"file_id": file_id}, timeout=30).json()
    file_path = r["result"]["file_path"]
    file_data = requests.get(f"{TG_FILE_BASE}/{file_path}", timeout=60).content
    with open(save_path, "wb") as f:
        f.write(file_data)
    return save_path

async def process_telegram_updates():
    if not BOT_TOKEN or not CHAT_ID:
        print("CARTOON_BOT_TOKEN or TELEGRAM_CHAT_ID missing!")
        return

    # Webhook താൽക്കാലികമായി ഒഴിവാക്കി പുതിയ മെസ്സേജുകൾ വായിക്കുന്നു, ശേഷം Webhook തിരികെ സെറ്റ് ചെയ്യുന്നു
    wh_info = requests.get(f"{TG_BASE}/getWebhookInfo", timeout=15).json()
    saved_webhook_url = wh_info.get("result", {}).get("url", "")
    if saved_webhook_url:
        requests.get(f"{TG_BASE}/deleteWebhook", timeout=15)

    try:
        state = load_state()
        offset = state.get("last_update_id", 0) + 1
        resp = requests.get(f"{TG_BASE}/getUpdates", params={"offset": offset, "timeout": 10}, timeout=20).json()

        updates = resp.get("result", [])
        if not updates:
            print("No new Telegram messages.")
            return

        for upd in updates:
            state["last_update_id"] = upd["update_id"]
            save_state(state)

            if "callback_query" in upd:
                cb = upd["callback_query"]
                cb_id = cb["id"]
                data = cb.get("data", "")
                sender_id = str(cb["from"]["id"])
                if sender_id != CHAT_ID:
                    continue

                if data == "approve_yt":
                    answer_callback(cb_id, "YouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യുന്നു...")
                    if not os.path.exists(OUTPUT_VIDEO):
                        send_tg_message("⚠️ അപ്‌ലോഡ് ചെയ്യാനുള്ള വീഡിയോ ഫയൽ കണ്ടെത്തിയില്ല. ദയവായി വീണ്ടും സ്ക്രിപ്റ്റ് അയക്കുക.")
                        continue
                    send_tg_message("⏳ YouTube-ലേക്ക് വീഡിയോ അപ്‌ലോഡ് ചെയ്യുന്നു, അല്പം കാത്തിരിക്കുക...")
                    try:
                        title = state.get("current_title") or "Malayalam Moral Story | @Kuttettan #Shorts"
                        desc = f"{state.get('current_story', '')}\n\n#MalayalamStory #Kuttettan #Animation #Shorts"
                        yt_link = upload_video_to_youtube(OUTPUT_VIDEO, title, desc)
                        send_tg_message(f"✅ വീഡിയോ YouTube-ൽ വിജയകരമായി പബ്ലിഷ് ചെയ്തു!\n🔗 Link: {yt_link}")
                    except Exception as e:
                        send_tg_message(f"❌ YouTube അപ്‌ലോഡ് പിഴവ്: {e}")

                elif data == "modify_req":
                    answer_callback(cb_id, "മാറ്റങ്ങൾ ടൈപ്പ് ചെയ്ത് അയക്കുക")
                    send_tg_message("✏️ എന്തൊക്കെ മാറ്റങ്ങളാണ് വേണ്ടതെന്ന് Modify: ... എന്ന് തുടങ്ങി ടൈപ്പ് ചെയ്ത് അയക്കുക.\n(ഉദാ: Modify: അമ്മയ്ക്ക് പച്ച സാരി നൽകുക, അവസാനം മഴ പെയ്യിക്കുക)")
                continue

            msg = upd.get("message", {})
            sender_id = str(msg.get("chat", {}).get("id", ""))
            if sender_id != CHAT_ID:
                continue

            audio_obj = msg.get("audio") or msg.get("voice")
            if audio_obj:
                if not state.get("current_story"):
                    send_tg_message("⚠️ ആദ്യം ഒരു കഥയോ സ്ക്രിപ്റ്റോ അയക്കുക, അതിനുശേഷം ഓഡിയോ അയച്ചാൽ വീഡിയോയിൽ അറ്റാച്ച് ചെയ്യാം.")
                    continue
                send_tg_message("🎙️ നിങ്ങൾ അയച്ച പുതിയ ഓഡിയോ ലഭിച്ചു! പഴയ ഓഡിയോ മാറ്റി വീഡിയോ റീ-റെൻഡർ ചെയ്യുന്നു...")
                custom_audio_file = f"{WORK_DIR}/user_custom_audio.mp3"
                download_telegram_file(audio_obj["file_id"], custom_audio_file)
                await build_video_from_story(state["current_story"], custom_audio_path=custom_audio_file)
                continue

            text = msg.get("text", "").strip()
            if not text:
                continue

            if text in ["1", "2", "3"]:
                idx = int(text) - 1
                ideas = state.get("ideas", [])
                if idx < len(ideas):
                    chosen = ideas[idx]
                    send_tg_message(f"⏳ {chosen['title']} എന്നതിന്റെ പൂർണ്ണ സ്ക്രിപ്റ്റും വീഡിയോയും തയ്യാറാക്കുന്നു...")
                    full_script = expand_idea_to_script(chosen)
                    state["current_story"] = full_script
                    state["current_title"] = f"{chosen['title']} | @Kuttettan #Shorts"
                    save_state(state)
                    await build_video_from_story(full_script)
                else:
                    send_tg_message("⚠️ നിലവിൽ സേവ് ചെയ്ത ഐഡിയകൾ ഇല്ല. /ideas എന്ന് അയക്കുക.")

            elif text.lower().startswith("modify:"):
                if not state.get("current_story"):
                    send_tg_message("⚠️ മാറ്റം വരുത്താൻ നിലവിൽ സ്ക്രിപ്റ്റ് ഒന്നുമില്ല.")
                    continue
                instruction = text.split(":", 1)[1].strip()
                send_tg_message("🔄 നിങ്ങളുടെ നിർദ്ദേശപ്രകാരം കഥയും സീനുകളും പുതുക്കി വീഡിയോ നിർമ്മിക്കുന്നു...")
                updated_story = modify_existing_story(state["current_story"], instruction)
                state["current_story"] = updated_story
                save_state(state)
                await build_video_from_story(updated_story)

            elif text.lower() in ["/ideas", "ideas", "/start"]:
                send_hourly_ideas()

            elif len(text) > 25 and not text.startswith("/"):
                send_tg_message("🎬 നിങ്ങളുടെ സ്ക്രിപ്റ്റ് ലഭിച്ചു! സീനുകൾ അനലൈസ് ചെയ്ത് വീഡിയോ നിർമ്മിക്കുന്നു (1-2 മിനിറ്റ്)...")
                state["current_story"] = text
                state["current_title"] = "Malayalam Nostalgia Story | @Kuttettan #Shorts"
                save_state(state)
                await build_video_from_story(text)
    finally:
        # പണി കഴിഞ്ഞാലുടൻ Google Apps Script Webhook തിരികെ ആക്ടീവ് ആക്കുന്നു
        if saved_webhook_url:
            requests.get(f"{TG_BASE}/setWebhook", params={"url": saved_webhook_url}, timeout=15)

if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "poll"
    if mode == "hourly":
        send_hourly_ideas()
    else:
        asyncio.run(process_telegram_updates())
