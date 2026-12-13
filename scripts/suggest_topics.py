import datetime
import json
import os
import random
import re
import uuid
from typing import Any, Dict, List
import requests

HISTORY_FILE = "output/suggestion_history.json"
SUGGESTIONS_FILE = "output/suggestions.json"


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


def get_ist_now() -> datetime.datetime:
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    return datetime.datetime.now(ist)


def is_active_hour_ist(dt: datetime.datetime) -> bool:
    return dt.hour >= 5 or dt.hour == 0


def load_history() -> List[str]:
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return [str(x).strip() for x in data if str(x).strip()]
        except Exception:
            pass
    return []


def save_history(history: List[str], new_items: List[Dict[str, str]]) -> None:
    updated = list(history)
    for item in new_items:
        title = item.get("title", "").strip()
        if title and title not in updated:
            updated.append(title)
    # Keep last 150 topics so Gemini never repeats recent ideas
    updated = updated[-150:]
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(updated, f, ensure_ascii=False, indent=2)


def random_fallback_suggestions(history: List[str]) -> List[Dict[str, str]]:
    pools = {
        "Sentimental": [
            "അച്ഛന്റെ പഴയ ഡയറിയിൽ നിന്ന് മകൻ കണ്ടെത്തിയ രഹസ്യ കുറിപ്പ്",
            "വിദേശത്തേക്ക് പോകുന്ന മകന്റെ ബാഗിൽ അമ്മ ഒളിപ്പിച്ചു വെച്ച പൊതി",
            "വർഷങ്ങൾക്ക് ശേഷം പഴയ അധ്യാപകനെ ബസ് സ്റ്റോപ്പിൽ വെച്ച് കണ്ടുമുട്ടിയ നിമിഷം",
            "റിട്ടയർമെന്റ് ദിവസം സ്കൂൾ വിട്ടിറങ്ങുന്ന അധ്യാപകന്റെ അവസാന നോട്ടം",
            "ആശുപത്രി വരാന്തയിൽ അച്ഛന്റെ കൈ പിടിച്ചിരുന്ന ആ രാത്രി",
            "പഴയ വീട് വിൽക്കുന്നതിന് മുൻപ് മുറ്റത്തെ മാവിനോട് യാത്ര പറയുന്ന മുത്തശ്ശി",
        ],
        "Emotional": [
            "ആദ്യ ശമ്പളം കയ്യിൽ കിട്ടിയപ്പോൾ അമ്മയുടെ കണ്ണിൽ കണ്ട തിളക്കം",
            "മഴയത്ത് കുടയില്ലാതെ മകളെ സ്കൂളിൽ നിന്ന് കൂട്ടിക്കൊണ്ടുവരുന്ന അച്ഛൻ",
            "സഹോദരിയുടെ കല്യാണത്തിന് തന്റെ ഇഷ്ടങ്ങൾ മാറ്റിവെച്ച ചേട്ടന്റെ ത്യാഗം",
            "പ്രവാസിയുടെ ഫോൺ കോളിനായി കാത്തിരിക്കുന്ന വൃദ്ധരായ മാതാപിതാക്കൾ",
            "വിശന്നിരുന്ന കുട്ടിയ്ക്ക് സ്വന്തം ഉച്ചഭക്ഷണം പങ്കുവെച്ച കൂട്ടുകാരൻ",
            "തോറ്റുപോയ മകനെ ചേർത്തുപിടിച്ച് അച്ഛൻ പറഞ്ഞ ഒരൊറ്റ വാക്ക്",
        ],
        "Nostalgia": [
            "90s-ലെ കറന്റ് പോകുന്ന രാത്രികളും മണ്ണെണ്ണ വിളക്കിന് ചുറ്റുമുള്ള കഥകളും",
            "80s-90s സ്കൂൾ ബാഗും മഷിപ്പേനയും പുളിമിഠായിയും",
            "അവധിക്കാലത്ത് തറവാട്ടിലെ കുളത്തിലും മാവിൻ ചുവട്ടിലും കൂടിയ കുട്ടിക്കാലം",
            "പഴയ ദൂരദർശൻ ഞായറാഴ്ച സിനിമയും ആന്റിന തിരിക്കുന്നതും",
            "മഴക്കാലത്ത് കടലാസ് തോണി ഒഴുക്കിവിട്ട 90s വൈകുന്നേരങ്ങൾ",
            "സ്കൂൾ വിട്ടുവരുമ്പോൾ ചായക്കടയിലെ പരിപ്പുവടയും ചൂട് കട്ടൻചായയും",
        ],
        "Fact": [
            "വിമാനത്തിന്റെ ജനാലകൾക്ക് താഴെ ഒരു ചെറിയ ദ്വാരം ഇട്ടിരിക്കുന്നത് എന്തുകൊണ്ട്?",
            "രാത്രിയിൽ നക്ഷത്രങ്ങൾ മിന്നിത്തിളങ്ങുന്നതായും ഗ്രഹങ്ങൾ തിളങ്ങാത്തതായും തോന്നുന്നത് എന്തുകൊണ്ട്?",
            "മഴ പെയ്യുന്നതിന് തൊട്ടുമുൻപ് മണ്ണിന് പ്രത്യേക ഗന്ധം വരുന്നത് എന്തുകൊണ്ട്?",
            "ചിലർക്ക് ഉറക്കത്തിൽ പെട്ടെന്ന് വീഴുന്നത് പോലെ തോന്നി ഞെട്ടി ഉണരുന്നത് എന്തുകൊണ്ട്?",
            "ടയറുകൾക്ക് കറുപ്പ് നിറം മാത്രം നൽകുന്നത് എന്തുകൊണ്ട്?",
            "തണുപ്പുള്ളപ്പോൾ നമ്മുടെ പല്ലുകൾ കൂട്ടിയിടിക്കുന്നത് എന്തുകൊണ്ട്?",
        ],
        "Working Principle": [
            "മൊബൈൽ ഫോൺ തുറന്ന് ഉള്ളിലെ പ്രോസസറും ബാറ്ററിയും ക്യാമറയും പ്രവർത്തിക്കുന്ന ഓപ്പൺ വ്യൂ",
            "ജെറ്റ് എയർക്രാഫ്റ്റ് എൻജിൻ തുറന്ന് ഉള്ളിൽ വായു കത്തുന്ന രീതി കാണിക്കുന്ന ഓപ്പൺ വ്യൂ",
            "ഫ്രിഡ്ജിന്റെ ഉൾഭാഗം തുറന്ന് കംപ്രസ്സറും ഗ്യാസും തണുപ്പ് ഉണ്ടാക്കുന്ന ഓപ്പൺ വ്യൂ",
            "മൈക്രോവേവ് ഓവൻ തുറന്ന് ഉള്ളിൽ ഭക്ഷണം ചൂടാകുന്ന രീതി കാണിക്കുന്ന ഓപ്പൺ വ്യൂ",
            "ഹെലികോപ്റ്ററിന്റെ റോട്ടർ ബ്ലേഡും ഗിയർബോക്സും പ്രവർത്തിക്കുന്ന ഓപ്പൺ വ്യൂ",
            "വാഷിംഗ് മെഷീൻ തുറന്ന് ഉള്ളിലെ മോട്ടോറും ഡ്രമ്മും പ്രവർത്തിക്കുന്ന ഓപ്പൺ വ്യൂ",
        ],
        "Comedy": [
            "ഭാര്യയുടെ പിറന്നാൾ മറന്നുപോയ ഭർത്താവിന്റെ തന്ത്രപരമായ രക്ഷപ്പെടൽ",
            "ഹോട്ടലിൽ മെനു നോക്കി 'ഇവിടെ എന്താ സ്പെഷ്യൽ?' എന്ന് ചോദിക്കുന്ന കോമഡി",
            "ഗൂഗിൾ മാപ്പ് നോക്കി വഴിതെറ്റി കാട്ടിൽ കയറിയ കൂട്ടുകാരുടെ അബദ്ധം",
            "പുതിയ ഫോൺ വാങ്ങി അച്ഛന് ഫീച്ചറുകൾ പഠിപ്പിച്ചുകൊടുക്കുന്ന മകന്റെ അവസ്ഥ",
            "ജിമ്മിൽ ആദ്യ ദിവസം പോയി പിറ്റേന്ന് എഴുന്നേൽക്കാൻ പറ്റാത്ത യുവാവിന്റെ അവസ്ഥ",
            "കല്യാണ വീട്ടിൽ ഫോട്ടോയ്ക്ക് പോസ് ചെയ്യാൻ നിൽക്കുന്ന ബന്ധുക്കളുടെ കോമഡി",
        ],
    }

    used = set(history)
    result: List[Dict[str, str]] = []
    num = 1
    for cat in ["Sentimental", "Emotional", "Nostalgia", "Fact", "Working Principle", "Comedy"]:
        candidates = [t for t in pools[cat] if t not in used]
        if len(candidates) < 2:
            candidates = list(pools[cat])
        picked = random.sample(candidates, 2)
        for title in picked:
            result.append({"num": num, "category": cat, "title": title})
            num += 1
    return result


def generate_12_suggestions(keys: List[str], ist_str: str, history: List[str]) -> List[Dict[str, str]]:
    creative_seeds = [
        "Focus on unexpected everyday twists, relatable Kerala family/village moments, and unique objects.",
        "Focus on deep human bonds, surprising scientific curiosities, and clever mechanical cutaways.",
        "Focus on heartfelt unspoken emotions, rare 90s memories, and witty situational humor.",
        "Focus on dramatic turning points, fascinating everyday engineering, and warm nostalgic details.",
        "Focus on emotional reunions, mind-blowing nature/physics facts, and hilarious misunderstandings.",
    ]
    chosen_seed = random.choice(creative_seeds)
    nonce = uuid.uuid4().hex[:8]

    avoid_block = ""
    if history:
        recent_list = "\n".join(f"- {t}" for t in history[-45:])
        avoid_block = (
            "\nCRITICAL RULE - DO NOT REPEAT OR PARAPHRASE ANY OF THESE RECENTLY USED TOPICS:\n"
            f"{recent_list}\n"
        )

    prompt = (
        f"Session ID: {nonce} | Current Time: {ist_str} IST.\n"
        f"Creative Direction: {chosen_seed}\n"
        "Generate 12 completely fresh, original, viral Malayalam short-video / reel topic ideas.\n"
        "Provide EXACTLY 2 brand-new ideas for EACH of these 6 categories in exact order (1 to 12):\n"
        "1-2: Sentimental (Heart-touching relationships, sacrifices, unspoken love)\n"
        "3-4: Emotional (Moving real-life moments, empathy, life lessons)\n"
        "5-6: Nostalgia (80s / 90s Kerala childhood, school, rain, old TV/radio, village memories)\n"
        "7-8: Fact (Surprising 'Why/How' facts in science, human body, aviation, space, or daily life)\n"
        "9-10: Working Principle (3D/2D Open-view cutaway showing inside parts & working of machines/gadgets like Turbine, Smartphone, MRI, Gearbox, Inverter, Rocket, etc.)\n"
        "11-12: Comedy (Relatable funny Malayalam situational comedy skits)\n"
        f"{avoid_block}\n"
        "Write vivid, specific, natural Malayalam titles (not generic one-word labels).\n"
        "Return ONLY valid JSON array of 12 objects:\n"
        '[{"num": 1, "category": "Sentimental", "title": "..."}, ...]'
    )

    # Shuffle keys so load is distributed evenly
    shuffled_keys = list(keys)
    random.shuffle(shuffled_keys)

    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for key in shuffled_keys:
            try:
                resp = requests.post(
                    f"{url}?key={key}",
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "temperature": 1.15,
                            "topP": 0.95,
                        },
                    },
                    timeout=60,
                )
                if resp.status_code == 200:
                    raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                    match = re.search(r"\[.*\]", raw, re.DOTALL)
                    if match:
                        parsed = json.loads(match.group(0))
                        if isinstance(parsed, list) and len(parsed) >= 12:
                            cleaned: List[Dict[str, str]] = []
                            cats = [
                                "Sentimental", "Sentimental",
                                "Emotional", "Emotional",
                                "Nostalgia", "Nostalgia",
                                "Fact", "Fact",
                                "Working Principle", "Working Principle",
                                "Comedy", "Comedy",
                            ]
                            for idx in range(12):
                                item = parsed[idx] if isinstance(parsed[idx], dict) else {}
                                title = str(item.get("title") or "").strip()
                                cat = str(item.get("category") or cats[idx]).strip()
                                if title:
                                    cleaned.append({"num": idx + 1, "category": cat, "title": title})
                            if len(cleaned) == 12:
                                return cleaned
            except Exception:
                continue

    return random_fallback_suggestions(history)


def format_message(items: List[Dict[str, str]], ist_str: str) -> str:
    lines = [f"🕒 *ഹവേർലി ടോപ്പിക്ക് സജഷനുകൾ* ({ist_str} IST)", "ഇഷ്ടപ്പെട്ട നമ്പർ (1–12) റിപ്ലൈ ചെയ്യുക:\n"]
    current_cat = ""
    for item in items:
        cat = item["category"]
        if cat != current_cat:
            lines.append(f"*{cat}*")
            current_cat = cat
        lines.append(f"{item['num']}. {item['title']}")
    return "\n".join(lines)


def main() -> None:
    now_ist = get_ist_now()
    if os.environ.get("FORCE_RUN", "").lower() != "true" and not is_active_hour_ist(now_ist):
        print(f"Outside active window (5 AM - 12 AM IST). Current IST: {now_ist.strftime('%Y-%m-%d %H:%M')}")
        return

    keys = get_api_keys()
    if not keys:
        raise RuntimeError("No GEMINI_API_KEY configured.")

    os.makedirs("output", exist_ok=True)
    history = load_history()
    ist_str = now_ist.strftime("%d %b, %I:%M %p")
    items = generate_12_suggestions(keys, ist_str, history)

    with open(SUGGESTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(
            {"generated_at_ist": now_ist.isoformat(), "items": items},
            f,
            ensure_ascii=False,
            indent=2,
        )
    save_history(history, items)

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID.")

    msg = format_message(items, ist_str)
    resp = requests.post(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        data={"chat_id": chat_id, "text": msg[:4000], "parse_mode": "Markdown"},
        timeout=30,
    )
    if resp.status_code != 200:
        plain_msg = msg.replace("*", "")
        requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            data={"chat_id": chat_id, "text": plain_msg[:4000]},
            timeout=30,
        )
    print(f"Sent 12 unique hourly suggestions for {ist_str} IST.")


if __name__ == "__main__":
    main()
