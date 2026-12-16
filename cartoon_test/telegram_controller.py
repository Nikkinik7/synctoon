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

STATE_FILE = "cartoon_test/bot_state.json"

STYLE_NAMES = {
    "ricks-clips": "🎬 Rick's Clips (Remotion 2D/3D Studio)",
    "kerala-puppet": "🌴 Kerala Puppet 2D (കേരളീയ സ്റ്റൈൽ)",
    "kurzgesagt": "🎨 Kurzgesagt (കളർഫുൾ 2D വെക്റ്റർ)",
    "stick-figure": "🏃 Stick-Figure (സ്റ്റിക്മാൻ ക്യാരക്ടർ)",
    "breakdown": "📋 Whiteboard / Breakdown",
    "chalkboard": "🖍️ Chalkboard (ചോക്ക് ആർട്ട്)",
    "vintage": "📜 Vintage Nostalgia (നൊസ്റ്റാൾജിയ)",
    "dan-koe": "🖤 Dan Koe (മിനിമൽ ആർട്ട്)"
}

DEFAULT_TEST_STORY = (
    "ഒരു മനഃശാസ്ത്രജ്ഞൻ തന്റെ ക്ലാസ്സിൽ സ്ട്രെസ് മാനേജ്‌മെന്റിനെക്കുറിച്ച് സംസാരിക്കുകയായിരുന്നു. "
    "അപ്രതീക്ഷിതമായി അദ്ദേഹം മേശപ്പുറത്തിരുന്ന, പകുതി വെള്ളം നിറച്ച ഒരു ഗ്ലാസ് കയ്യിലെടുത്തു ഉയർത്തിപ്പിടിച്ചു. "
    "ക്ലാസ്സിലുണ്ടായിരുന്നവരെല്ലാം കരുതിയത്, ഈ ഗ്ലാസ് പകുതി നിറഞ്ഞതാണോ അതോ പകുതി ഒഴിഞ്ഞതാണോ എന്ന സ്ഥിരം ചോദ്യമായിരിക്കും എന്നാണ്."
)


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "style" not in data:
                    data["style"] = "ricks-clips"
                return data
        except Exception:
            pass
    return {"last_update_id": 0, "ideas": [], "current_story": "", "current_title": "", "style": "ricks-clips"}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def send_tg_message(text, target_chat=None, reply_markup=None):
    cid = target_chat or CHAT_ID
    payload = {"chat_id": cid, "text": text[:4000]}
    if reply_markup:
        payload["reply_markup"] = json.dumps(reply_markup)
    r = requests.post(f"{TG_BASE}/sendMessage", data=payload, timeout=30)
    print(f"SendMessage status: {r.status_code}")


def answer_callback(callback_id, text=""):
    requests.post(f"{TG_BASE}/answerCallbackQuery", data={"callback_query_id": callback_id, "text": text}, timeout=15)


def send_style_menu(current_style):
    keyboard = {
        "inline_keyboard": [
            [{"text": "🎬 Rick's Clips (Remotion Studio)", "callback_data": "set_style:ricks-clips"}],
            [{"text": "🌴 Kerala Puppet 2D (കേരള സ്റ്റൈൽ)", "callback_data": "set_style:kerala-puppet"}],
            [{"text": "🎨 Kurzgesagt (2D വെക്റ്റർ)", "callback_data": "set_style:kurzgesagt"}],
            [{"text": "🏃 Stick-Figure (സ്റ്റിക്മാൻ)", "callback_data": "set_style:stick-figure"}],
            [{"text": "📋 Whiteboard / Breakdown", "callback_data": "set_style:breakdown"}],
            [{"text": "🖍️ Chalkboard (ചോക്ക് ആർട്ട്)", "callback_data": "set_style:chalkboard"}],
            [{"text": "📜 Vintage Nostalgia (നൊസ്റ്റാൾജിയ)", "callback_data": "set_style:vintage"}],
            [{"text": "🖤 Dan Koe (മിനിമൽ ആർട്ട്)", "callback_data": "set_style:dan-koe"}]
        ]
    }
    cur_label = STYLE_NAMES.get(current_style, current_style)
    msg = (
        f"🎭 നിലവിലെ ആനിമേഷൻ സ്റ്റൈൽ: {cur_label}\n\n"
        "താഴെ കാണുന്നവയിൽ ഏത് സ്റ്റൈലാണ് വേണ്ടതെന്ന് തിരഞ്ഞെടുക്കുക:\n"
        "💡 API ക്വാട്ട ഉപയോഗിക്കാതെ ടെസ്റ്റ് ചെയ്യാൻ /test എന്ന് അയക്കുക."
    )
    send_tg_message(msg, reply_markup=keyboard)


def generate_three_ideas():
    prompt = """
Generate 3 short, emotional, nostalgic, or moral Malayalam story ideas (each 2 sentences) suitable for a 45-second 2D animated YouTube Short.
Return ONLY valid JSON:
{"ideas": [{"title": "Malayalam & English SEO Title", "summary": "2-sentence Malayalam idea"}, ...]}
"""
    raw = call_gemini_text(prompt, expect_json=True)
    return json.loads(raw, strict=False)["ideas"][:3]


def send_hourly_ideas(target_chat=None):
    state = load_state()
    ideas = generate_three_ideas()
    state["ideas"] = ideas
    save_state(state)

    cur_label = STYLE_NAMES.get(state.get("style", "ricks-clips"), "Rick's Clips")
    msg = f"💡 പുതിയ 3 സ്റ്റോറി ഐഡിയകൾ (സ്റ്റൈൽ: {cur_label}):\n\n"
    for i, item in enumerate(ideas, 1):
        msg += f"{i}️⃣ {item['title']}\n{item['summary']}\n\n"
    msg += "👉 തിരഞ്ഞെടുക്കാൻ 1, 2, അല്ലെങ്കിൽ 3 അയക്കുക.\n🧪 API ഇല്ലാതെ ടെസ്റ്റ് ചെയ്യാൻ /test അയക്കുക.\n🎭 സ്റ്റൈൽ മാറ്റാൻ /style അയക്കുക."
    send_tg_message(msg, target_chat=target_chat)


def expand_idea_to_script(idea_obj):
    prompt = f"""
Write a short, engaging Malayalam story script (4 to 5 sentences, ~40 seconds) based on this idea:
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


async def process_single_update(upd, state):
    if "callback_query" in upd:
        cb = upd["callback_query"]
        cb_id = cb["id"]
        data = cb.get("data", "")
        sender_id = str(cb["from"]["id"])
        if sender_id != CHAT_ID:
            return

        if data == "open_style_menu":
            answer_callback(cb_id, "സ്റ്റൈൽ മെനു തുറക്കുന്നു...")
            send_style_menu(state.get("style", "ricks-clips"))
            return

        if data.startswith("set_style:"):
            chosen_style = data.split(":", 1)[1].strip()
            state["style"] = chosen_style
            save_state(state)
            label = STYLE_NAMES.get(chosen_style, chosen_style)
            answer_callback(cb_id, f"സ്റ്റൈൽ മാറ്റി: {chosen_style}")
            send_tg_message(f"✅ ആനിമേഷൻ സ്റ്റൈൽ '{label}' ആയി സെറ്റ് ചെയ്തു!\n\nഇനി /test അയച്ച് API ക്വാട്ട ഉപയോഗിക്കാതെ ടെസ്റ്റ് ചെയ്യാം, അല്ലെങ്കിൽ നിങ്ങളുടെ കഥ അയക്കുക.")
            return

        if data == "approve_yt":
            answer_callback(cb_id, "YouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യുന്നു...")
            if not os.path.exists(OUTPUT_VIDEO):
                send_tg_message("⚠️ അപ്‌ലോഡ് ചെയ്യാനുള്ള വീഡിയോ ഫയൽ കണ്ടെത്തിയില്ല. ദയവായി വീണ്ടും സ്ക്രിപ്റ്റ് അയക്കുക.")
                return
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
            send_tg_message("✏️ എന്തൊക്കെ മാറ്റങ്ങളാണ് വേണ്ടതെന്ന് Modify: ... എന്ന് തുടങ്ങി ടൈപ്പ് ചെയ്ത് അയക്കുക.")
        return

    msg = upd.get("message", {})
    sender_id = str(msg.get("chat", {}).get("id", ""))
    if sender_id != CHAT_ID:
        return

    active_style = state.get("style", "ricks-clips")

    audio_obj = msg.get("audio") or msg.get("voice")
    if audio_obj:
        if not state.get("current_story"):
            send_tg_message("⚠️ ആദ്യം ഒരു കഥയോ സ്ക്രിപ്റ്റോ അയക്കുക, അതിനുശേഷം ഓഡിയോ അയച്ചാൽ വീഡിയോയിൽ അറ്റാച്ച് ചെയ്യാം.")
            return
        send_tg_message("🎙️ പുതിയ ഓഡിയോ ലഭിച്ചു! വീഡിയോ റീ-റെൻഡർ ചെയ്യുന്നു...")
        custom_audio_file = f"{WORK_DIR}/user_custom_audio.mp3"
        download_telegram_file(audio_obj["file_id"], custom_audio_file)
        await build_video_from_story(state["current_story"], custom_audio_path=custom_audio_file, style=active_style)
        return

    text = msg.get("text", "").strip()
    if not text:
        return

    if text.lower() in ["/style", "style", "/styles"]:
        send_style_menu(active_style)
        return

    # /test or test: <story> -> Uses Edge-TTS only (0 Gemini API calls!)
    if text.lower() == "/test" or text.lower().startswith("/test ") or text.lower().startswith("test:"):
        if text.lower() == "/test":
            test_story = state.get("current_story") or DEFAULT_TEST_STORY
        elif text.lower().startswith("/test "):
            test_story = text[6:].strip() or DEFAULT_TEST_STORY
        else:
            test_story = text.split(":", 1)[1].strip() or DEFAULT_TEST_STORY

        send_tg_message(f"🧪 TEST MODE (0 Gemini API calls): Edge-TTS ഓഡിയോയും '{active_style}' വീഡിയോയും നിർമ്മിക്കുന്നു...")
        state["current_story"] = test_story
        state["current_title"] = "Malayalam Test Story | @Kuttettan #Shorts"
        save_state(state)
        await build_video_from_story(test_story, style=active_style, test_mode=True)
        return

    if text in ["1", "2", "3"]:
        idx = int(text) - 1
        ideas = state.get("ideas", [])
        if idx >= len(ideas):
            ideas = generate_three_ideas()
            state["ideas"] = ideas

        chosen = ideas[idx]
        send_tg_message(f"⏳ '{chosen['title']}' ({active_style}) തയ്യാറാക്കുന്നു (1-2 മിനിറ്റ്)...")
        full_script = expand_idea_to_script(chosen)
        state["current_story"] = full_script
        state["current_title"] = f"{chosen['title']} | @Kuttettan #Shorts"
        save_state(state)
        await build_video_from_story(full_script, style=active_style)

    elif text.lower().startswith("modify:"):
        if not state.get("current_story"):
            send_tg_message("⚠️ മാറ്റം വരുത്താൻ നിലവിൽ സ്ക്രിപ്റ്റ് ഒന്നുമില്ല.")
            return
        instruction = text.split(":", 1)[1].strip()
        send_tg_message("🔄 കഥയും സീനുകളും പുതുക്കി വീഡിയോ നിർമ്മിക്കുന്നു...")
        updated_story = modify_existing_story(state["current_story"], instruction)
        state["current_story"] = updated_story
        save_state(state)
        await build_video_from_story(updated_story, style=active_style)

    elif text.lower() in ["/ideas", "ideas", "/start"]:
        send_hourly_ideas()

    elif len(text) > 20 and not text.startswith("/"):
        story_body = text
        for prefix, st_key in [
            ("rick:", "ricks-clips"),
            ("ricks:", "ricks-clips"),
            ("remotion:", "ricks-clips"),
            ("kerala:", "kerala-puppet"),
            ("puppet:", "kerala-puppet"),
            ("stick:", "stick-figure"),
            ("stickman:", "stick-figure"),
            ("kurzgesagt:", "kurzgesagt"),
            ("breakdown:", "breakdown"),
            ("whiteboard:", "breakdown"),
            ("chalk:", "chalkboard"),
            ("vintage:", "vintage"),
            ("dankoe:", "dan-koe")
        ]:
            if text.lower().startswith(prefix):
                active_style = st_key
                story_body = text.split(":", 1)[1].strip()
                break

        send_tg_message(f"🎬 സ്ക്രിപ്റ്റ് ലഭിച്ചു! '{STYLE_NAMES.get(active_style, active_style)}' സ്റ്റൈലിൽ വീഡിയോ നിർമ്മിക്കുന്നു...")
        state["current_story"] = story_body
        state["current_title"] = "Malayalam Story | @Kuttettan #Shorts"
        save_state(state)
        await build_video_from_story(story_body, style=active_style)


async def main_poll():
    if not BOT_TOKEN or not CHAT_ID:
        print("CARTOON_BOT_TOKEN or TELEGRAM_CHAT_ID missing!")
        return

    wh_info = requests.get(f"{TG_BASE}/getWebhookInfo", timeout=15).json()
    saved_wh = wh_info.get("result", {}).get("url", "")
    if saved_wh:
        requests.get(f"{TG_BASE}/deleteWebhook", timeout=15)

    try:
        state = load_state()
        offset = state.get("last_update_id", 0) + 1
        resp = requests.get(f"{TG_BASE}/getUpdates", params={"offset": offset, "timeout": 10}, timeout=20).json()
        updates = resp.get("result", [])
        print(f"Fetched {len(updates)} updates from Telegram.")

        if not updates:
            return

        for upd in updates:
            state["last_update_id"] = upd["update_id"]
        save_state(state)

        latest_upd = updates[-1]
        await process_single_update(latest_upd, state)
    finally:
        if saved_wh:
            requests.get(f"{TG_BASE}/setWebhook", params={"url": saved_wh, "drop_pending_updates": "true"}, timeout=15)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "poll"
    if mode == "hourly":
        send_hourly_ideas()
    else:
        asyncio.run(main_poll())
