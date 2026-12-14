import os
import math
import random
import asyncio
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import edge_tts

# ==========================================
# 1. പുതിയ കഥ (മഴയും പൂച്ചക്കുട്ടിയും)
# ==========================================
STORY_SCENES = [
    {
        "text": "വൈകുന്നേരം നല്ല മഴയുള്ള സമയത്ത് അരുൺ തന്റെ കുടയും ചൂടി വീട്ടിലേക്ക് നടക്കുകയായിരുന്നു.",
        "bg": "rain_street",
        "action": "walk_umbrella",
        "emotion": "neutral"
    },
    {
        "text": "പെട്ടെന്ന് വഴിയരികിൽ മഴ നനഞ്ഞ് വിറച്ചിരിക്കുന്ന ഒരു ചെറിയ പൂച്ചക്കുട്ടിയെ അവൻ കണ്ടു.",
        "bg": "rain_street_cat",
        "action": "look_down",
        "emotion": "surprised"
    },
    {
        "text": "പാവം തോന്നിയ അരുൺ തന്റെ കുട ആ പൂച്ചക്കുട്ടിക്ക് മുകളിൽ പിടിച്ച് അതിനെ മഴയിൽ നിന്ന് രക്ഷിച്ചു.",
        "bg": "rain_street_cat",
        "action": "shelter_cat",
        "emotion": "caring"
    },
    {
        "text": "പിന്നീട് ആ പൂച്ചക്കുട്ടിയെയും കയ്യിലെടുത്ത് സന്തോഷത്തോടെ അവൻ തന്റെ വീട്ടിലേക്ക് നടന്നു.",
        "bg": "home_rain",
        "action": "carry_cat",
        "emotion": "happy"
    }
]

VOICE = "ml-IN-MidhunNeural"
WIDTH, HEIGHT = 720, 1280
FPS = 24
OUTPUT_VIDEO = "cartoon_test/kuttettan_story_v2.mp4"

# മലയാളം ഫോണ്ട് കണ്ടെത്താനുള്ള ഫംഗ്ഷൻ
def get_malayalam_font(size):
    font_paths = [
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansMalayalam-Bold.otf",
        "NotoSansMalayalam-Bold.ttf"
    ]
    for path in font_paths:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()

# ==========================================
# 2. ഓഡിയോ ജനറേഷൻ (Edge-TTS)
# ==========================================
async def generate_audio_segments():
    os.makedirs("cartoon_test/temp", exist_ok=True)
    audio_files = []
    for idx, scene in enumerate(STORY_SCENES):
        out_path = f"cartoon_test/temp/scene_{idx}.mp3"
        communicate = edge_tts.Communicate(scene["text"], VOICE, rate="-5%")
        await communicate.save(out_path)
        audio_files.append(out_path)
    return audio_files

def get_audio_duration(file_path):
    cmd = [
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", file_path
    ]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return float(result.stdout.strip())

# ==========================================
# 3. മെച്ചപ്പെടുത്തിയ ക്യാരക്ടർ & ബാക്ക്ഗ്രൗണ്ട് ഡ്രോയിംഗ്
# ==========================================
def draw_background(draw, bg_type, frame_idx):
    # ആകാശം (മഴക്കാറുള്ള സന്ധ്യ)
    draw.rectangle([0, 0, WIDTH, HEIGHT], fill=(22, 32, 48))
    
    # ദൂരെയുള്ള കുന്നുകൾ / മരങ്ങൾ
    draw.ellipse([-100, 620, 450, 920], fill=(18, 42, 38))
    draw.ellipse([300, 600, 850, 920], fill=(15, 36, 32))
    
    # റോഡ് / നിലം
    draw.rectangle([0, 780, WIDTH, HEIGHT], fill=(38, 42, 48))
    draw.rectangle([0, 780, WIDTH, 810], fill=(48, 75, 45)) # വശത്തെ പുല്ല്

    # തെരുവുവിളക്ക് (Street Lamp)
    draw.rectangle([580, 420, 594, 790], fill=(60, 65, 75))
    draw.polygon([(540, 420), (634, 420), (610, 395), (564, 395)], fill=(80, 85, 95))
    # വിളക്കിന്റെ മഞ്ഞ വെളിച്ചം
    light_overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    l_draw = ImageDraw.Draw(light_overlay)
    l_draw.polygon([(555, 420), (619, 420), (720, 850), (430, 850)], fill=(255, 230, 120, 45))
    l_draw.ellipse([560, 410, 614, 445], fill=(255, 240, 150, 220))
    return light_overlay

def draw_house(draw):
    # വീട് (അവസാന സീനിൽ)
    hx, hy = 430, 550
    draw.rectangle([hx, hy + 90, hx + 230, hy + 240], fill=(235, 225, 205)) # ചുമര്
    draw.polygon([(hx - 20, hy + 90), (hx + 115, hy), (hx + 250, hy + 90)], fill=(165, 55, 45)) # മേൽക്കൂര
    draw.rectangle([hx + 45, hy + 140, hx + 95, hy + 240], fill=(110, 65, 35)) # വാതിൽ
    draw.rectangle([hx + 135, hy + 135, hx + 195, hy + 185], fill=(255, 220, 110)) # ജനൽ വെളിച്ചം

def draw_kitten(draw, x, y, frame_idx, shivering=True):
    offset_x = math.sin(frame_idx * 1.5) * 3 if shivering else 0
    kx = x + offset_x
    ky = y
    # ഉടൽ
    draw.ellipse([kx - 22, ky - 15, kx + 22, ky + 20], fill=(210, 210, 215))
    # തല
    draw.ellipse([kx - 18, ky - 38, kx + 18, ky - 5], fill=(225, 225, 230))
    # ചെവികൾ
    draw.polygon([(kx - 16, ky - 32), (kx - 12, ky - 48), (kx - 4, ky - 35)], fill=(210, 210, 215))
    draw.polygon([(kx + 16, ky - 32), (kx + 12, ky - 48), (kx + 4, ky - 35)], fill=(210, 210, 215))
    # കണ്ണുകൾ
    draw.ellipse([kx - 10, ky - 26, kx - 4, ky - 20], fill=(30, 30, 30))
    draw.ellipse([kx + 4, ky - 26, kx + 10, ky - 20], fill=(30, 30, 30))
    # വാൽ
    draw.arc([kx + 15, ky - 10, kx + 40, ky + 20], start=180, end=360, fill=(200, 200, 205), width=5)

def draw_character(draw, cx, cy, frame_idx, action, emotion, is_speaking):
    # നടക്കുമ്പോഴുള്ള ചെറിയ ചലനം
    walk_bob = abs(math.sin(frame_idx * 0.35)) * 8 if "walk" in action or action == "carry_cat" else 0
    cy -= walk_bob

    skin = (232, 182, 142)
    skin_shadow = (210, 158, 118)
    shirt_color = (42, 115, 175) # നല്ല നീല ഷർട്ട്
    shirt_dark = (30, 88, 138)
    mundu_color = (248, 248, 245)
    hair_color = (25, 25, 30)

    # 1. കാലുകളും ചെരുപ്പും (Legs & Sandals)
    leg_swing = math.sin(frame_idx * 0.35) * 14 if ("walk" in action or action == "carry_cat") else 0
    # ഇടത് കാൽ
    draw.rounded_rectangle([cx - 28 + leg_swing, cy + 165, cx - 8 + leg_swing, cy + 235], radius=8, fill=skin_shadow)
    draw.rounded_rectangle([cx - 32 + leg_swing, cy + 230, cx - 4 + leg_swing, cy + 245], radius=6, fill=(70, 45, 30))
    # വലത് കാൽ
    draw.rounded_rectangle([cx + 8 - leg_swing, cy + 165, cx + 28 - leg_swing, cy + 235], radius=8, fill=skin)
    draw.rounded_rectangle([cx + 4 - leg_swing, cy + 230, cx + 32 - leg_swing, cy + 245], radius=6, fill=(70, 45, 30))

    # 2. മുണ്ട് (Mundu with Kara)
    draw.rounded_rectangle([cx - 42, cy + 75, cx + 42, cy + 185], radius=10, fill=mundu_color, outline=(210, 210, 205), width=2)
    draw.line([cx, cy + 80, cx, cy + 185], fill=(220, 220, 215), width=2) # മുണ്ടിന്റെ മടക്ക്
    draw.rectangle([cx - 41, cy + 168, cx + 41, cy + 175], fill=(215, 165, 55)) # കസവ് കര

    # 3. ഉടൽ / ഷർട്ട് (Anatomical Torso with Rounded Shoulders & Collar)
    draw.rounded_rectangle([cx - 48, cy - 25, cx + 48, cy + 85], radius=24, fill=shirt_color)
    # ഷർട്ട് ബട്ടൺ ലൈൻ
    draw.line([cx, cy - 10, cx, cy + 80], fill=shirt_dark, width=2)
    # കോളർ
    draw.polygon([(cx - 18, cy - 25), (cx, cy - 8), (cx - 8, cy - 30)], fill=(255, 255, 255))
    draw.polygon([(cx + 18, cy - 25), (cx, cy - 8), (cx + 8, cy - 30)], fill=(255, 255, 255))

    # 4. കഴുത്ത് (Neck)
    draw.rectangle([cx - 14, cy - 45, cx + 14, cy - 20], fill=skin_shadow)

    # 5. തലയും മുഖവും (Detailed Face & Jawline)
    # ചെവികൾ
    draw.ellipse([cx - 52, cy - 105, cx - 38, cy - 80], fill=skin_shadow)
    draw.ellipse([cx + 38, cy - 105, cx + 52, cy - 80], fill=skin_shadow)
    # മുഖം
    draw.rounded_rectangle([cx - 44, cy - 140, cx + 44, cy - 42], radius=38, fill=skin)

    # 6. സ്റ്റൈലിഷ് ഹെയർസ്റ്റൈൽ (Side-parted Volume Hair)
    draw.pieslice([cx - 48, cy - 155, cx + 48, cy - 95], start=180, end=360, fill=hair_color)
    draw.ellipse([cx - 46, cy - 152, cx + 25, cy - 122], fill=hair_color)
    draw.ellipse([cx + 5, cy - 148, cx + 46, cy - 120], fill=hair_color)
    # സൈഡ് ബേൺസ് (Sideburns)
    draw.rectangle([cx - 45, cy - 120, cx - 39, cy - 98], fill=hair_color)
    draw.rectangle([cx + 39, cy - 120, cx + 45, cy - 98], fill=hair_color)

    # 7. കണ്ണുകളും പുരികങ്ങളും (Expressive Eyes & Eyebrows)
    blink = (frame_idx % 45 == 0)
    eye_y = cy - 95
    if not blink:
        # വെള്ള ഭാഗം
        draw.ellipse([cx - 28, eye_y - 9, cx - 10, eye_y + 9], fill=(255, 255, 255))
        draw.ellipse([cx + 10, eye_y - 9, cx + 28, eye_y + 9], fill=(255, 255, 255))
        # കൃഷ്ണമണി (Pupils - താഴേക്ക് നോക്കുമ്പോൾ സ്ഥാനം മാറും)
        p_off_y = 3 if action in ["look_down", "shelter_cat"] else 0
        draw.ellipse([cx - 22, eye_y - 4 + p_off_y, cx - 14, eye_y + 4 + p_off_y], fill=(20, 20, 25))
        draw.ellipse([cx + 14, eye_y - 4 + p_off_y, cx + 22, eye_y + 4 + p_off_y], fill=(20, 20, 25))
        # കണ്ണിനുള്ളിലെ തിളക്കം
        draw.ellipse([cx - 20, eye_y - 3 + p_off_y, cx - 17, eye_y + p_off_y], fill=(255, 255, 255))
        draw.ellipse([cx + 16, eye_y - 3 + p_off_y, cx + 19, eye_y + p_off_y], fill=(255, 255, 255))
    else:
        draw.line([cx - 28, eye_y, cx - 10, eye_y], fill=(40, 30, 25), width=3)
        draw.line([cx + 10, eye_y, cx + 28, eye_y], fill=(40, 30, 25), width=3)

    # പുരികങ്ങൾ
    brow_y = eye_y - 16
    draw.arc([cx - 30, brow_y - 5, cx - 8, brow_y + 5], start=190, end=350, fill=hair_color, width=3)
    draw.arc([cx + 8, brow_y - 5, cx + 30, brow_y + 5], start=190, end=350, fill=hair_color, width=3)

    # 8. മൂക്കും മീശയും (Nose & Neat Moustache)
    draw.arc([cx - 5, cy - 88, cx + 5, cy - 72], start=270, end=90, fill=skin_shadow, width=2)
    draw.arc([cx - 18, cy - 72, cx + 18, cy - 60], start=195, end=345, fill=hair_color, width=4)

    # 9. വായ (Lip-Sync Animation)
    mouth_y = cy - 58
    if is_speaking and (frame_idx % 4 < 2):
        draw.ellipse([cx - 10, mouth_y - 4, cx + 10, mouth_y + 8], fill=(140, 45, 45))
    else:
        if emotion in ["happy", "caring"]:
            draw.arc([cx - 14, mouth_y - 6, cx + 14, mouth_y + 8], start=10, end=170, fill=(110, 40, 40), width=3)
        elif emotion == "surprised":
            draw.ellipse([cx - 6, mouth_y - 3, cx + 6, mouth_y + 7], fill=(110, 40, 40))
        else:
            draw.line([cx - 12, mouth_y + 2, cx + 12, mouth_y + 2], fill=(110, 40, 40), width=3)

    # 10. കൈകളും കുടയും / പൂച്ചക്കുട്ടിയും (Arms & Props)
    if action in ["walk_umbrella", "look_down"]:
        # ഇടത് കൈ വീശുന്നു
        arm_swing = math.sin(frame_idx * 0.35) * 12 if action == "walk_umbrella" else 0
        draw.line([cx - 44, cy - 12, cx - 62, cy + 55 + arm_swing], fill=shirt_color, width=18)
        draw.ellipse([cx - 70, cy + 48 + arm_swing, cx - 52, cy + 66 + arm_swing], fill=skin)
        
        # വലത് കൈ കുട പിടിച്ചിരിക്കുന്നു
        draw.line([cx + 44, cy - 12, cx + 65, cy + 25], fill=shirt_color, width=18)
        draw.ellipse([cx + 56, cy + 16, cx + 74, cy + 34], fill=skin)
        # കുടയുടെ പിടിയും മുകൾഭാഗവും
        draw.line([cx + 65, cy + 35, cx + 65, cy - 190], fill=(40, 40, 45), width=5)
        draw.pieslice([cx - 85, cy - 265, cx + 215, cy - 115], start=180, end=360, fill=(185, 35, 45))

    elif action == "shelter_cat":
        # പൂച്ചക്കുട്ടിക്ക് മുകളിൽ കുട നീട്ടിപ്പിടിക്കുന്നു
        draw.line([cx - 44, cy - 12, cx - 55, cy + 50], fill=shirt_color, width=18)
        draw.line([cx + 44, cy - 12, cx + 95, cy + 15], fill=shirt_color, width=18)
        draw.ellipse([cx + 86, cy + 6, cx + 104, cy + 24], fill=skin)
        # കുട വലതുവശത്തേക്ക് നീട്ടി പിടിച്ചിരിക്കുന്നു
        draw.line([cx + 95, cy + 25, cx + 145, cy - 150], fill=(40, 40, 45), width=5)
        draw.pieslice([cx + 15, cy - 220, cx + 275, cy - 80], start=180, end=360, fill=(185, 35, 45))

    elif action == "carry_cat":
        # രണ്ട് കൈകൾ കൊണ്ടും പൂച്ചക്കുട്ടിയെ നെഞ്ചോട് ചേർത്ത് പിടിക്കുന്നു
        draw.line([cx - 44, cy - 12, cx - 20, cy + 35], fill=shirt_color, width=18)
        draw.line([cx + 44, cy - 12, cx + 20, cy + 35], fill=shirt_color, width=18)
        draw_kitten(draw, cx, cy + 35, frame_idx, shivering=False)
        draw.ellipse([cx - 26, cy + 28, cx - 10, cy + 44], fill=skin)
        draw.ellipse([cx + 10, cy + 28, cx + 26, cy + 44], fill=skin)

def draw_rain(draw, frame_idx):
    random.seed(frame_idx // 2)
    for _ in range(75):
        rx = random.randint(0, WIDTH)
        ry = (random.randint(0, HEIGHT) + frame_idx * 28) % HEIGHT
        draw.line([rx, ry, rx - 6, ry + 22], fill=(160, 195, 235), width=2)

# ==========================================
# 4. സബ്ടൈറ്റിൽ & താഴത്തെ വാട്ടർമാർക്ക് (No Square Boxes!)
# ==========================================
def draw_ui_overlays(img, text, sub_font, wm_font):
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # സബ്ടൈറ്റിൽ ബോക്സ് (താഴെ)
    box_margin = 40
    box_top = 980
    box_bottom = 1185
    draw.rounded_rectangle(
        [box_margin, box_top, WIDTH - box_margin, box_bottom],
        radius=22,
        fill=(10, 15, 25, 215),
        outline=(235, 190, 75, 255),
        width=3
    )

    # മലയാളം ടെക്സ്റ്റ് വേർഡ്-റാപ്പിംഗ്
    words = text.split(" ")
    lines = []
    current_line = ""
    for word in words:
        test_line = current_line + " " + word if current_line else word
        bbox = draw.textbbox((0, 0), test_line, font=sub_font)
        if bbox[2] - bbox[0] <= (WIDTH - 2 * box_margin - 40):
            current_line = test_line
        else:
            lines.append(current_line)
            current_line = word
    if current_line:
        lines.append(current_line)

    line_height = 46
    total_text_h = len(lines) * line_height
    start_y = box_top + ((box_bottom - box_top) - total_text_h) // 2

    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=sub_font)
        text_w = bbox[2] - bbox[0]
        tx = (WIDTH - text_w) // 2
        draw.text((tx, start_y + i * line_height), line, font=sub_font, fill=(255, 255, 255, 255))

    # താഴെ ശല്യമില്ലാത്ത വാട്ടർമാർക്ക് (@കുട്ടേട്ടൻ) - മുകളിലെ ചതുരക്കട്ടകൾ ഒഴിവാക്കി!
    wm_text = "@കുട്ടേട്ടൻ"
    wm_bbox = draw.textbbox((0, 0), wm_text, font=wm_font)
    wm_w = wm_bbox[2] - wm_bbox[0]
    wm_x = (WIDTH - wm_w) // 2
    wm_y = 1205  # സബ്ടൈറ്റിൽ ബോക്സിന് തൊട്ടുതാഴെ
    draw.text((wm_x, wm_y), wm_text, font=wm_font, fill=(255, 255, 255, 110))

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

# ==========================================
# 5. വീഡിയോ കംപൈലേഷൻ (FFmpeg Pipe)
# ==========================================
async def main():
    print("Generating Malayalam Voiceovers...")
    audio_files = await generate_audio_segments()
    
    # എല്ലാ ഓഡിയോയും ഒന്നിച്ചാക്കുന്നു
    concat_list = "cartoon_test/temp/concat.txt"
    with open(concat_list, "w") as f:
        for af in audio_files:
            f.write(f"file '{os.path.abspath(af)}'\n")
            
    full_audio = "cartoon_test/temp/full_audio.mp3"
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_list, "-c", "copy", full_audio], check=True)

    sub_font = get_malayalam_font(32)
    wm_font = get_malayalam_font(24)

    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{WIDTH}x{HEIGHT}",
        "-pix_fmt", "rgb24",
        "-r", str(FPS),
        "-i", "-",
        "-i", full_audio,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        OUTPUT_VIDEO
    ]

    process = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE)
    global_frame = 0

    for idx, scene in enumerate(STORY_SCENES):
        dur = get_audio_duration(audio_files[idx])
        num_frames = int(dur * FPS)
        print(f"Rendering Scene {idx+1}/{len(STORY_SCENES)} ({dur:.1f}s)...")

        for f_idx in range(num_frames):
            img = Image.new("RGB", (WIDTH, HEIGHT), (20, 30, 45))
            draw = ImageDraw.Draw(img)

            light_overlay = draw_background(draw, scene["bg"], global_frame)
            
            if scene["bg"] == "home_rain":
                draw_house(draw)

            # ക്യാരക്ടറിന്റെ സ്ഥാനം
            char_x = 260 if scene["bg"] == "rain_street_cat" else (230 if scene["bg"] == "home_rain" else 340)
            char_y = 660

            # പൂച്ചക്കുട്ടിയെ നിലത്ത് വരയ്ക്കുന്നു (ആദ്യ 2-3 സീനുകളിൽ)
            if scene["bg"] == "rain_street_cat":
                draw_kitten(draw, 440, 860, global_frame, shivering=True)

            is_speaking = (f_idx < num_frames - 6)
            draw_character(draw, char_x, char_y, global_frame, scene["action"], scene["emotion"], is_speaking)
            draw_rain(draw, global_frame)

            # തെരുവുവിളക്കിന്റെ വെളിച്ചം ചേർക്കുന്നു
            img = Image.alpha_composite(img.convert("RGBA"), light_overlay).convert("RGB")
            
            # സബ്ടൈറ്റിലും താഴത്തെ വാട്ടർമാർക്കും ചേർക്കുന്നു
            final_frame = draw_ui_overlays(img, scene["text"], sub_font, wm_font)

            process.stdin.write(final_frame.tobytes())
            global_frame += 1

    process.stdin.close()
    process.wait()
    print(f"Done! Video saved to {OUTPUT_VIDEO}")

if __name__ == "__main__":
    asyncio.run(main())
