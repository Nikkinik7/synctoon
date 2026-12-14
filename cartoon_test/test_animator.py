import asyncio
import json
import math
import os
import random
import re
import subprocess
import urllib.parse
import urllib.request
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import edge_tts
from google import genai


def get_gemini_api_key():
    keys_list = os.environ.get("GEMINI_API_KEYS", "").strip()
    if keys_list:
        first_key = keys_list.split(",")[0].strip()
        if first_key:
            return first_key

    for i in range(1, 6):
        k = os.environ.get(f"GEMINI_API_KEY_{i}", "").strip()
        if k:
            return k

    return os.environ.get("GEMINI_API_KEY", "").strip()


GEMINI_API_KEY = get_gemini_api_key()
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

# പൂർണ്ണമായും പുതിയൊരു കഥയ്ക്കുള്ള ഡിഫോൾട്ട് ടോപ്പിക്
DEFAULT_TOPIC = "രാത്രിയിൽ ഇരുണ്ട കാട്ടിൽ വഴിതെറ്റിയ ഒരു സഞ്ചാരിയെ നൂറുകണക്കിന് മിന്നാമിന്നികൾ ചേർന്ന് സുരക്ഷിതമായി ഗ്രാമത്തിൽ എത്തിക്കുന്ന അത്ഭുതകഥ"
TOPIC = os.environ.get("TEST_TOPIC", "").strip() or DEFAULT_TOPIC

WORK_DIR = "cartoon_test/build"
os.makedirs(WORK_DIR, exist_ok=True)
FINAL_VIDEO = f"{WORK_DIR}/cartoon_sample.mp4"

W, H = 1080, 1920
FPS = 30


def find_malayalam_font(size=46):
    font_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansMalayalam-Bold.otf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in font_candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def generate_story_scenes(topic):
    if not GEMINI_API_KEY:
        raise RuntimeError("No Gemini API key found.")

    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
    You are a 2D animated story director. Create a completely original, engaging 4-scene short story in Malayalam based on this topic:
    "{topic}"

    Return ONLY valid JSON (no markdown fences) as a list of 4 scene objects.
    Each scene object must have:
    - "narration_ml": Engaging Malayalam voiceover sentence (12 to 18 words, natural storytelling tone, no dashes after numbers).
    - "visual_prompt": Detailed 2D storybook cartoon illustration description in English matching the exact objects, characters, and background of this scene (vertical 9:16 composition, vibrant Disney/Ghibli-inspired 2D illustration style, no text in image).
    - "camera_motion": One of ["zoom_in", "zoom_out", "pan_right", "pan_left"]
    - "overlay_effect": One of ["fireflies", "rain", "snow", "birds", "sparkles"] matching the scene mood.
    """

    models_to_try = [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "gemini-2.5-flash-lite",
        "gemini-3-flash-preview",
    ]
    last_err = None
    for model_name in models_to_try:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            if response and response.text:
                raw = response.text.strip()
                raw = re.sub(r"^```json\s*|\s*```$", "", raw, flags=re.MULTILINE).strip()
                scenes = json.loads(raw)
                if isinstance(scenes, list) and len(scenes) >= 3:
                    print(f"Story scenes generated successfully using {model_name}")
                    return scenes[:4]
        except Exception as e:
            last_err = e
            print(f"Model {model_name} failed: {e}")

    raise RuntimeError(f"Gemini scene generation failed: {last_err}")


def get_fallback_scenes():
    return [
        {
            "narration_ml": "കൂരിരുട്ടുള്ള ഒരു രാത്രിയിൽ, വിജനമായ കാടിന് നടുവിൽ ഒറ്റപ്പെട്ടുപോയ അരുൺ മുന്നോട്ട് പോകാൻ വഴിയറിയാതെ നിന്നു.",
            "visual_prompt": "2D storybook cartoon illustration of a young Indian traveler wearing a backpack holding a small torch, looking lost in a deep dark misty forest at night, tall ancient trees, moody blue moonlight, Ghibli style",
            "camera_motion": "zoom_in",
            "overlay_effect": "sparkles",
        },
        {
            "narration_ml": "പെട്ടെന്ന് മരച്ചില്ലകൾക്കിടയിൽ നിന്ന് നൂറുകണക്കിന് മിന്നാമിന്നികൾ സ്വർണ്ണവെളിച്ചം പരത്തി അവന് ചുറ്റും പറന്നുവന്നു.",
            "visual_prompt": "2D storybook cartoon illustration of hundreds of glowing golden fireflies emerging from dark forest bushes around a surprised young traveler, magical warm light illuminating the trees, vibrant 2D animation art",
            "camera_motion": "pan_right",
            "overlay_effect": "fireflies",
        },
        {
            "narration_ml": "ഒരു സ്വർണ്ണപ്പാത പോലെ മുന്നിൽ പറന്നുനീങ്ങിയ ആ മിന്നാമിന്നികൾക്ക് പിന്നാലെ അവൻ വിശ്വാസത്തോടെ നടന്നു.",
            "visual_prompt": "2D storybook cartoon illustration of a glowing trail of fireflies forming a bright path through a dark forest, a young man walking behind them with hope, cinematic 2D cartoon background",
            "camera_motion": "zoom_out",
            "overlay_effect": "fireflies",
        },
        {
            "narration_ml": "ഒടുവിൽ കാടിന്റെ അതിര് കടന്ന് അവൻ തന്റെ ഗ്രാമത്തിലെ വെളിച്ചം കണ്ടു; ഇരുട്ടിലും പ്രതീക്ഷയുടെ വെളിച്ചം എപ്പോഴുമുണ്ടാകും.",
            "visual_prompt": "2D storybook cartoon illustration of a traveler reaching the edge of a forest looking down at a warm glowing Kerala village with tiled roofs under a starry night sky, peaceful 2D animation style",
            "camera_motion": "pan_left",
            "overlay_effect": "birds",
        },
    ]


print("1. Generating new story & dynamic scenes...")
try:
    scenes = generate_story_scenes(TOPIC)
except Exception as e:
    print("Using rich fallback story:", e)
    scenes = get_fallback_scenes()


def download_scene_image(prompt, index):
    out_path = f"{WORK_DIR}/scene_{index}.jpg"
    full_prompt = f"{prompt}, 2D cartoon illustration, expressive characters, rich detailed background, vertical 9:16, no text, no watermark"
    encoded = urllib.parse.quote(full_prompt)
    seed = random.randint(1000, 99999)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=1080&height=1920&seed={seed}&nologo=true&model=flux"

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
            if len(data) > 5000:
                with open(out_path, "wb") as f:
                    f.write(data)
                img = Image.open(out_path).convert("RGB")
                # Zoom margin-നു വേണ്ടി അല്പം വലുതാക്കി സൂക്ഷിക്കുന്നു
                return img.resize((1240, 2200), Image.Resampling.LANCZOS)
    except Exception as e:
        print(f"Image fetch failed for scene {index}: {e}")

    # Fallback gradient art if network times out
    fallback = Image.new("RGB", (1240, 2200), (25, 35, 65))
    draw = ImageDraw.Draw(fallback)
    for y in range(2200):
        c = int(25 + (y / 2200) * 60)
        draw.line([(0, y), (1240, y)], fill=(c, c + 15, c + 45))
    return fallback


async def generate_scene_audio(text, index):
    out_audio = f"{WORK_DIR}/voice_{index}.mp3"
    communicate = edge_tts.Communicate(text, "ml-IN-MidhunNeural", rate="+4%")
    await communicate.save(out_audio)
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        out_audio,
    ]
    dur = float(subprocess.check_output(cmd).decode().strip())
    return out_audio, dur


print("2. Generating scene visuals & Malayalam voiceovers...")
scene_assets = []
for idx, sc in enumerate(scenes):
    print(f"   Preparing Scene {idx + 1}/{len(scenes)}...")
    img = download_scene_image(sc["visual_prompt"], idx)
    audio_path, dur = asyncio.run(generate_scene_audio(sc["narration_ml"], idx))
    scene_assets.append(
        {
            "image": img,
            "audio": audio_path,
            "duration": dur + 0.35,
            "narration": sc["narration_ml"],
            "camera": sc.get("camera_motion", "zoom_in"),
            "effect": sc.get("overlay_effect", "fireflies"),
        }
    )

# എല്ലാ സീനുകളുടെയും ഓഡിയോ ഒന്നിച്ച് ചേർക്കുന്നു
concat_list = f"{WORK_DIR}/audio_list.txt"
with open(concat_list, "w") as f:
    for item in scene_assets:
        f.write(f"file '{os.path.abspath(item['audio'])}'\n")

FULL_VOICE = f"{WORK_DIR}/full_voice.mp3"
subprocess.run(
    ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list, "-c", "copy", FULL_VOICE],
    check=True,
)

# ഒറിജിനാലിറ്റിക്ക് വേണ്ടി സോഫ്റ്റ് ആംബിയന്റ് ബാക്ക്ഗ്രൗണ്ട് മ്യൂസിക് ഉണ്ടാക്കി വോയിസുമായി മിക്സ് ചെയ്യുന്നു
FINAL_AUDIO = f"{WORK_DIR}/final_mix.m4a"
total_duration = sum(item["duration"] for item in scene_assets)

bgm_cmd = [
    "ffmpeg",
    "-y",
    "-i",
    FULL_VOICE,
    "-f",
    "lavfi",
    "-i",
    f"sine=frequency=174:duration={total_duration + 1}",
    "-f",
    "lavfi",
    "-i",
    f"sine=frequency=261.6:duration={total_duration + 1}",
    "-filter_complex",
    "[1:a][2:a]amix=inputs=2,volume=0.04,afade=t=in:st=0:d=1.5[bgm];[0:a][bgm]amix=inputs=2:duration=first[out]",
    "-map",
    "[out]",
    "-c:a",
    "aac",
    "-b:a",
    "160k",
    FINAL_AUDIO,
]
subprocess.run(bgm_cmd, check=True)

# Particle / Moving Object generator (Fireflies, Rain, Snow, Birds)
rng = np.random.default_rng(42)
PARTICLES = [
    {
        "x": float(rng.uniform(0, W)),
        "y": float(rng.uniform(0, H)),
        "vx": float(rng.uniform(-40, 40)),
        "vy": float(rng.uniform(-60, 60)),
        "size": int(rng.integers(5, 14)),
        "phase": float(rng.uniform(0, 6.28)),
    }
    for _ in range(45)
]

FONT_SUB = find_malayalam_font(42)
FONT_TAG = find_malayalam_font(28)


def wrap_text(draw, text, font, max_width):
    words = text.split()
    lines = []
    current = ""
    for w in words:
        test = f"{current} {w}".strip()
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = w
    if current:
        lines.append(current)
    return lines


def render_scene_frame(asset, local_t, global_t):
    dur = asset["duration"]
    progress = min(max(local_t / dur, 0.0), 1.0)
    base_img = asset["image"]  # 1240 x 2200
    bw, bh = base_img.size

    # 1. Dynamic Camera Motion (Ken Burns Zoom & Pan)
    cam = asset["camera"]
    if cam == "zoom_in":
        scale = 1.0 + 0.12 * progress
        crop_w, crop_h = int(W / scale * 1.14), int(H / scale * 1.14)
        left = (bw - crop_w) // 2
        top = (bh - crop_h) // 2
    elif cam == "zoom_out":
        scale = 1.12 - 0.12 * progress
        crop_w, crop_h = int(W / scale * 1.14), int(H / scale * 1.14)
        left = (bw - crop_w) // 2
        top = (bh - crop_h) // 2
    elif cam == "pan_right":
        crop_w, crop_h = 1100, 1955
        left = int((bw - crop_w) * progress)
        top = (bh - crop_h) // 2
    else:  # pan_left
        crop_w, crop_h = 1100, 1955
        left = int((bw - crop_w) * (1.0 - progress))
        top = (bh - crop_h) // 2

    frame = base_img.crop((left, top, left + crop_w, top + crop_h)).resize(
        (W, H), Image.Resampling.BILINEAR
    )
    draw = ImageDraw.Draw(frame, "RGBA")

    # 2. Story-Matched Moving Objects / Overlay Effects
    effect = asset["effect"]
    for p in PARTICLES:
        if effect == "fireflies" or effect == "sparkles":
            px = (p["x"] + math.sin(global_t * 1.5 + p["phase"]) * 65 + global_t * 25) % W
            py = (p["y"] + math.cos(global_t * 1.2 + p["phase"]) * 50 - global_t * 30) % H
            glow = int(140 + 115 * math.sin(global_t * 5 + p["phase"]))
            r = p["size"]
            draw.ellipse([px - r * 2, py - r * 2, px + r * 2, py + r * 2], fill=(255, 220, 80, glow // 3))
            draw.ellipse([px - r, py - r, px + r, py + r], fill=(255, 250, 160, glow))

        elif effect == "rain":
            rx = (p["x"] - global_t * 180) % W
            ry = (p["y"] + global_t * 950) % H
            draw.line([(rx, ry), (rx - 12, ry + 45)], fill=(200, 225, 255, 165), width=3)

        elif effect == "snow":
            sx = (p["x"] + math.sin(global_t * 2 + p["phase"]) * 40) % W
            sy = (p["y"] + global_t * 180) % H
            r = p["size"]
            draw.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(255, 255, 255, 200))

        elif effect == "birds":
            bx = (p["x"] + global_t * 140) % (W + 200) - 100
            by = (p["y"] * 0.45) + math.sin(global_t * 4 + p["phase"]) * 18
            wing = math.sin(global_t * 12 + p["phase"]) * 12
            draw.line([(bx - 16, by - wing), (bx, by), (bx + 16, by - wing)], fill=(30, 30, 40, 210), width=4)

    # 3. Top Story Progress Bar & Subtle Watermark
    overall_prog = min(global_t / total_duration, 1.0)
    draw.rectangle([0, 0, W, 12], fill=(0, 0, 0, 120))
    draw.rectangle([0, 0, int(W * overall_prog), 12], fill=(255, 200, 50, 240))
    draw.text((W - 230, 35), "Kuttettan Stories", font=FONT_TAG, fill=(255, 255, 255, 170))

    # 4. Malayalam Dynamic Subtitles Box
    lines = wrap_text(draw, asset["narration"], FONT_SUB, W - 140)
    line_height = 58
    box_h = len(lines) * line_height + 44
    box_y = H - box_h - 150

    draw.rounded_rectangle(
        [50, box_y, W - 50, box_y + box_h],
        radius=28,
        fill=(10, 15, 25, 185),
        outline=(255, 215, 90, 160),
        width=3,
    )

    for idx_l, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=FONT_SUB)
        lw = bbox[2] - bbox[0]
        tx = (W - lw) // 2
        ty = box_y + 20 + idx_l * line_height
        draw.text((tx + 2, ty + 2), line, font=FONT_SUB, fill=(0, 0, 0, 230))
        draw.text((tx, ty), line, font=FONT_SUB, fill=(255, 255, 255, 255))

    return np.array(frame)


print(f"3. Rendering full HD animated story ({total_duration:.1f}s)...")
ffmpeg_cmd = [
    "ffmpeg",
    "-y",
    "-f",
    "rawvideo",
    "-vcodec",
    "rawvideo",
    "-s",
    f"{W}x{H}",
    "-pix_fmt",
    "rgb24",
    "-r",
    str(FPS),
    "-i",
    "-",
    "-i",
    FINAL_AUDIO,
    "-c:v",
    "libx264",
    "-pix_fmt",
    "yuv420p",
    "-preset",
    "fast",
    "-crf",
    "21",
    "-c:a",
    "aac",
    "-b:a",
    "160k",
    "-shortest",
    FINAL_VIDEO,
]

process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
global_frame = 0
try:
    for asset in scene_assets:
        scene_frames = int(asset["duration"] * FPS)
        for f_idx in range(scene_frames):
            local_t = f_idx / FPS
            global_t = global_frame / FPS
            arr = render_scene_frame(asset, local_t, global_t)
            process.stdin.write(arr.tobytes())
            global_frame += 1
except BrokenPipeError:
    print("FFmpeg finished encoding stream.")
finally:
    if process.stdin:
        try:
            process.stdin.close()
        except Exception:
            pass
    process.wait()

print("4. Rendered successfully:", FINAL_VIDEO)

full_caption_story = "\n".join([f"• {s['narration']}" for s in scene_assets])


def send_telegram_video(video_path, caption):
    if not TELEGRAM_TOKEN or not CHAT_ID:
        print("Telegram credentials missing.")
        return

    print("5. Sending new animated story to Telegram...")
    curl_cmd = [
        "curl",
        "-s",
        "-X",
        "POST",
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendVideo",
        "-F",
        f"chat_id={CHAT_ID}",
        "-F",
        f"video=@{video_path}",
        "-F",
        f"caption={caption[:1000]}",
    ]
    res = subprocess.run(curl_cmd, capture_output=True, text=True)
    print("Telegram response:", res.stdout)


send_telegram_video(FINAL_VIDEO, f"✨ New Dynamic Cartoon Story\n\n{full_caption_story}")
