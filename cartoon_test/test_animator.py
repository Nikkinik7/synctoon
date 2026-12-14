import asyncio
import math
import os
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import edge_tts

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

WORK_DIR = "cartoon_test/build"
os.makedirs(WORK_DIR, exist_ok=True)
FINAL_VIDEO = f"{WORK_DIR}/cartoon_sample.mp4"

W, H = 1080, 1920
FPS = 30


def find_malayalam_font(size=42):
    font_candidates = [
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansMalayalam-Bold.otf",
        "/usr/share/fonts/truetype/malayalam/Rachana-Bold.ttf",
        "/usr/share/fonts/truetype/malayalam/Meera-Regular.ttf",
    ]
    for path in font_candidates:
        if os.path.exists(path):
            print("Loaded Malayalam font:", path)
            return ImageFont.truetype(path, size)
    print("WARNING: Malayalam font not found, using default")
    return ImageFont.load_default()


# പൂർണ്ണമായും പുതിയ 4-സീൻ കഥ (ഓരോ സീനിനും കൃത്യമായ action, expression, objects)
SCENES = [
    {
        "narration": "നട്ടപ്പാതിരയ്ക്ക് കയ്യിലൊരു റാന്തൽ വിളക്കുമായി അരുൺ ഇരുണ്ട കാട്ടിലൂടെ നടക്കുകയായിരുന്നു.",
        "bg_type": "dark_forest",
        "action": "walk",
        "expression": "worried",
        "prop": "lantern",
    },
    {
        "narration": "പെട്ടെന്ന് മുന്നിലെ വഴി രണ്ടായി പിരിഞ്ഞപ്പോൾ ഏത് വഴി പോകണമെന്നറിയാതെ അവൻ ആകെ പരിഭ്രമിച്ചു.",
        "bg_type": "fork_road",
        "action": "look_around",
        "expression": "scared",
        "prop": "lantern",
    },
    {
        "narration": "അപ്പോഴാണ് വലിയ ആൽമരത്തിൽ നിന്ന് സ്വർണ്ണനിറമുള്ള മിന്നാമിന്നികൾ ഇറങ്ങിവന്ന് വഴി കാണിച്ചത്.",
        "bg_type": "magic_tree",
        "action": "walk_happy",
        "expression": "amazed",
        "prop": "fireflies",
    },
    {
        "narration": "മിന്നാമിന്നികൾ കാണിച്ച വഴിയിലൂടെ നടന്ന് അവൻ സുരക്ഷിതമായി തന്റെ ഗ്രാമത്തിലെ വീട്ടിൽ തിരിച്ചെത്തി.",
        "bg_type": "village_home",
        "action": "wave_happy",
        "expression": "happy",
        "prop": "home_light",
    },
]


async def generate_scene_audio(text, index):
    out_audio = f"{WORK_DIR}/voice_{index}.mp3"
    communicate = edge_tts.Communicate(text, "ml-IN-MidhunNeural", rate="+3%")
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


print("1. Generating Malayalam Voiceovers for each scene...")
scene_assets = []
for idx, sc in enumerate(SCENES):
    audio_path, dur = asyncio.run(generate_scene_audio(sc["narration"], idx))
    scene_assets.append(
        {
            **sc,
            "audio": audio_path,
            "duration": dur + 0.4,
        }
    )

concat_list = f"{WORK_DIR}/audio_list.txt"
with open(concat_list, "w") as f:
    for item in scene_assets:
        f.write(f"file '{os.path.abspath(item['audio'])}'\n")

FULL_VOICE = f"{WORK_DIR}/full_voice.mp3"
subprocess.run(
    ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list, "-c", "copy", FULL_VOICE],
    check=True,
)

total_duration = sum(item["duration"] for item in scene_assets)

# ആംബിയന്റ് പശ്ചാത്തല സംഗീതം കൂടി ചേർക്കുന്നു
FINAL_AUDIO = f"{WORK_DIR}/final_mix.m4a"
subprocess.run(
    [
        "ffmpeg",
        "-y",
        "-i",
        FULL_VOICE,
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=164.8:duration={total_duration + 1}",
        "-filter_complex",
        "[1:a]volume=0.035,afade=t=in:st=0:d=1[bgm];[0:a][bgm]amix=inputs=2:duration=first[out]",
        "-map",
        "[out]",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        FINAL_AUDIO,
    ],
    check=True,
)

FONT_SUB = find_malayalam_font(42)
FONT_TAG = find_malayalam_font(28)

rng = np.random.default_rng(101)
STARS = [(int(rng.integers(30, W - 30)), int(rng.integers(50, 750)), int(rng.integers(2, 6))) for _ in range(45)]
FIREFLIES = [
    {
        "x": float(rng.uniform(100, W - 100)),
        "y": float(rng.uniform(450, 1450)),
        "phase": float(rng.uniform(0, 6.28)),
    }
    for _ in range(28)
]


def draw_tree(draw, x, base_y, scale=1.0, glowing=False):
    trunk_w = int(46 * scale)
    trunk_h = int(280 * scale)
    draw.rectangle(
        [x - trunk_w // 2, base_y - trunk_h, x + trunk_w // 2, base_y],
        fill=(62, 39, 35),
        outline=(30, 20, 15),
        width=4,
    )
    canopy_color = (46, 125, 50) if glowing else (24, 58, 36)
    highlight_color = (102, 187, 106) if glowing else (34, 78, 48)
    r = int(150 * scale)
    cy = base_y - trunk_h - int(40 * scale)
    draw.ellipse([x - r, cy - r, x + r, cy + r], fill=canopy_color)
    draw.ellipse([x - int(r * 1.2), cy - int(r * 0.5), x - int(r * 0.2), cy + int(r * 0.7)], fill=highlight_color)
    draw.ellipse([x + int(r * 0.2), cy - int(r * 0.5), x + int(r * 1.2), cy + int(r * 0.7)], fill=highlight_color)


def draw_background(draw, bg_type, local_t, global_t):
    # രാത്രി ആകാശം
    draw.rectangle([0, 0, W, H], fill=(14, 22, 42))

    # ചന്ദ്രൻ
    draw.ellipse([820, 140, 960, 280], fill=(255, 249, 196))
    draw.ellipse([850, 130, 980, 260], fill=(14, 22, 42))

    # നക്ഷത്രങ്ങൾ
    for sx, sy, sr in STARS:
        twinkle = 180 + int(75 * math.sin(global_t * 4 + sx))
        draw.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=(255, 255, 230, twinkle))

    # ദൂരെയുള്ള കുന്നുകൾ
    draw.ellipse([-250, 980, 850, 1480], fill=(22, 42, 48))
    draw.ellipse([300, 960, 1400, 1480], fill=(18, 36, 42))

    # നിലം
    ground_y = 1320
    draw.rectangle([0, ground_y, W, H], fill=(28, 52, 32))

    # നടക്കുമ്പോൾ പിന്നിലേക്ക് നീങ്ങുന്ന മരങ്ങൾ (Scrolling Parallax)
    scroll_speed = 180 if bg_type in ["dark_forest", "magic_tree"] else 0
    for i in range(4):
        tx = int((i * 360 - local_t * scroll_speed) % (W + 300)) - 150
        draw_tree(draw, tx, ground_y + 20, scale=0.85, glowing=(bg_type == "magic_tree"))

    if bg_type == "fork_road":
        # രണ്ടായി പിരിയുന്ന വഴി + ദിശാസൂചിക ബോർഡ്
        draw.polygon([(420, H), (660, H), (570, ground_y), (510, ground_y)], fill=(93, 64, 55))
        draw.polygon([(510, ground_y + 160), (540, ground_y + 160), (220, ground_y + 20), (180, ground_y + 20)], fill=(93, 64, 55))
        draw.polygon([(540, ground_y + 160), (570, ground_y + 160), (900, ground_y + 20), (860, ground_y + 20)], fill=(93, 64, 55))
        # Signpost
        draw.rectangle([760, ground_y - 160, 778, ground_y + 30], fill=(121, 85, 72))
        draw.polygon([(690, ground_y - 150), (770, ground_y - 150), (770, ground_y - 115), (690, ground_y - 115), (665, ground_y - 132)], fill=(215, 204, 200))
        draw.polygon([(770, ground_y - 105), (850, ground_y - 105), (875, ground_y - 88), (850, ground_y - 70), (770, ground_y - 70)], fill=(215, 204, 200))

    elif bg_type == "magic_tree":
        # നടുവിൽ വലിയ മാന്ത്രിക ആൽമരം
        draw_tree(draw, 780, ground_y + 40, scale=1.45, glowing=True)

    elif bg_type == "village_home":
        # ഗ്രാമത്തിലെ കേരളീയ വീട് + ജനാലയിലെ സ്വർണ്ണവെളിച്ചം
        hx, hy = 720, ground_y + 30
        draw.rectangle([hx - 170, hy - 210, hx + 170, hy], fill=(245, 235, 210), outline=(60, 40, 30), width=5)
        draw.polygon([(hx - 210, hy - 210), (hx, hy - 350), (hx + 210, hy - 210)], fill=(183, 65, 45), outline=(60, 30, 20))
        # വാതിൽ
        draw.rectangle([hx - 35, hy - 130, hx + 35, hy], fill=(109, 76, 65), outline=(40, 25, 20), width=4)
        # തിളങ്ങുന്ന ജനാലകൾ
        draw.rectangle([hx - 130, hy - 140, hx - 70, hy - 80], fill=(255, 213, 79), outline=(60, 40, 30), width=4)
        draw.rectangle([hx + 70, hy - 140, hx + 130, hy - 80], fill=(255, 213, 79), outline=(60, 40, 30), width=4)


def draw_main_character(draw, action, expression, prop, local_t, global_t, is_speaking):
    # ക്യാരക്ടറിന്റെ സ്ഥാനം (സീൻ അനുസരിച്ച് നീങ്ങുന്നു)
    if action == "walk":
        cx = 420 + int(math.sin(local_t * 2) * 25)
    elif action == "walk_happy":
        cx = 360 + int(min(local_t * 35, 140))
    elif action == "wave_happy":
        cx = 360
    else:
        cx = 460

    cy = 1090
    is_walking = action in ["walk", "walk_happy"]
    bob = int(abs(math.sin(local_t * 10)) * 14) if is_walking else int(math.sin(local_t * 5) * 6)

    # --- കാലുകൾ (Walking Leg Cycle Animation) ---
    hip_y = cy + 250 + bob
    if is_walking:
        leg_swing = math.sin(local_t * 10) * 55
        # ഇടതു കാൽ
        lx = cx - int(leg_swing)
        ly = hip_y + 185 - int(abs(math.cos(local_t * 10)) * 18)
        draw.line([(cx - 30, hip_y), (lx, ly)], fill=(210, 155, 110), width=32)
        draw.ellipse([lx - 28, ly - 12, lx + 28, ly + 16], fill=(62, 39, 35))
        # വലതു കാൽ
        rx = cx + int(leg_swing)
        ry = hip_y + 185 - int(abs(math.sin(local_t * 10)) * 18)
        draw.line([(cx + 30, hip_y), (rx, ry)], fill=(210, 155, 110), width=32)
        draw.ellipse([rx - 28, ry - 12, rx + 28, ry + 16], fill=(62, 39, 35))
    else:
        draw.line([(cx - 35, hip_y), (cx - 40, hip_y + 185)], fill=(210, 155, 110), width=32)
        draw.line([(cx + 35, hip_y), (cx + 40, hip_y + 185)], fill=(210, 155, 110), width=32)
        draw.ellipse([cx - 68, hip_y + 173, cx - 12, hip_y + 201], fill=(62, 39, 35))
        draw.ellipse([cx + 12, hip_y + 173, cx + 68, hip_y + 201], fill=(62, 39, 35))

    # --- ഉടൽ (ഷർട്ട് & മടക്കിക്കുത്തിയ മുണ്ട്) ---
    draw.rounded_rectangle(
        [cx - 95, cy + bob, cx + 95, cy + 210 + bob],
        radius=35,
        fill=(255, 183, 77),
        outline=(40, 30, 20),
        width=5,
    )
    # മടക്കിക്കുത്തിയ മുണ്ട്
    draw.rectangle(
        [cx - 90, cy + 195 + bob, cx + 90, cy + 315 + bob],
        fill=(255, 255, 255),
        outline=(40, 40, 40),
        width=5,
    )
    draw.line([cx - 90, cy + 295 + bob, cx + 90, cy + 295 + bob], fill=(218, 165, 32), width=10)

    # --- ഇടതു കൈ (Gesture / Waving) ---
    if action == "wave_happy":
        wx = cx - 165 + int(math.sin(local_t * 14) * 35)
        wy = cy - 45 + int(math.cos(local_t * 14) * 20) + bob
        draw.line([(cx - 90, cy + 45 + bob), (wx, wy)], fill=(255, 183, 77), width=34)
        draw.ellipse([wx - 22, wy - 22, wx + 22, wy + 22], fill=(224, 172, 130), outline=(40, 30, 20), width=4)
    elif action == "look_around":
        # തലയിൽ കൈ വെച്ച് ആലോചിക്കുന്നു
        draw.line([(cx - 90, cy + 45 + bob), (cx - 140, cy - 30 + bob), (cx - 85, cy - 130 + bob)], fill=(255, 183, 77), width=32)
    else:
        arm_swing = int(math.sin(local_t * 10) * 45) if is_walking else int(math.sin(local_t * 5) * 15)
        lx_hand = cx - 120 - arm_swing
        ly_hand = cy + 175 + bob
        draw.line([(cx - 90, cy + 45 + bob), (lx_hand, ly_hand)], fill=(255, 183, 77), width=34)
        draw.ellipse([lx_hand - 22, ly_hand - 22, lx_hand + 22, ly_hand + 22], fill=(224, 172, 130), outline=(40, 30, 20), width=4)

    # --- വലതു കൈ & റാന്തൽ വിളക്ക് (Lantern Prop) ---
    rx_hand = cx + 145
    ry_hand = cy + 135 + bob
    draw.line([(cx + 90, cy + 45 + bob), (rx_hand, ry_hand)], fill=(255, 183, 77), width=34)
    draw.ellipse([rx_hand - 22, ry_hand - 22, rx_hand + 22, ry_hand + 22], fill=(224, 172, 130), outline=(40, 30, 20), width=4)

    if prop == "lantern":
        swing_x = int(math.sin(local_t * 8) * 14)
        lan_x = rx_hand + swing_x
        lan_y = ry_hand + 65
        # റാന്തലിന്റെ പ്രകാശവലയം
        glow_r = 140 + int(math.sin(global_t * 15) * 15)
        draw.ellipse([lan_x - glow_r, lan_y - glow_r, lan_x + glow_r, lan_y + glow_r], fill=(255, 220, 80, 65))
        draw.line([(rx_hand, ry_hand + 15), (lan_x, lan_y - 35)], fill=(60, 60, 60), width=5)
        draw.rounded_rectangle([lan_x - 26, lan_y - 35, lan_x + 26, lan_y + 35], radius=10, fill=(255, 235, 100), outline=(50, 40, 30), width=5)

    # --- തല, മുടി & ഭാവങ്ങൾ ---
    head_y = cy - 125 + bob
    draw.ellipse([cx - 92, head_y - 102, cx + 92, head_y + 45], fill=(25, 25, 25))
    draw.ellipse([cx - 82, head_y - 78, cx + 82, head_y + 88], fill=(224, 172, 130), outline=(40, 30, 20), width=5)

    # കണ്ണുകൾ & പുരികങ്ങൾ (ഭാവത്തിനനുസരിച്ച് മാറുന്നു)
    eye_shift = int(math.sin(local_t * 4) * 8) if action == "look_around" else 0
    if (global_t % 3.2) > 3.05:
        draw.line([(cx - 48, head_y - 12), (cx - 16, head_y - 12)], fill=(25, 25, 25), width=6)
        draw.line([(cx + 16, head_y - 12), (cx + 48, head_y - 12)], fill=(25, 25, 25), width=6)
    else:
        draw.ellipse([cx - 50, head_y - 28, cx - 14, head_y + 4], fill=(255, 255, 255), outline=(25, 25, 25), width=4)
        draw.ellipse([cx + 14, head_y - 28, cx + 50, head_y + 4], fill=(255, 255, 255), outline=(25, 25, 25), width=4)
        draw.ellipse([cx - 38 + eye_shift, head_y - 18, cx - 24 + eye_shift, head_y - 4], fill=(15, 15, 15))
        draw.ellipse([cx + 24 + eye_shift, head_y - 18, cx + 38 + eye_shift, head_y - 4], fill=(15, 15, 15))

    # പുരികങ്ങൾ
    if expression in ["worried", "scared"]:
        draw.line([(cx - 52, head_y - 32), (cx - 16, head_y - 44)], fill=(25, 25, 25), width=6)
        draw.line([(cx + 16, head_y - 44), (cx + 52, head_y - 32)], fill=(25, 25, 25), width=6)
    else:
        draw.arc([cx - 52, head_y - 45, cx - 14, head_y - 25], start=180, end=360, fill=(25, 25, 25), width=6)
        draw.arc([cx + 14, head_y - 45, cx + 52, head_y - 25], start=180, end=360, fill=(25, 25, 25), width=6)

    # മീശ & സംസാരിക്കുന്ന വായ
    draw.arc([cx - 42, head_y + 16, cx + 42, head_y + 46], start=180, end=360, fill=(25, 25, 25), width=8)
    mouth_open = abs(math.sin(global_t * 18)) * 22 if is_speaking else 4
    draw.ellipse(
        [cx - 24, head_y + 38, cx + 24, head_y + 42 + mouth_open],
        fill=(180, 40, 40),
        outline=(25, 25, 25),
        width=4,
    )


def draw_fireflies_guide(draw, global_t, guide_mode=False):
    for idx, f in enumerate(FIREFLIES):
        if guide_mode:
            # അരുണിന് മുന്നിൽ വഴി കാണിച്ചു പറക്കുന്ന മിന്നാമിന്നികൾ
            fx = 550 + (idx * 18) % 450 + math.sin(global_t * 3 + f["phase"]) * 35
            fy = 980 - ((idx * 12) % 320) + math.cos(global_t * 2.5 + f["phase"]) * 30
        else:
            fx = (f["x"] + math.sin(global_t * 1.8 + f["phase"]) * 60) % W
            fy = (f["y"] + math.cos(global_t * 1.4 + f["phase"]) * 45) % 1350

        glow = 150 + int(105 * math.sin(global_t * 6 + f["phase"]))
        draw.ellipse([fx - 18, fy - 18, fx + 18, fy + 18], fill=(255, 230, 90, glow // 3))
        draw.ellipse([fx - 7, fy - 7, fx + 7, fy + 7], fill=(255, 255, 180, glow))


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


def render_frame(asset, local_t, global_t):
    img = Image.new("RGB", (W, H), (14, 22, 42))
    draw = ImageDraw.Draw(img, "RGBA")

    # 1. സീനിനൊത്ത പശ്ചാത്തലം
    draw_background(draw, asset["bg_type"], local_t, global_t)

    # 2. മെയിൻ ക്യാരക്ടർ & ഒബ്ജക്റ്റുകൾ
    is_speaking = local_t < (asset["duration"] - 0.35)
    draw_main_character(
        draw,
        asset["action"],
        asset["expression"],
        asset["prop"],
        local_t,
        global_t,
        is_speaking,
    )

    # 3. മിന്നാമിന്നികൾ (Scene 3 & 4-ൽ വഴി കാണിക്കുന്നു)
    if asset["prop"] == "fireflies" or asset["bg_type"] == "village_home":
        draw_fireflies_guide(draw, global_t, guide_mode=(asset["prop"] == "fireflies"))

    # 4. പ്രോഗ്രസ് ബാർ & വാട്ടർമാർക്ക്
    prog = min(global_t / total_duration, 1.0)
    draw.rectangle([0, 0, W, 12], fill=(0, 0, 0, 140))
    draw.rectangle([0, 0, int(W * prog), 12], fill=(255, 200, 50, 255))
    draw.text((W - 240, 35), "Kuttettan Stories", font=FONT_TAG, fill=(255, 255, 255, 180))

    # 5. മലയാളം സബ്‌ടൈറ്റിൽ ബോക്സ്
    lines = wrap_text(draw, asset["narration"], FONT_SUB, W - 140)
    line_height = 62
    box_h = len(lines) * line_height + 44
    box_y = H - box_h - 140

    draw.rounded_rectangle(
        [50, box_y, W - 50, box_y + box_h],
        radius=28,
        fill=(10, 15, 25, 200),
        outline=(255, 215, 90, 180),
        width=3,
    )

    for idx_l, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=FONT_SUB)
        lw = bbox[2] - bbox[0]
        tx = (W - lw) // 2
        ty = box_y + 20 + idx_l * line_height
        draw.text((tx + 2, ty + 2), line, font=FONT_SUB, fill=(0, 0, 0, 240))
        draw.text((tx, ty), line, font=FONT_SUB, fill=(255, 255, 255, 255))

    return np.array(img)


print(f"2. Rendering {total_duration:.1f}s pure code-drawn animated story...")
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
            arr = render_frame(asset, local_t, global_t)
            process.stdin.write(arr.tobytes())
            global_frame += 1
except BrokenPipeError:
    print("FFmpeg stream closed.")
finally:
    if process.stdin:
        try:
            process.stdin.close()
        except Exception:
            pass
    process.wait()

print("3. Rendered successfully:", FINAL_VIDEO)

full_caption = "\n".join([f"• {s['narration']}" for s in scene_assets])


def send_telegram_video(video_path, caption):
    if not TELEGRAM_TOKEN or not CHAT_ID:
        print("Telegram credentials missing.")
        return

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


send_telegram_video(FINAL_VIDEO, f"🎬 Pure Code-Drawn 2D Cartoon Story\n\n{full_caption}")
