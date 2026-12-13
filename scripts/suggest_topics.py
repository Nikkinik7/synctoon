import datetime
import json
import os
import re
from typing import Any, Dict, List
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


def get_ist_now() -> datetime.datetime:
    ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    return datetime.datetime.now(ist)


def is_active_hour_ist(dt: datetime.datetime) -> bool:
    # Active from 05:00 AM IST (5) through 12:00 AM midnight IST (0)
    return dt.hour >= 5 or dt.hour == 0


def fallback_suggestions() -> List[Dict[str, str]]:
    return [
        {"num": 1, "category": "Sentimental", "title": "വർഷങ്ങൾക്ക് ശേഷം പഴയ അധ്യാപകനെ കണ്ടുമുട്ടിയ നിമിഷം"},
        {"num": 2, "category": "Sentimental", "title": "മഴയത്ത് കുടയില്ലാതെ നടന്ന അച്ഛന്റെ ഓർമ്മ"},
        {"num": 3, "category": "Emotional", "title": "ആദ്യ ശമ്പളം കൊണ്ട് അമ്മയ്ക്ക് വാങ്ങിയ ചെറിയ സമ്മാനം"},
        {"num": 4, "category": "Emotional", "title": "വീട് വിട്ട് പോകുന്ന ദിവസം അമ്മയുടെ മൗനം"},
        {"num": 5, "category": "Nostalgia", "title": "90s-ലെ മുത്തശ്ശിക്കഥകളും മണ്ണെണ്ണ വിളക്കും"},
        {"num": 6, "category": "Nostalgia", "title": "80s-90s സ്കൂൾ ബാഗും മിഠായിപ്പൊതിയും"},
        {"num": 7, "category": "Fact", "title": "രാത്രിയിൽ ആകാശത്ത് നക്ഷത്രങ്ങൾ മിന്നിത്തിളങ്ങുന്നത് എന്തുകൊണ്ട്?"},
        {"num": 8, "category": "Fact", "title": "ഉള്ളി മുറിക്കുമ്പോൾ കണ്ണിൽ നിന്ന് വെള്ളം വരുന്നത് എന്തുകൊണ്ട്?"},
        {"num": 9, "category": "Working Principle", "title": "മൊബൈൽ ഫോൺ തുറന്ന് ഉള്ളിലെ പ്രോസസറും ബാറ്ററിയും കാണിക്കുന്ന ഓപ്പൺ വ്യൂ"},
        {"num": 10, "category": "Working Principle", "title": "എയർക്രാഫ്റ്റ് എൻജിൻ തുറന്ന് ഉള്ളിൽ വായു കത്തുന്ന രീതി കാണിക്കുന്ന ഓപ്പൺ വ്യൂ"},
        {"num": 11, "category": "Comedy", "title": "ഭാര്യയുടെ പിറന്നാൾ മറന്നുപോയ ഭർത്താവിന്റെ രക്ഷപ്പെടൽ സ്കിറ്റ്"},
        {"num": 12, "category": "Comedy", "title": "ഹോട്ടലിൽ മെനു നോക്കി 'എന്താണ് നല്ലത്?' എന്ന് ചോദിക്കുന്ന കോമഡി"},
    ]


def generate_12_suggestions(keys: List[str], ist_str: str) -> List[Dict[str, str]]:
    prompt = (
        f"Current time: {ist_str} IST.\n"
        "Generate 12 fresh, engaging Malayalam short-video / reel topic ideas for a Malayalam audience.\n"
        "You MUST provide EXACTLY 2 ideas for EACH of these 6 categories in this exact order (numbers 1 to 12):\n"
        "1-2: Sentimental\n"
        "3-4: Emotional\n"
        "5-6: Nostalgia (80s / 90s childhood memories in Kerala)\n"
        "7-8: Fact (Why/how something happens in everyday life or nature)\n"
        "9-10: Working Principle (Open-view cutaway showing inside parts & working of Mobile, Engine, Aircraft, Refrigerator, etc.)\n"
        "11-12: Comedy (Funny relatable skit/situation)\n\n"
        "Keep each idea concise, vivid, and written in natural Malayalam.\n"
        "Return ONLY valid JSON list of 12 objects with keys: "
        '[{"num": 1, "category": "Sentimental", "title": "..."}, ...]'
    )

    models = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]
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

    return fallback_suggestions()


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

    ist_str = now_ist.strftime("%d %b, %I:%M %p")
    items = generate_12_suggestions(keys, ist_str)

    os.makedirs("output", exist_ok=True)
    with open("output/suggestions.json", "w", encoding="utf-8") as f:
        json.dump(
            {"generated_at_ist": now_ist.isoformat(), "items": items},
            f,
            ensure_ascii=False,
            indent=2,
        )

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
        # Fallback without Markdown in case of special characters
        plain_msg = msg.replace("*", "")
        requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            data={"chat_id": chat_id, "text": plain_msg[:4000]},
            timeout=30,
        )
    print(f"Sent 12 hourly suggestions for {ist_str} IST.")


if __name__ == "__main__":
    main()
