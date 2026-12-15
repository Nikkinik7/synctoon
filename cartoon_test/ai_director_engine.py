import os
import re
import json
import math
import time
import wave
import base64
import random
import asyncio
import subprocess
import urllib.request
import requests
from PIL import Image, ImageDraw, ImageFont

# ==========================================
# 1. SYNCTOON SECRETS & AUTO MODEL DISCOVERY
# ==========================================
def load_gemini_keys():
    keys = []
    multi = os.environ.get("GEMINI_API_KEYS", "")
    if multi.strip():
        for k in re.split(r"[,\s\n]+", multi.strip()):
            if k.strip() and k.strip() not in keys:
                keys.append(k.strip())
    for i in range(1, 6):
        k = os.environ.get(f"GEMINI_API_KEY_{i}", "").strip()
        if k and k not in keys:
            keys.append(k)
    single = os.environ.get("GEMINI_API_KEY", "").strip()
    if single and single not in keys:
        keys.append(single)
    return keys

API_KEYS = load_gemini_keys()
GEMINI_BASE = "".join(["ht", "tps://", "generativelanguage.googleapis.com/v1beta/models"])

def discover_available_models(api_key):
    url = f"{GEMINI_BASE}?key={api_key}"
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text_models, tts_models = [], []
            for m in data.get("models", []):
                name = m.get("name", "").replace("models/", "")
                methods = m.get("supportedGenerationMethods", [])
                if "generateContent" in methods:
                    if "tts" in name.lower():
                        tts_models.append(name)
                    elif "flash" in name.lower() and "image" not in name.lower() and "audio" not in name.lower():
                        text_models.append(name)
            return text_models, tts_models
    except Exception:
        return [], []

_disc_text, _disc_tts = discover_available_models(API_KEYS[0]) if API_KEYS else ([], [])
TEXT_MODELS = list(dict.fromkeys(_disc_text + [
    "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-2.0-flash"
]))
TTS_MODELS = list(dict.fromkeys(_disc_tts + ["gemini-2.5-flash-preview-tts"]))

WIDTH, HEIGHT = 720, 1280
FPS = 24
WORK_DIR = "cartoon_test/work"
OUTPUT_VIDEO = "cartoon_test/preview_output.mp4"
os.makedirs(WORK_DIR, exist_ok=True)

def call_gemini_text(prompt, expect_json=False):
    if not API_KEYS:
        raise RuntimeError("No Gemini API keys found!")
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.35}
    }
    if expect_json:
        payload["generationConfig"]["responseMimeType"] = "application/json"
    data = json.dumps(payload).encode("utf-8")
    last_err = None

    for model_name in TEXT_MODELS:
        for idx, key in enumerate(API_KEYS, 1):
            url = f"{GEMINI_BASE}/{model_name}:generateContent?key={key}"
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    return res["candidates"][0]["content"]["parts"][0]["text"]
            except Exception as e:
                last_err = e
                if "404" in str(e):
                    break
                time.sleep(1)
    raise RuntimeError(f"All models failed: {last_err}")

# ==========================================
# 2. FIX 1: MULTI-VOICE DIALOGUE & NARRATION SPLITTER
# ==========================================
def split_narration_and_dialogue(text, speaker_role):
    """
    "..." ഉള്ള ഡയലോഗുകളും പുറത്തുള്ള നറേഷനും കൃത്യമായി വേർതിരിക്കുന്നു.
    ഡയലോഗ് = കഥാപാത്രത്തിന്റെ ശബ്ദം (വായ അനങ്ങും)
    നറേഷൻ = സ്ഥിരം Narrator ശബ്ദം (വായ അനങ്ങില്ല)
    """
    parts = re.split(r'("[^"]+")', text)
    segments = []
    for p in parts:
        p_clean = p.strip()
        if not p_clean:
            continue
        if p_clean.startswith('"') and p_clean.endswith('"'):
            spoken = p_clean.strip('"').strip()
            if spoken:
                voice_type = "female" if speaker_role in ["woman", "grandmother", "girl"] else "male_char"
                segments.append({"text": spoken, "is_dialogue": True, "voice_type": voice_type})
        else:
            segments.append({"text": p_clean, "is_dialogue": False, "voice_type": "narrator"})
    return segments

def generate_gemini_tts(text, out_wav, voice_type="narrator"):
    voice_map = {
        "narrator": "Puck",
        "female": "Aoede",
        "male_char": "Charon"
    }
    voice_name = voice_map.get(voice_type, "Puck")
    payload = {
        "contents": [{"parts": [{"text": f"Read this Malayalam line naturally with clear emotion: {text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}}
        }
    }
    data = json.dumps(payload).encode("utf-8")

    for tts_model in TTS_MODELS:
        for key in API_KEYS:
            url = f"{GEMINI_BASE}/{tts_model}:generateContent?key={key}"
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    part = res["candidates"][0]["content"]["parts"][0]
                    if "inlineData" in part:
                        raw_pcm = base64.b64decode(part["inlineData"]["data"])
                        with wave.open(out_wav, "wb") as wf:
                            wf.setnchannels(1)
                            wf.setsampwidth(2)
                            wf.setframerate(24000)
                            wf.writeframes(raw_pcm)
                        return True
            except Exception as e:
                if "404" in str(e):
                    break
    return False

async def generate_fallback_tts(text, out_mp3, voice_type="narrator"):
    import edge_tts
    voice = "ml-IN-SobhanaNeural" if voice_type == "female" else "ml-IN-MidhunNeural"
    rate = "+0%" if voice_type != "narrator" else "-5%"
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    await communicate.save(out_mp3)

def get_audio_duration(file_path):
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", file_path]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return max(0.5, float(res.stdout.strip()))

# ==========================================
# 3. DEEP SCENE REASONING (WITH CONTINUITY & PROPS)
# ==========================================
def analyze_story_deeply(story_text):
    prompt = f"""
You are a master 2D Animation Director. Break this Malayalam story into 4 to 6 sequential scenes.
Rules:
1. "narration": Exact Malayalam sentence(s) for this scene. Keep quotes "..." ONLY around spoken dialogue.
2. "location_id": Short unique snake_case ID for the place (e.g., "appu_bedroom", "house_courtyard", "village_road"). If two scenes happen in the SAME place, use the EXACT SAME "location_id" so the background stays consistent!
3. "weather": "clear", "rainy", "cloudy", or "night".
4. "background_details": Detailed description of walls, sky, trees, furniture, clock, photos, buildings, etc.
5. "props_list": 8 to 10 background objects (clock, photo frame, table, trees, etc.).
6. "characters": List of characters present:
   - "name": string
   - "role": MUST be one of ["man", "woman", "grandmother", "boy", "girl"]
   - "dress_color": e.g., "blue", "yellow", "green", "red", "purple", "orange"
   - "action": MUST be one of ["standing", "walking", "running", "sitting", "looking_window", "happy", "shocked"]
   - "holding_item": MUST be one of ["none", "tea_cup", "umbrella", "book", "bag", "plate"]
   - "x_pos": integer between 160 and 560
7. "speaking_character": Name of character speaking ONLY if "narration" has quotes "...". Else null.

Story:
{story_text}

Return ONLY valid JSON with root key "scenes".
"""
    raw = call_gemini_text(prompt, expect_json=True)
    return json.loads(raw)["scenes"]

# ==========================================
# 4. FIX 4 & 5: ARCHITECTURAL ENVIRONMENT & CACHED CONTINUITY
# ==========================================
def draw_see_through_window(draw, wx, wy, ww, wh, frame_idx, weather="cloudy"):
    """ജനൽ ഒരിക്കലും കട്ട തവിട്ടുനിറം ആകില്ല; ഉള്ളിലൂടെ പുറത്തെ ആകാശവും മരങ്ങളും മഴയും കാണും"""
    sky = (110, 145, 175) if weather in ["rainy", "cloudy"] else (135, 206, 245)
    draw.rectangle([wx, wy, wx + ww, wy + wh], fill=sky, outline=(85, 50, 28), width=10)
    # പുറത്തെ പച്ച കുന്നുകളും മരങ്ങളും
    draw.ellipse([wx + 10, wy + wh - 80, wx + ww - 10, wy + wh + 20], fill=(38, 115, 48))
    sway = math.sin(frame_idx * 0.08) * 8
    draw.ellipse([wx + 25 + sway, wy + 45, wx + ww - 25 + sway, wy + wh - 25], fill=(48, 145, 58))
    # മഴയുണ്ടെങ്കിൽ ജനലിലൂടെ മഴത്തുള്ളികൾ കാണാം
    if weather == "rainy":
        for r in range(8):
            rx = wx + 20 + ((r * 23 + frame_idx * 3) % max(10, ww - 30))
            ry = wy + 15 + ((r * 31 + frame_idx * 12) % max(10, wh - 30))
            draw.line([rx, ry, rx - 4, ry + 14], fill=(210, 235, 255), width=2)
    # ജനൽ അഴികൾ (Window Bars & Cross Frame)
    mid_x = wx + ww // 2
    mid_y = wy + wh // 2
    draw.line([mid_x, wy, mid_x, wy + wh], fill=(85, 50, 28), width=8)
    draw.line([wx, mid_y, wx + ww, mid_y], fill=(85, 50, 28), width=8)
    for bx in range(wx + 35, wx + ww - 20, 35):
        draw.line([bx, wy, bx, wy + wh], fill=(60, 38, 22), width=3)

def draw_rich_fallback_environment(draw, location_id, weather, frame_idx):
    """AI കോഡ് ഫെയിൽ ആയാലും ഒരിക്കലും Blank Grey വരില്ല; സമ്പൂർണ്ണ മുറിയോ പുറംകാഴ്ചയോ വരയ്ക്കും"""
    loc = location_id.lower()
    if any(k in loc for k in ["room", "kitchen", "house", "home", "hall", "bedroom"]):
        # ചുമരും നിലവും
        draw.rectangle([0, 0, WIDTH, 780], fill=(242, 232, 210))
        draw.rectangle([0, 770, WIDTH, 785], fill=(165, 120, 80))
        draw.rectangle([0, 785, WIDTH, HEIGHT], fill=(145, 102, 68))
        # ജനൽ (പുറത്തെ കാഴ്ച സഹിതം)
        draw_see_through_window(draw, 430, 170, 210, 230, frame_idx, weather)
        # ചുമരിലെ ക്ലോക്ക് (ചലിക്കുന്ന സൂചി)
        draw.ellipse([110, 165, 205, 260], fill=(255, 255, 255), outline=(55, 38, 25), width=6)
        ang = frame_idx * 0.04
        draw.line([157, 212, 157 + math.cos(ang) * 30, 212 + math.sin(ang) * 30], fill=(20, 20, 20), width=3)
        draw.line([157, 212, 157, 188], fill=(180, 40, 40), width=3)
        # ഫോട്ടോ ഫ്രെയിം
        draw.rectangle([245, 175, 365, 265], fill=(185, 215, 235), outline=(95, 55, 30), width=7)
        draw.ellipse([275, 205, 335, 255], fill=(55, 135, 65))
        # മേശയും കസേരയും
        draw.rectangle([80, 580, 290, 600], fill=(125, 78, 42))
        draw.rectangle([100, 600, 118, 785], fill=(105, 62, 32))
        draw.rectangle([252, 600, 270, 785], fill=(105, 62, 32))
    else:
        # പുറംകാഴ്ച (മുറ്റം / റോഡ് / കാട്)
        sky = (85, 105, 125) if weather in ["rainy", "cloudy"] else (120, 195, 245)
        draw.rectangle([0, 0, WIDTH, 780], fill=sky)
        draw.ellipse([-80, 560, 460, 840], fill=(34, 98, 44))
        draw.ellipse([300, 540, 840, 840], fill=(28, 84, 38))
        # വീടിന്റെ വരാന്ത പശ്ചാത്തലത്തിൽ
        draw.rectangle([120, 430, 600, 780], fill=(238, 224, 198), outline=(140, 110, 85), width=3)
        draw.polygon([(80, 430), (360, 290), (640, 430)], fill=(168, 56, 44))
        draw.rectangle([310, 540, 410, 780], fill=(105, 62, 34))
        # നിലം
        draw.rectangle([0, 780, WIDTH, HEIGHT], fill=(95, 82, 70))
        if weather == "rainy":
            for r in range(60):
                rx = (r * 37 + frame_idx * 5) % WIDTH
                ry = (r * 53 + frame_idx * 24) % 960
                draw.line([rx, ry, rx - 5, ry + 18], fill=(195, 225, 250), width=2)

def generate_scene_drawing_code(scene, scene_idx):
    prompt = f"""
Write a standalone Python function named `draw_custom_scene_{scene_idx}(draw, frame_idx, width, height)` using PIL.ImageDraw (`draw`).
Canvas size: width={WIDTH}, height={HEIGHT}. Ground/floor is at y=780 to 960. Keep y=970 to 1280 empty for subtitles.

Location: {scene['location_id']} (Weather: {scene.get('weather', 'clear')})
Background: {scene['background_details']}
Props to draw clearly: {json.dumps(scene['props_list'], ensure_ascii=False)}

CRITICAL VISUAL RULES:
- If drawing any window, NEVER fill it with brown or solid dark color! Always fill the window glass with light blue/grey sky, green swaying trees (`math.sin(frame_idx * 0.08)`), and thin window bars on top.
- Draw rich, colorful 2D vector objects with outlines (`outline=(40, 40, 40)`).
- Do NOT draw human characters.
- Do NOT import anything (`math` and `random` are global).
- Return ONLY pure Python code, no markdown.
"""
    code = call_gemini_text(prompt, expect_json=False)
    code = re.sub(r"^```python\s*", "", code.strip())
    code = re.sub(r"^```\s*", "", code)
    code = re.sub(r"```$", "", code).strip()
    return code

# ==========================================
# 5. FIX 2, 3 & 6: UPGRADED CHARACTERS (SAREE, POSES, HELD ITEMS)
# ==========================================
COLOR_MAP = {
    "red": (205, 58, 48), "blue": (42, 108, 178), "green": (42, 138, 72),
    "yellow": (228, 178, 38), "white": (245, 245, 245), "orange": (228, 112, 38),
    "purple": (132, 62, 168), "brown": (125, 75, 45), "pink": (225, 105, 145)
}

def parse_color(c_name):
    if not c_name:
        return (42, 108, 178)
    for k, v in COLOR_MAP.items():
        if k in c_name.lower():
            return v
    return (42, 108, 178)

def draw_held_prop(draw, item, hx, hy, frame_idx):
    if item == "tea_cup":
        # സോസറും ചായക്കപ്പും ആവി പറക്കുന്നതും
        draw.ellipse([hx - 18, hy + 8, hx + 18, hy + 16], fill=(245, 245, 245), outline=(50, 50, 50), width=2)
        draw.rounded_rectangle([hx - 11, hy - 10, hx + 11, hy + 10], radius=4, fill=(255, 255, 255), outline=(50, 50, 50), width=2)
        steam = math.sin(frame_idx * 0.25) * 4
        draw.arc([hx - 6 + steam, hy - 26, hx + 4 + steam, hy - 12], start=90, end=270, fill=(240, 240, 240), width=2)
    elif item == "umbrella":
        draw.line([hx, hy + 15, hx, hy - 175], fill=(40, 40, 45), width=5)
        draw.pieslice([hx - 120, hy - 235, hx + 120, hy - 115], start=180, end=360, fill=(195, 38, 48), outline=(40, 20, 20), width=3)
    elif item == "book":
        draw.rectangle([hx - 18, hy - 12, hx + 18, hy + 12], fill=(45, 115, 185), outline=(30, 30, 30), width=2)
    elif item == "bag":
        draw.rounded_rectangle([hx - 16, hy, hx + 16, hy + 34], radius=5, fill=(145, 85, 42), outline=(40, 25, 15), width=2)

def draw_character_entity(draw, char_info, frame_idx, scene_progress, is_speaking):
    base_x = int(char_info.get("x_pos", 360))
    action = char_info.get("action", "standing").lower()
    role = char_info.get("role", "man").lower()
    dress_col = parse_color(char_info.get("dress_color") or char_info.get("shirt_color", "blue"))
    held_item = char_info.get("holding_item", "none").lower()

    # നടക്കുകയോ ഓടുകയോ ആണെങ്കിൽ X-axis-ൽ ചലനം നൽകുന്നു
    if "run" in action:
        cx = int(base_x + (scene_progress - 0.5) * 180)
    elif "walk" in action:
        cx = int(base_x + (scene_progress - 0.5) * 110)
    else:
        cx = base_x
    cx = max(120, min(WIDTH - 120, cx))

    scale = 0.78 if role in ["boy", "girl"] else 1.0
    cy = 720 if role in ["boy", "girl"] else 665

    is_move = ("walk" in action or "run" in action)
    speed = 0.65 if "run" in action else 0.32
    bob = abs(math.sin(frame_idx * speed)) * 8 * scale if is_move else 0
    cy -= bob

    skin = (234, 184, 144)
    skin_shadow = (208, 156, 116)
    outline = (38, 32, 28)
    hair_color = (225, 225, 230) if "grand" in role else (24, 24, 28)
    is_female = role in ["woman", "grandmother", "girl"]

    # 1. കാലുകൾ (ഇരിക്കുകയാണെങ്കിൽ മടക്കിയ നിലയിൽ)
    if "sit" in action:
        draw.rounded_rectangle([cx - 25 * scale, cy + 120 * scale, cx + 35 * scale, cy + 145 * scale], radius=8, fill=skin, outline=outline, width=2)
        draw.rounded_rectangle([cx + 15 * scale, cy + 125 * scale, cx + 35 * scale, cy + 205 * scale], radius=8, fill=skin, outline=outline, width=2)
    else:
        swing = math.sin(frame_idx * speed) * 16 * scale if is_move else 0
        draw.rounded_rectangle([cx - 24 * scale + swing, cy + 150 * scale, cx - 8 * scale + swing, cy + 230 * scale], radius=7, fill=skin_shadow, outline=outline, width=2)
        draw.rounded_rectangle([cx + 8 * scale - swing, cy + 150 * scale, cx + 24 * scale - swing, cy + 230 * scale], radius=7, fill=skin, outline=outline, width=2)

    # 2. വസ്ത്രം (സ്ത്രീകൾക്ക് സാരിയും മുന്താണിയും / പുരുഷന്മാർക്ക് ഷർട്ടും മുണ്ടും)
    if is_female:
        # സാരി / പാവാട (താഴെ വരെ നീളമുള്ളത്)
        saree_dark = tuple(max(0, c - 35) for c in dress_col)
        draw.polygon([
            (cx - 38 * scale, cy + 65 * scale),
            (cx + 38 * scale, cy + 65 * scale),
            (cx + 50 * scale, cy + 215 * scale),
            (cx - 50 * scale, cy + 215 * scale)
        ], fill=dress_col, outline=outline)
        # സാരിയുടെ കര (Golden Border)
        draw.rectangle([cx - 48 * scale, cy + 202 * scale, cx + 48 * scale, cy + 214 * scale], fill=(225, 175, 55))
        # ബ്ലൗസ്
        draw.rounded_rectangle([cx - 42 * scale, cy - 22 * scale, cx + 42 * scale, cy + 70 * scale], radius=18, fill=saree_dark, outline=outline, width=2)
        # സാരിയുടെ മുന്താണി (Diagonal Pallu)
        draw.polygon([
            (cx - 38 * scale, cy - 22 * scale),
            (cx - 12 * scale, cy - 22 * scale),
            (cx + 42 * scale, cy + 72 * scale),
            (cx + 15 * scale, cy + 72 * scale)
        ], fill=dress_col, outline=outline)
    else:
        # മുണ്ട്
        draw.rounded_rectangle([cx - 40 * scale, cy + 75 * scale, cx + 40 * scale, cy + 182 * scale], radius=10, fill=(248, 248, 245), outline=outline, width=2)
        draw.rectangle([cx - 39 * scale, cy + 166 * scale, cx + 39 * scale, cy + 173 * scale], fill=(215, 165, 55))
        # ഷർട്ട്
        draw.rounded_rectangle([cx - 45 * scale, cy - 25 * scale, cx + 45 * scale, cy + 82 * scale], radius=20, fill=dress_col, outline=outline, width=2)

    # 3. കഴുത്തും തലയും
    draw.rectangle([cx - 13 * scale, cy - 45 * scale, cx + 13 * scale, cy - 20 * scale], fill=skin_shadow)
    draw.rounded_rectangle([cx - 42 * scale, cy - 135 * scale, cx + 42 * scale, cy - 42 * scale], radius=int(35 * scale), fill=skin, outline=outline, width=2)

    # 4. മുടി & പൊട്ട്
    draw.pieslice([cx - 45 * scale, cy - 150 * scale, cx + 45 * scale, cy - 92 * scale], start=180, end=360, fill=hair_color)
    if is_female:
        # പിന്നിലെ മുടിക്കെട്ട് + നെറ്റിയിലെ ചുവന്ന പൊട്ട്
        draw.ellipse([cx - 26 * scale, cy - 160 * scale, cx + 26 * scale, cy - 128 * scale], fill=hair_color)
        draw.ellipse([cx - 4 * scale, cy - 110 * scale, cx + 4 * scale, cy - 102 * scale], fill=(205, 30, 30))

    # 5. കണ്ണുകൾ (ജനലിലേക്ക് നോക്കുമ്പോൾ കൃഷ്ണമണി വശത്തേക്ക് തിരിയും)
    eye_y = cy - 92 * scale
    look_off = 5 * scale if "look" in action else 0
    if frame_idx % 48 != 0:
        draw.ellipse([cx - 26 * scale, eye_y - 8 * scale, cx - 10 * scale, eye_y + 8 * scale], fill=(255, 255, 255), outline=outline, width=1)
        draw.ellipse([cx + 10 * scale, eye_y - 8 * scale, cx + 26 * scale, eye_y + 8 * scale], fill=(255, 255, 255), outline=outline, width=1)
        draw.ellipse([cx - 21 * scale + look_off, eye_y - 4 * scale, cx - 14 * scale + look_off, eye_y + 4 * scale], fill=(20, 20, 25))
        draw.ellipse([cx + 14 * scale + look_off, eye_y - 4 * scale, cx + 21 * scale + look_off, eye_y + 4 * scale], fill=(20, 20, 25))
    else:
        draw.line([cx - 26 * scale, eye_y, cx - 10 * scale, eye_y], fill=outline, width=3)
        draw.line([cx + 10 * scale, eye_y, cx + 26 * scale, eye_y], fill=outline, width=3)

    if role == "man":
        draw.arc([cx - 17 * scale, cy - 70 * scale, cx + 17 * scale, cy - 58 * scale], start=195, end=345, fill=hair_color, width=3)

    # 6. Smart Lip-Sync: ഡയലോഗ് സെഗ്‌മെന്റിൽ മാത്രം വായ അനങ്ങും
    mouth_y = cy - 56 * scale
    if is_speaking and (frame_idx % 4 < 2):
        draw.ellipse([cx - 10 * scale, mouth_y - 4 * scale, cx + 10 * scale, mouth_y + 8 * scale], fill=(155, 42, 42), outline=outline, width=1)
    else:
        if "happy" in action:
            draw.arc([cx - 13 * scale, mouth_y - 5 * scale, cx + 13 * scale, mouth_y + 7 * scale], start=10, end=170, fill=(120, 40, 40), width=3)
        else:
            draw.line([cx - 11 * scale, mouth_y + 2 * scale, cx + 11 * scale, mouth_y + 2 * scale], fill=(120, 40, 40), width=3)

    # 7. കൈകളും കയ്യിൽ പിടിച്ചിരിക്കുന്ന വസ്തുവും (Held Item)
    arm_col = tuple(max(0, c - 35) for c in dress_col) if is_female else dress_col
    arm_s = math.sin(frame_idx * speed) * 14 * scale if is_move else 0
    draw.line([cx - 42 * scale, cy - 10 * scale, cx - 56 * scale, cy + 52 * scale + arm_s], fill=arm_col, width=max(8, int(16 * scale)))

    if held_item != "none":
        # വലത് കൈ മുന്നിലേക്ക് മടക്കി സാധനം പിടിക്കുന്നു
        hx, hy = cx + 52 * scale, cy + 28 * scale
        draw.line([cx + 42 * scale, cy - 10 * scale, hx, hy], fill=arm_col, width=max(8, int(16 * scale)))
        draw.ellipse([hx - 8 * scale, hy - 8 * scale, hx + 8 * scale, hy + 8 * scale], fill=skin, outline=outline, width=1)
        draw_held_prop(draw, held_item, hx, hy - 6 * scale, frame_idx)
    else:
        draw.line([cx + 42 * scale, cy - 10 * scale, cx + 56 * scale, cy + 52 * scale - arm_s], fill=arm_col, width=max(8, int(16 * scale)))

# ==========================================
# 6. UI OVERLAYS & TELEGRAM SENDER
# ==========================================
def get_malayalam_font(size):
    for p in [
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansMalayalam-Bold.otf"
    ]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def draw_ui_overlays(img, text, sub_font, wm_font):
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    box_margin = 40
    box_top = 980
    box_bottom = 1185
    draw.rounded_rectangle(
        [box_margin, box_top, WIDTH - box_margin, box_bottom],
        radius=22, fill=(10, 15, 25, 225), outline=(235, 190, 75, 255), width=3
    )

    words = text.split(" ")
    lines, current_line = [], ""
    for word in words:
        test = f"{current_line} {word}".strip()
        bbox = draw.textbbox((0, 0), test, font=sub_font)
        if bbox[2] - bbox[0] <= (WIDTH - 2 * box_margin - 40):
            current_line = test
        else:
            lines.append(current_line)
            current_line = word
    if current_line:
        lines.append(current_line)

    line_h = 46
    start_y = box_top + ((box_bottom - box_top) - len(lines) * line_h) // 2
    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=sub_font)
        tx = (WIDTH - (bbox[2] - bbox[0])) // 2
        draw.text((tx, start_y + i * line_h), line, font=sub_font, fill=(255, 255, 255, 255))

    wm_text = "@കുട്ടേട്ടൻ"
    wm_bbox = draw.textbbox((0, 0), wm_text, font=wm_font)
    wm_x = (WIDTH - (wm_bbox[2] - wm_bbox[0])) // 2
    draw.text((wm_x, 1205), wm_text, font=wm_font, fill=(255, 255, 255, 120))

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

def send_telegram_preview(video_path, caption_text):
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        return
    reply_markup = json.dumps({
        "inline_keyboard": [
            [{"text": "✅ Approve & Upload to YouTube", "callback_data": "approve_yt"}],
            [{"text": "✏️ Modify / Regenerate", "callback_data": "modify_req"}]
        ]
    })
    url = "".join(["ht", "tps://", "api.telegram.org/bot", bot_token, "/sendVideo"])
    with open(video_path, "rb") as vf:
        requests.post(
            url,
            data={"chat_id": chat_id, "caption": caption_text[:1000], "reply_markup": reply_markup},
            files={"video": vf},
            timeout=120
        )

# ==========================================
# 7. MAIN PIPELINE EXECUTION
# ==========================================
async def build_video_from_story(story_text, custom_audio_path=None):
    scenes = analyze_story_deeply(story_text)
    with open(f"{WORK_DIR}/latest_plan.json", "w", encoding="utf-8") as f:
        json.dump(scenes, f, ensure_ascii=False, indent=2)

    # Fix 5: ഒരേ location_id ആണെങ്കിൽ പഴയ ബാക്ക്ഗ്രൗണ്ട് ഫംഗ്ഷൻ തന്നെ തുടർച്ചയായി ഉപയോഗിക്കും
    location_draw_cache = {}
    draw_funcs = {}
    for idx, sc in enumerate(scenes):
        loc_id = sc.get("location_id", f"loc_{idx}")
        if loc_id in location_draw_cache:
            draw_funcs[idx] = location_draw_cache[loc_id]
        else:
            try:
                code_str = generate_scene_drawing_code(sc, idx)
                local_ns = {}
                exec(code_str, {"math": math, "random": random}, local_ns)
                fn = local_ns[f"draw_custom_scene_{idx}"]
                location_draw_cache[loc_id] = fn
                draw_funcs[idx] = fn
            except Exception:
                location_draw_cache[loc_id] = None
                draw_funcs[idx] = None

    # Fix 1: ഓരോ സീനിലെയും ഡയലോഗും നറേഷനും വേർതിരിച്ച് വ്യത്യസ്ത ശബ്ദങ്ങളിൽ ജനറേറ്റ് ചെയ്യുന്നു
    scene_audio_Timeline = []
    all_norm_files = []
    seg_counter = 0

    for idx, sc in enumerate(scenes):
        speaker_name = sc.get("speaking_character")
        speaker_role = "man"
        for ch in sc.get("characters", []):
            if speaker_name and ch.get("name") == speaker_name:
                speaker_role = ch.get("role", "man").lower()

        sub_parts = split_narration_and_dialogue(sc["narration"], speaker_role)
        sub_timeline = []

        for sp in sub_parts:
            wav_p = f"{WORK_DIR}/part_{seg_counter}.wav"
            mp3_p = f"{WORK_DIR}/part_{seg_counter}.mp3"
            norm_p = f"{WORK_DIR}/norm_{seg_counter}.mp3"
            seg_counter += 1

            if generate_gemini_tts(sp["text"], wav_p, sp["voice_type"]):
                src_a = wav_p
            else:
                await generate_fallback_tts(sp["text"], mp3_p, sp["voice_type"])
                src_a = mp3_p

            subprocess.run(["ffmpeg", "-y", "-i", src_a, "-ar", "44100", "-ac", "1", "-b:a", "192k", norm_p], check=True)
            dur = get_audio_duration(norm_p)
            sub_timeline.append({"dur": dur, "is_dialogue": sp["is_dialogue"]})
            all_norm_files.append(norm_p)

        scene_audio_Timeline.append(sub_timeline)

    concat_txt = f"{WORK_DIR}/concat.txt"
    with open(concat_txt, "w") as f:
        for nf in all_norm_files:
            f.write(f"file '{os.path.abspath(nf)}'\n")

    voice_track = custom_audio_path if (custom_audio_path and os.path.exists(custom_audio_path)) else f"{WORK_DIR}/voice_track.mp3"
    if not custom_audio_path:
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", voice_track], check=True)

    # Fix 7: നേരിയ പശ്ചാത്തല സംഗീതം (Soft Ambient Bed) സൃഷ്ടിച്ച് മിക്സ് ചെയ്യുന്നു
    final_audio = f"{WORK_DIR}/final_mixed_audio.mp3"
    total_dur = get_audio_duration(voice_track) + 0.5
    subprocess.run([
        "ffmpeg", "-y", "-i", voice_track,
        "-f", "lavfi", "-i", f"sine=frequency=220:duration={total_dur}",
        "-filter_complex", "[1:a]volume=0.015[bg];[0:a][bg]amix=inputs=2:duration=first[out]",
        "-map", "[out]", "-b:a", "192k", final_audio
    ], check=True)

    sub_font = get_malayalam_font(32)
    wm_font = get_malayalam_font(24)

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-", "-i", final_audio,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast",
        "-c:a", "aac", "-b:a", "192k", "-shortest", OUTPUT_VIDEO
    ]

    process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    global_frame = 0

    for idx, sc in enumerate(scenes):
        sub_tl = scene_audio_Timeline[idx]
        total_scene_dur = sum(x["dur"] for x in sub_tl)
        total_scene_frames = max(1, int(round(total_scene_dur * FPS)))

        # ഓരോ ഫ്രെയിമിലും ഡയലോഗ് നടക്കുന്നുണ്ടോ എന്ന് കൃത്യമായി കണക്കാക്കുന്നു
        frame_dialogue_flags = []
        for item in sub_tl:
            f_count = max(1, int(round(item["dur"] * FPS)))
            frame_dialogue_flags.extend([item["is_dialogue"]] * f_count)
        while len(frame_dialogue_flags) < total_scene_frames:
            frame_dialogue_flags.append(False)

        for f_idx in range(total_scene_frames):
            img = Image.new("RGB", (WIDTH, HEIGHT), (235, 230, 220))
            draw = ImageDraw.Draw(img)

            # പശ്ചാത്തലം വരയ്ക്കുന്നു (Blank Grey ഒരിക്കലും വരില്ല)
            drawn_ok = False
            if draw_funcs[idx]:
                try:
                    draw_funcs[idx](draw, global_frame, WIDTH, HEIGHT)
                    drawn_ok = True
                except Exception:
                    drawn_ok = False
            if not drawn_ok:
                draw_rich_fallback_environment(draw, sc.get("location_id", ""), sc.get("weather", "clear"), global_frame)

            # കഥാപാത്രങ്ങൾ (ഡയലോഗ് ഉള്ള ഫ്രെയിമിൽ മാത്രം സംസാരിക്കുന്ന ആളുടെ വായ അനങ്ങും)
            speaking_name = sc.get("speaking_character")
            is_dialogue_now = frame_dialogue_flags[f_idx] if f_idx < len(frame_dialogue_flags) else False
            progress = f_idx / max(1, total_scene_frames)

            for ch in sc.get("characters", []):
                is_talking = bool(is_dialogue_now and speaking_name and ch.get("name") == speaking_name)
                draw_character_entity(draw, ch, global_frame, progress, is_talking)

            final_frame = draw_ui_overlays(img, sc["narration"], sub_font, wm_font)
            process.stdin.write(final_frame.tobytes())
            global_frame += 1

    process.stdin.close()
    process.wait()

    summary = f"🎬 പുതിയ AI ഡയറക്ടഡ് പ്രിവ്യൂ തയ്യാറായി!\n\n📝 സ്ക്രിപ്റ്റ്:\n{story_text}\n\n👉 ഇഷ്ടപ്പെട്ടെങ്കിൽ താഴെ Approve അമർത്തുക."
    send_telegram_preview(OUTPUT_VIDEO, summary)

if __name__ == "__main__":
    sample_story = (
        "വൈകുന്നേരം നാലുമണിയായപ്പോൾ അപ്പു തന്റെ മുറിയിലെ ജനലിനരികിൽ ഇരുന്ന് പുറത്തെ മരങ്ങൾ കാറ്റത്താടുന്നത് നോക്കി നിൽക്കുകയായിരുന്നു. "
        "ചുമരിലെ പഴയ ക്ലോക്കിൽ നാല് മണി അടിച്ചപ്പോൾ അടുക്കളയിൽ നിന്നും അമ്മ ചായയുമായി വന്നു. "
        "\"അപ്പൂ, മഴ വരുന്നുണ്ട്, വേഗം ഈ ചൂട് ചായ കുടിക്കൂ!\" എന്ന് അമ്മ സ്നേഹത്തോടെ പറഞ്ഞു. "
        "ചായ കുടിച്ച ശേഷം അപ്പു സന്തോഷത്തോടെ മുറ്റത്തേക്ക് ഓടി."
    )
    asyncio.run(build_video_from_story(sample_story))
