import asyncio
import math
import os
import subprocess
import numpy as np
from PIL import Image, ImageDraw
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
TOPIC = os.environ.get("TEST_TOPIC", "Mazhayathu muthasshi paranja pazhayoru katha").strip()

WORK_DIR = "cartoon_test/build"
os.makedirs(WORK_DIR, exist_ok=True)

AUDIO_FILE = f"{WORK_DIR}/voice.mp3"
FINAL_VIDEO = f"{WORK_DIR}/cartoon_sample.mp4"


def generate_script(topic):
    if not GEMINI_API_KEY:
        raise RuntimeError("No Gemini API key found in environment variables.")

    client = genai.Client(api_key=GEMINI_API_KEY)
    prompt = f"""
    Create a very short 3-sentence engaging Malayalam story or fun fact about: "{topic}".
    Keep it under 35 words total so the audio is around 12-15 seconds.
    Avoid dashes after numbers so TTS reads naturally.
    Return ONLY the Malayalam text, nothing else.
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
                print(f"Script generated using {model_name}")
                return response.text.strip()
        except Exception as e:
            last_err = e
            print(f"Model {model_name} failed: {e}")

    raise RuntimeError(f"All Gemini models failed: {last_err}")


print("1. Generating Malayalam script via Gemini...")
try:
    script_text = generate_script(TOPIC)
except Exception as e:
    print("Gemini fallback triggered:", e)
    script_text = (
        "നമസ്കാരം കൂട്ടുകാരെ! പഴയകാലത്തെ ആ മഴയുള്ള വൈകുന്നേരങ്ങളും "
        "മുത്തശ്ശിക്കഥകളും ഇന്നും നമ്മുടെ മനസ്സിൽ മായാതെ നിൽക്കുന്നു."
    )

print("Script:", script_text)


async def make_voice(text):
    communicate = edge_tts.Communicate(text, "ml-IN-MidhunNeural")
    await communicate.save(AUDIO_FILE)


print("2. Generating Malayalam Voiceover via Edge-TTS...")
asyncio.run(make_voice(script_text))

cmd_dur = [
    "ffprobe",
    "-v",
    "error",
    "-show_entries",
    "format=duration",
    "-of",
    "default=noprint_wrappers=1:nokey=1",
    AUDIO_FILE,
]
audio_dur = float(subprocess.check_output(cmd_dur).decode().strip())
DURATION = audio_dur + 0.5
FPS = 30
W, H = 1080, 1920
TOTAL_FRAMES = int(DURATION * FPS)


def make_frame(t):
    # Sky background
    img = Image.new("RGB", (W, H), (110, 190, 240))
    draw = ImageDraw.Draw(img)

    # Moving Clouds (Parallax)
    c1_x = int((t * 60) % (W + 400)) - 200
    draw.ellipse([c1_x, 220, c1_x + 320, 340], fill=(255, 255, 255))
    draw.ellipse([c1_x + 90, 170, c1_x + 380, 320], fill=(255, 255, 255))

    c2_x = int(((t * 35) + 500) % (W + 400)) - 200
    draw.ellipse([c2_x, 380, c2_x + 260, 470], fill=(245, 250, 255))

    # Hills & Greenery
    draw.ellipse([-300, 1200, 900, 1700], fill=(76, 175, 80))
    draw.ellipse([300, 1180, 1500, 1700], fill=(67, 160, 71))
    draw.rectangle([0, 1400, W, H], fill=(46, 125, 50))

    # Background Kerala House
    draw.rectangle([120, 1150, 360, 1320], fill=(245, 235, 210), outline=(80, 60, 40), width=4)
    draw.polygon([(90, 1150), (240, 1040), (390, 1150)], fill=(165, 65, 45), outline=(80, 40, 30))
    draw.rectangle([215, 1220, 265, 1320], fill=(110, 70, 40))

    # Character Position & Subtle Breathing/Talking Motion
    cx, cy = W // 2 + 40, 1080
    bob = int(math.sin(t * 6) * 8)

    # Shirt & Kasavu Mundu
    draw.rounded_rectangle(
        [cx - 135, cy + bob, cx + 135, cy + 310 + bob],
        radius=45,
        fill=(255, 248, 225),
        outline=(40, 40, 40),
        width=6,
    )
    draw.rectangle(
        [cx - 125, cy + 300 + bob, cx + 125, cy + 540 + bob],
        fill=(255, 255, 255),
        outline=(40, 40, 40),
        width=6,
    )
    draw.line(
        [cx - 125, cy + 500 + bob, cx + 125, cy + 500 + bob],
        fill=(218, 165, 32),
        width=12,
    )

    # Animated Left Hand (Gesture)
    hx = cx - 210 + int(math.sin(t * 7) * 35)
    hy = cy + 60 + int(math.cos(t * 7) * 40) + bob
    draw.line([cx - 125, cy + 60 + bob, hx, hy], fill=(255, 248, 225), width=42)
    draw.ellipse([hx - 26, hy - 26, hx + 26, hy + 26], fill=(224, 172, 130), outline=(40, 40, 40), width=5)

    # Right Hand
    draw.line([cx + 125, cy + 60 + bob, cx + 175, cy + 240 + bob], fill=(255, 248, 225), width=42)
    draw.ellipse([cx + 150, cy + 225 + bob, cx + 200, cy + 275 + bob], fill=(224, 172, 130), outline=(40, 40, 40), width=5)

    # Head & Hair
    head_y = cy - 165 + bob
    draw.ellipse([cx - 118, head_y - 128, cx + 118, head_y + 60], fill=(25, 25, 25))
    draw.ellipse([cx - 105, head_y - 98, cx + 105, head_y + 112], fill=(224, 172, 130), outline=(40, 40, 40), width=6)

    # Eye Blinking (every 3 seconds)
    if (t % 3.0) > 2.85:
        draw.line([cx - 60, head_y - 15, cx - 22, head_y - 15], fill=(25, 25, 25), width=7)
        draw.line([cx + 22, head_y - 15, cx + 60, head_y - 15], fill=(25, 25, 25), width=7)
    else:
        draw.ellipse([cx - 60, head_y - 33, cx - 22, head_y + 3], fill=(255, 255, 255), outline=(25, 25, 25), width=4)
        draw.ellipse([cx + 22, head_y - 33, cx + 60, head_y + 3], fill=(255, 255, 255), outline=(25, 25, 25), width=4)
        draw.ellipse([cx - 48, head_y - 22, cx - 32, head_y - 6], fill=(15, 15, 15))
        draw.ellipse([cx + 32, head_y - 22, cx + 48, head_y - 6], fill=(15, 15, 15))

    # Moustache & Lip-Sync Mouth
    draw.arc([cx - 52, head_y + 22, cx + 52, head_y + 60], start=180, end=360, fill=(25, 25, 25), width=10)
    mouth_open = abs(math.sin(t * 18)) * 28 if t < audio_dur else 3
    draw.ellipse(
        [cx - 30, head_y + 48, cx + 30, head_y + 52 + mouth_open],
        fill=(180, 40, 40),
        outline=(25, 25, 25),
        width=4,
    )

    return np.array(img)


print(f"3. Rendering {TOTAL_FRAMES} HD frames via FFmpeg pipe...")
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
    AUDIO_FILE,
    "-c:v",
    "libx264",
    "-pix_fmt",
    "yuv420p",
    "-preset",
    "ultrafast",
    "-c:a",
    "aac",
    "-b:a",
    "128k",
    "-t",
    f"{DURATION:.2f}",
    FINAL_VIDEO,
]

process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
try:
    for i in range(TOTAL_FRAMES):
        t = i / FPS
        frame = make_frame(t)
        process.stdin.write(frame.tobytes())
except BrokenPipeError:
    print("FFmpeg closed pipe early after finishing target duration.")
finally:
    if process.stdin:
        try:
            process.stdin.close()
        except Exception:
            pass
    process.wait()

print("4. Video rendered successfully:", FINAL_VIDEO)


def send_telegram_video(video_path, caption):
    if not TELEGRAM_TOKEN or not CHAT_ID:
        print("Telegram credentials missing; skipping Telegram upload.")
        return

    print("5. Sending preview video to Telegram...")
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


send_telegram_video(FINAL_VIDEO, f"🎬 2D Cartoon Test Preview\n\n{script_text}")
