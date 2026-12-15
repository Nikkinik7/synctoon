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
# 1. SYNCTOON REPO SECRETS & AUTO MODEL DISCOVERY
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

def discover_available_models(api_key):
    url = "https://generativelanguage.googleapis.com/v1beta/models?key=" + api_key
    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            text_models = []
            tts_models = []
            for m in data.get("models", []):
                name = m.get("name", "").replace("models/", "")
                methods = m.get("supportedGenerationMethods", [])
                if "generateContent" in methods:
                    if "tts" in name.lower():
                        tts_models.append(name)
                    elif "flash" in name.lower() and "image" not in name.lower() and "audio" not in name.lower():
                        text_models.append(name)
            return text_models, tts_models
    except Exception as e:
        print(f"Model discovery warning: {e}")
        return [], []

_discovered_text, _discovered_tts = discover_available_models(API_KEYS[0]) if API_KEYS else ([], [])
TEXT_MODELS = list(dict.fromkeys(_discovered_text + [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-2.0-flash"
]))
TTS_MODELS = list(dict.fromkeys(_discovered_tts + [
    "gemini-2.5-flash-preview-tts"
]))
TTS_VOICE = "Puck"

WIDTH, HEIGHT = 720, 1280
FPS = 24
WORK_DIR = "cartoon_test/work"
OUTPUT_VIDEO = "cartoon_test/preview_output.mp4"

os.makedirs(WORK_DIR, exist_ok=True)

def call_gemini_text(prompt, expect_json=False):
    if not API_KEYS:
        raise RuntimeError("No Gemini API keys found in GEMINI_API_KEY_1..5 or GEMINI_API_KEYS!")

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4}
    }
    if expect_json:
        payload["generationConfig"]["responseMimeType"] = "application/json"

    data = json.dumps(payload).encode("utf-8")
    last_err = None

    for model_name in TEXT_MODELS:
        for idx, key in enumerate(API_KEYS, 1):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
            req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    print(f"[OK] Model: {model_name} | Key {idx}")
                    return res["candidates"][0]["content"]["parts"][0]["text"]
            except Exception as e:
                last_err = e
                err_str = str(e)
                print(f"[Retry] Model: {model_name} | Key {idx} -> {err_str}")
                if "404" in err_str:
                    break
                time.sleep(1)

    raise RuntimeError(f"All models {TEXT_MODELS} and {len(API_KEYS)} API keys failed: {last_err}")

# ==========================================
# 2. GEMINI TTS + FALLBACK AUDIO (EXACT TIME SYNC)
# ==========================================
def generate_gemini_tts(text, out_wav):
    clean_text = text.replace('"', '').strip()
    payload = {
        "contents": [{"parts": [{"text": f"Read this Malayalam story segment naturally with clear emotion and pacing: {clean_text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": TTS_VOICE}
                }
            }
        }
    }
    data = json.dumps(payload).encode("utf-8")

    for tts_model in TTS_MODELS:
        for idx, key in enumerate(API_KEYS, 1):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{tts_model}:generateContent?key={key}"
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
                err_str = str(e)
                print(f"[TTS Retry] {tts_model} | Key {idx} -> {err_str}")
                if "404" in err_str:
                    break
    return False

async def generate_fallback_tts(text, out_mp3):
    import edge_tts
    clean_text = text.replace('"', '').strip()
    communicate = edge_tts.Communicate(clean_text, "ml-IN-MidhunNeural", rate="-5%")
    await communicate.save(out_mp3)

def get_audio_duration(file_path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", file_path
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return float(res.stdout.strip())

# ==========================================
# 3. STAGE 1: DEEP SCENE & LOCATION REASONING
# ==========================================
def analyze_story_deeply(story_text):
    prompt = f"""
You are a master 2D Animation Director. Analyze this Malayalam story and break it into 4 to 6 sequential scenes.
For EACH scene, think deeply about:
1. "narration": Exact Malayalam sentence(s) for this scene. Keep quotes "..." ONLY when a character actually speaks dialogue.
2. "location_type": e.g., "living_room", "kitchen", "village_road", "city_street", "forest", "courtyard", etc.
3. "background_details": Detailed description of the environment (e.g., if indoors: wall color, wooden window showing swaying coconut trees and sky outside; if city: tall buildings, streetlights, road; if forest: hills, dense trees).
4. "props_list": List 8 to 10 specific objects that belong in this location (e.g., wall clock with moving hands, framed family photo, wooden table, tea cup, calendar, ceiling fan, potted plant, birds outside window, etc.).
5. "characters": List of characters present (each with "name", "role": "man/woman/grandmother/boy/girl", "shirt_color", "action": "standing/walking/sitting/shocked/happy", "x_pos": integer between 160 and 560).
6. "speaking_character": Name of the character speaking ONLY if "narration" contains quoted dialogue "...". If it is pure narration, set this to null.

Story:
{story_text}

Return ONLY valid JSON with a root key "scenes" containing the list of scene objects.
"""
    raw = call_gemini_text(prompt, expect_json=True)
    return json.loads(raw)["scenes"]

# ==========================================
# 4. STAGE 2: DYNAMIC PYTHON DRAWING CODE GENERATOR
# ==========================================
def generate_scene_drawing_code(scene, scene_idx):
    prompt = f"""
Write a standalone Python function named `draw_custom_scene_{scene_idx}(draw, frame_idx, width, height)` using PIL.ImageDraw (`draw`).
Canvas size: width={WIDTH}, height={HEIGHT}. Ground/floor level is around y=780 to y=960. Bottom y=970 to 1280 is reserved for subtitles, so keep main scenery between y=0 and y=960.

Scene Details to draw with rich 2D flat-vector shapes (polygons, rounded_rectangles, ellipses, lines, arcs):
- Location: {scene['location_type']}
- Background: {scene['background_details']}
- Required Objects/Props (MUST draw all of these clearly with realistic proportions & colors): {json.dumps(scene['props_list'], ensure_ascii=False)}

Animation rules:
- Use `frame_idx` for subtle life/motion (e.g., clock hands rotating, trees/curtains swaying slightly with `math.sin(frame_idx * 0.1)`, ceiling fan blades spinning, clouds drifting, or steam rising from tea).
- Do NOT draw human characters (characters are drawn separately on top).
- Do NOT import anything inside the function (`math` and `random` are already available globally).
- Return ONLY pure Python code for the function, no markdown fences, no explanations.
"""
    code = call_gemini_text(prompt, expect_json=False)
    code = re.sub(r"^```python\s*", "", code.strip())
    code = re.sub(r"^```\s*", "", code)
    code = re.sub(r"```$", "", code).strip()
    return code

def draw_fallback_environment(draw, location_type, frame_idx):
    if "room" in location_type or "kitchen" in location_type or "house" in location_type:
        draw.rectangle([0, 0, WIDTH, 780], fill=(235, 224, 200))
        draw.rectangle([0, 780, WIDTH, HEIGHT], fill=(135, 95, 65))
        draw.rectangle([420, 180, 620, 400], fill=(135, 206, 235), outline=(95, 55, 30), width=10)
        sway = math.sin(frame_idx * 0.08) * 6
        draw.ellipse([460 + sway, 260, 580 + sway, 390], fill=(45, 130, 55))
        draw.ellipse([140, 170, 230, 260], fill=(255, 255, 255), outline=(50, 35, 25), width=6)
        angle = frame_idx * 0.05
        draw.line([185, 215, 185 + math.cos(angle) * 28, 215 + math.sin(angle) * 28], fill=(20, 20, 20), width=3)
        draw.rectangle([265, 180, 365, 270], fill=(210, 180, 140), outline=(85, 50, 25), width=6)
    else:
        draw.rectangle([0, 0, WIDTH, 780], fill=(115, 185, 235))
        draw.ellipse([520, 100, 620, 200], fill=(255, 225, 95))
        draw.rectangle([0, 780, WIDTH, HEIGHT], fill=(75, 80, 85))
        draw.rectangle([0, 760, WIDTH, 790], fill=(55, 135, 55))

# ==========================================
# 5. CHARACTER RENDERER WITH SMART LIP-SYNC
# ==========================================
COLOR_MAP = {
    "red": (205, 60, 50), "blue": (45, 110, 175), "green": (45, 135, 75),
    "yellow": (225, 185, 45), "white": (245, 245, 245), "orange": (225, 115, 40),
    "purple": (130, 65, 165), "brown": (125, 75, 45), "black": (40, 40, 45)
}

def parse_color(c_name):
    if not c_name:
        return (45, 110, 175)
    for k, v in COLOR_MAP.items():
        if k in c_name.lower():
            return v
    return (45, 110, 175)

def draw_character_entity(draw, char_info, frame_idx, is_speaking):
    cx = int(char_info.get("x_pos", 360))
    cy = 665
    action = char_info.get("action", "standing").lower()
    role = char_info.get("role", "man").lower()
    shirt = parse_color(char_info.get("shirt_color", "blue"))

    scale = 0.78 if role in ["boy", "girl"] else 1.0
    if role in ["boy", "girl"]:
        cy += 55

    is_walk = "walk" in action or "run" in action
    speed = 0.6 if "run" in action else 0.3
    bob = abs(math.sin(frame_idx * speed)) * 8 * scale if is_walk else 0
    cy -= bob

    skin = (232, 182, 142)
    skin_shadow = (210, 158, 118)
    hair_color = (220, 220, 225) if "grand" in role else (25, 25, 30)

    swing = math.sin(frame_idx * speed) * 15 * scale if is_walk else 0
    draw.rounded_rectangle([cx - 24 * scale + swing, cy + 150 * scale, cx - 8 * scale + swing, cy + 230 * scale], radius=7, fill=skin_shadow)
    draw.rounded_rectangle([cx + 8 * scale - swing, cy + 150 * scale, cx + 24 * scale - swing, cy + 230 * scale], radius=7, fill=skin)

    bottom_color = (248, 248, 245) if role in ["man", "grandmother"] else (45, 55, 75)
    draw.rounded_rectangle([cx - 40 * scale, cy + 75 * scale, cx + 40 * scale, cy + 180 * scale], radius=10, fill=bottom_color, outline=(200, 200, 195), width=2)
    if role in ["man", "grandmother"]:
        draw.rectangle([cx - 39 * scale, cy + 165 * scale, cx + 39 * scale, cy + 172 * scale], fill=(215, 165, 55))

    draw.rounded_rectangle([cx - 45 * scale, cy - 25 * scale, cx + 45 * scale, cy + 82 * scale], radius=20, fill=shirt)

    draw.rectangle([cx - 13 * scale, cy - 45 * scale, cx + 13 * scale, cy - 20 * scale], fill=skin_shadow)
    draw.rounded_rectangle([cx - 42 * scale, cy - 135 * scale, cx + 42 * scale, cy - 42 * scale], radius=int(35 * scale), fill=skin)

    draw.pieslice([cx - 45 * scale, cy - 150 * scale, cx + 45 * scale, cy - 92 * scale], start=180, end=360, fill=hair_color)
    if role in ["woman", "girl", "grandmother"]:
        draw.ellipse([cx - 24 * scale, cy - 158 * scale, cx + 24 * scale, cy - 128 * scale], fill=hair_color)

    eye_y = cy - 92 * scale
    if frame_idx % 48 != 0:
        draw.ellipse([cx - 26 * scale, eye_y - 8 * scale, cx - 10 * scale, eye_y + 8 * scale], fill=(255, 255, 255))
        draw.ellipse([cx + 10 * scale, eye_y - 8 * scale, cx + 26 * scale, eye_y + 8 * scale], fill=(255, 255, 255))
        draw.ellipse([cx - 21 * scale, eye_y - 4 * scale, cx - 14 * scale, eye_y + 4 * scale], fill=(20, 20, 25))
        draw.ellipse([cx + 14 * scale, eye_y - 4 * scale, cx + 21 * scale, eye_y + 4 * scale], fill=(20, 20, 25))
    else:
        draw.line([cx - 26 * scale, eye_y, cx - 10 * scale, eye_y], fill=(40, 30, 25), width=3)
        draw.line([cx + 10 * scale, eye_y, cx + 26 * scale, eye_y], fill=(40, 30, 25), width=3)

    if role == "man":
        draw.arc([cx - 17 * scale, cy - 70 * scale, cx + 17 * scale, cy - 58 * scale], start=195, end=345, fill=hair_color, width=3)

    mouth_y = cy - 56 * scale
    if is_speaking and (frame_idx % 4 < 2):
        draw.ellipse([cx - 10 * scale, mouth_y - 4 * scale, cx + 10 * scale, mouth_y + 8 * scale], fill=(145, 40, 40))
    else:
        if "happy" in action:
            draw.arc([cx - 13 * scale, mouth_y - 5 * scale, cx + 13 * scale, mouth_y + 7 * scale], start=10, end=170, fill=(110, 40, 40), width=3)
        else:
            draw.line([cx - 11 * scale, mouth_y + 2 * scale, cx + 11 * scale, mouth_y + 2 * scale], fill=(110, 40, 40), width=3)

    arm_s = math.sin(frame_idx * speed) * 12 * scale if is_walk else 0
    draw.line([cx - 42 * scale, cy - 10 * scale, cx - 56 * scale, cy + 52 * scale + arm_s], fill=shirt, width=max(8, int(16 * scale)))
    draw.line([cx + 42 * scale, cy - 10 * scale, cx + 56 * scale, cy + 52 * scale - arm_s], fill=shirt, width=max(8, int(16 * scale)))

# ==========================================
# 6. UI OVERLAYS (SUBTITLE + BOTTOM WATERMARK)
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
        radius=22, fill=(10, 15, 25, 220), outline=(235, 190, 75, 255), width=3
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
    draw.text((wm_x, 1205), wm_text, font=wm_font, fill=(255, 255, 255, 115))

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

# ==========================================
# 7. TELEGRAM PREVIEW SENDER (USING REQUESTS)
# ==========================================
def send_telegram_preview(video_path, caption_text):
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        print("TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not found!")
        return

    reply_markup = json.dumps({
        "inline_keyboard": [
            [{"text": "✅ Approve & Upload to YouTube", "callback_data": "approve_yt"}],
            [{"text": "✏️ Modify / Regenerate", "callback_data": "modify_req"}]
        ]
    })

    url = "[https://api.telegram.org/bot](https://api.telegram.org/bot)" + bot_token + "/sendVideo"
    with open(video_path, "rb") as vf:
        resp = requests.post(
            url,
            data={
                "chat_id": chat_id,
                "caption": caption_text[:1000],
                "reply_markup": reply_markup
            },
            files={"video": vf},
            timeout=120
        )
    print("Telegram API Status:", resp.status_code, resp.text)

# ==========================================
# 8. MAIN PIPELINE EXECUTION
# ==========================================
async def build_video_from_story(story_text, custom_audio_path=None):
    print(f"Loaded {len(API_KEYS)} Gemini API keys. Available models: {TEXT_MODELS}")
    print("Stage 1: Deep Scene & Location Analysis via Gemini...")
    scenes = analyze_story_deeply(story_text)
    with open(f"{WORK_DIR}/latest_plan.json", "w", encoding="utf-8") as f:
        json.dump(scenes, f, ensure_ascii=False, indent=2)

    print("Stage 2: Generating Dynamic Python Drawing Functions for each scene...")
    draw_funcs = {}
    for idx, sc in enumerate(scenes):
        try:
            code_str = generate_scene_drawing_code(sc, idx)
            local_ns = {}
            exec(code_str, {"math": math, "random": random}, local_ns)
            draw_funcs[idx] = local_ns[f"draw_custom_scene_{idx}"]
            print(f"  -> Scene {idx+1} ({sc['location_type']}) custom vector code compiled!")
        except Exception as e:
            print(f"  -> Scene {idx+1} custom code failed ({e}), using safe fallback.")
            draw_funcs[idx] = None

    print("Stage 3: Audio Generation & Exact Time-Sync...")
    audio_segments = []
    for idx, sc in enumerate(scenes):
        wav_path = f"{WORK_DIR}/seg_{idx}.wav"
        mp3_path = f"{WORK_DIR}/seg_{idx}.mp3"
        if generate_gemini_tts(sc["narration"], wav_path):
            audio_segments.append(wav_path)
            print(f"  -> Scene {idx+1}: Gemini TTS generated.")
        else:
            await generate_fallback_tts(sc["narration"], mp3_path)
            audio_segments.append(mp3_path)
            print(f"  -> Scene {idx+1}: Fallback TTS generated.")

    norm_files = []
    for idx, af in enumerate(audio_segments):
        norm_out = f"{WORK_DIR}/norm_{idx}.mp3"
        subprocess.run(["ffmpeg", "-y", "-i", af, "-ar", "44100", "-ac", "1", "-b:a", "192k", norm_out], check=True)
        norm_files.append(norm_out)

    concat_txt = f"{WORK_DIR}/concat.txt"
    with open(concat_txt, "w") as f:
        for nf in norm_files:
            f.write(f"file '{os.path.abspath(nf)}'\n")

    final_audio = custom_audio_path if (custom_audio_path and os.path.exists(custom_audio_path)) else f"{WORK_DIR}/final_audio.mp3"
    if not custom_audio_path:
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", final_audio], check=True)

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
        dur = get_audio_duration(norm_files[idx])
        num_frames = max(1, int(round(dur * FPS)))
        print(f"Rendering Scene {idx+1}/{len(scenes)} | Duration: {dur:.2f}s ({num_frames} frames)...")

        for f_idx in range(num_frames):
            img = Image.new("RGB", (WIDTH, HEIGHT), (220, 220, 220))
            draw = ImageDraw.Draw(img)

            if draw_funcs[idx]:
                try:
                    draw_funcs[idx](draw, global_frame, WIDTH, HEIGHT)
                except Exception:
                    draw_fallback_environment(draw, sc["location_type"], global_frame)
            else:
                draw_fallback_environment(draw, sc["location_type"], global_frame)

            speaking_name = sc.get("speaking_character")
            for ch in sc.get("characters", []):
                is_talking = bool(speaking_name and ch.get("name") == speaking_name and (f_idx < num_frames - 6))
                draw_character_entity(draw, ch, global_frame, is_talking)

            final_frame = draw_ui_overlays(img, sc["narration"], sub_font, wm_font)
            process.stdin.write(final_frame.tobytes())
            global_frame += 1

    process.stdin.close()
    process.wait()

    summary = f"🎬 പുതിയ AI ഡയറക്ടഡ് പ്രിവ്യൂ തയ്യാറായി!\n\n📝 സ്ക്രിപ്റ്റ്:\n{story_text}\n\n👉 ഇഷ്ടപ്പെട്ടെങ്കിൽ താഴെ Approve അമർത്തുക. ഓഡിയോ മാറ്റണമെങ്കിൽ പുതിയ MP3/Voice അയക്കുക."
    send_telegram_preview(OUTPUT_VIDEO, summary)
    print("Preview sent to Telegram successfully!")

if __name__ == "__main__":
    sample_story = (
        "വൈകുന്നേരം നാലുമണിയായപ്പോൾ അപ്പു തന്റെ മുറിയിലെ ജനലിനരികിൽ ഇരുന്ന് പുറത്തെ മരങ്ങൾ കാറ്റത്താടുന്നത് നോക്കി നിൽക്കുകയായിരുന്നു. "
        "ചുമരിലെ പഴയ ക്ലോക്കിൽ നാല് മണി അടിച്ചപ്പോൾ അടുക്കളയിൽ നിന്നും അമ്മ ചായയുമായി വന്നു. "
        "\"അപ്പൂ, മഴ വരുന്നുണ്ട്, വേഗം ഈ ചൂട് ചായ കുടിക്കൂ!\" എന്ന് അമ്മ സ്നേഹത്തോടെ പറഞ്ഞു. "
        "ചായ കുടിച്ച ശേഷം അപ്പു സന്തോഷത്തോടെ മുറ്റത്തേക്ക് ഓടി."
    )
    asyncio.run(build_video_from_story(sample_story))
