import os
import re
import sys
import json
import shutil
import asyncio
import subprocess
import requests
import edge_tts

BOT_TOKEN = os.environ.get("CARTOON_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TG_BASE = "".join(["ht", "tps://", "api.telegram.org/bot", BOT_TOKEN])

KIT_DIR = "cartoon_test/cartoon-short-kit"
PROJECT_DIR = "cartoon_test/active_short"
OUTPUT_VIDEO = "cartoon_test/preview_output.mp4"
WORK_DIR = "cartoon_test/work"

os.makedirs(WORK_DIR, exist_ok=True)


def get_gemini_keys():
    keys = []
    for i in range(1, 10):
        k = os.environ.get(f"GEMINI_API_KEY_{i}", "").strip()
        if k:
            keys.append(k)
    multi = os.environ.get("GEMINI_API_KEYS", "").strip()
    if multi:
        for k in multi.split(","):
            k = k.strip()
            if k and k not in keys:
                keys.append(k)
    return keys


def call_gemini_text(prompt, expect_json=False):
    keys = get_gemini_keys()
    if not keys:
        raise RuntimeError("No GEMINI_API_KEY found in environment!")

    models = ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash"]
    last_err = ""
    for model in models:
        for key in keys:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.6}
            }
            if expect_json:
                payload["generationConfig"]["responseMimeType"] = "application/json"
            try:
                r = requests.post(url, json=payload, timeout=90)
                if r.status_code == 200:
                    data = r.json()
                    return data["candidates"][0]["content"]["parts"][0]["text"]
                last_err = f"{model} ({r.status_code}): {r.text[:250]}"
            except Exception as e:
                last_err = str(e)
    raise RuntimeError(f"All Gemini API calls failed. Last error: {last_err}")


def send_tg_message(text):
    if not BOT_TOKEN or not CHAT_ID:
        return
    requests.post(f"{TG_BASE}/sendMessage", data={"chat_id": CHAT_ID, "text": text[:4000]}, timeout=30)


def send_video_for_approval(video_path, caption_text):
    if not BOT_TOKEN or not CHAT_ID:
        return
    keyboard = {
        "inline_keyboard": [
            [{"text": "✅ Approve & Upload to YouTube", "callback_data": "approve_yt"}],
            [{"text": "✏️ Modify Story / Visuals", "callback_data": "modify_req"}]
        ]
    }
    with open(video_path, "rb") as vf:
        r = requests.post(
            f"{TG_BASE}/sendVideo",
            data={
                "chat_id": CHAT_ID,
                "caption": caption_text[:1000],
                "reply_markup": json.dumps(keyboard)
            },
            files={"video": ("cartoon_preview.mp4", vf, "video/mp4")},
            timeout=180
        )
    print("Telegram sendVideo status:", r.status_code, r.text[:200])


async def generate_malayalam_voiceover(story_text, out_mp3):
    clean_text = re.sub(r'["“”]', '', story_text).strip()
    communicate = edge_tts.Communicate(clean_text, "ml-IN-MidhunNeural", rate="+0%")
    await communicate.save(out_mp3)
    return out_mp3


def run_cmd(cmd, cwd=None):
    print(f"RUN [{cwd or '.'}]: {cmd}")
    res = subprocess.run(cmd, shell=True, cwd=cwd, text=True, capture_output=True)
    if res.stdout:
        print(res.stdout[-1500:])
    if res.returncode != 0:
        print("STDERR:", res.stderr[-2000:])
        raise RuntimeError(f"Command failed ({res.returncode}): {cmd}\n{res.stderr[-800:]}")
    return res.stdout


def extract_js_code(raw_text):
    m = re.search(r"```(?:javascript|js)?\s*\n(.*?)```", raw_text, re.DOTALL)
    if m:
        return m.group(1).strip()
    return raw_text.strip()


def inject_safe_math_helpers(js_code):
    """Ensure common math/easing helpers exist without causing redeclaration errors."""
    lines = js_code.splitlines()
    last_import_idx = -1
    imported_names = set()

    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("import "):
            last_import_idx = i
            m = re.search(r"\{([^}]+)\}", stripped)
            if m:
                for item in m.group(1).split(","):
                    name = item.strip().split(" as ")[-1].strip()
                    if name:
                        imported_names.add(name)

    helpers = []
    if "clamp" not in imported_names and not re.search(r"\b(function|const|let|var)\s+clamp\b", js_code):
        helpers.append("var clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));")
    if "lerp" not in imported_names and not re.search(r"\b(function|const|let|var)\s+lerp\b", js_code):
        helpers.append("var lerp = (a, b, t) => a + (b - a) * t;")
    if "smooth" not in imported_names and not re.search(r"\b(function|const|let|var)\s+smooth\b", js_code):
        helpers.append("var smooth = (t) => { const x = Math.max(0, Math.min(1, t)); return x * x * (3 - 2 * x); };")
    if "smoother" not in imported_names and not re.search(r"\b(function|const|let|var)\s+smoother\b", js_code):
        helpers.append("var smoother = (t) => { const x = Math.max(0, Math.min(1, t)); return x * x * x * (x * (x * 6 - 15) + 10); };")

    if not helpers:
        return js_code

    inject_block = "\n// Auto-injected safe math helpers\n" + "\n".join(helpers) + "\n"
    if last_import_idx >= 0:
        lines.insert(last_import_idx + 1, inject_block)
        return "\n".join(lines)
    return inject_block + "\n" + js_code


def generate_story_js(story_text, phrases_json_str):
    example_story_path = os.path.join(KIT_DIR, "example", "soldier", "story.js")
    example_roman_path = os.path.join(KIT_DIR, "engine", "roman.js")
    example_motion_path = os.path.join(KIT_DIR, "engine", "motion.js")

    with open(example_story_path, "r", encoding="utf-8") as f:
        example_story_js = f.read()
    with open(example_roman_path, "r", encoding="utf-8") as f:
        roman_js_head = f.read()[:4500]
    with open(example_motion_path, "r", encoding="utf-8") as f:
        motion_js_head = f.read()[:3000]

    prompt = f"""
You are an expert 3D/2D Toon Animation Director using a Three.js + Canvas card engine (`story.js`) rendering in **9:16 vertical portrait (1080x1920)**.
Study the exact structure, imports, exports, coordinate conventions, and helper calls in the working reference `story.js` below, and write a complete, bug-free replacement `story.js` that visually illustrates the Malayalam story below!

### CRITICAL CAMERA, FRAMING & STAGING RULES (MUST OBEY):
1. **NEVER ZOOM TOO CLOSE OR HIT OBJECTS:**
   - This is a narrow 9:16 vertical frame! In `camAt` / `camFromKeys`, the camera distance `d` MUST ALWAYS be between **`6.0` and `10.5` meters** (use `7.5` to `9.5` for wide/two-shot framing, and never less than `5.5` even for close-ups so full characters and props stay clearly visible without extreme zoom).
   - Keep camera yaw (`az` / angle) within **`-0.35` to `+0.35` radians** (front-facing semi-circle) and camera height/pitch (`el`) gentle (`0.12` to `0.28` radians) looking at `target: [x, 1.15, z]`.
   - **CLEAR CAMERA CORRIDOR:** Place ALL actors near `z = -0.5` to `+0.5` (with `x` spread nicely between `-1.4` and `+1.4`). Place ALL background scenery, trees, pillars, houses, and walls **BEHIND** the actors (`z <= -2.0`). **NEVER** place any pillar, tree, wall, or prop at `z > 0.8` or between the camera and the actors, so the camera NEVER clips inside a tree or pillar!
2. **SHARP, CLEAR VISUALS (LOW BLUR):**
   - In `dofAt(f)`, keep `cInf` very subtle (`0` to `3.5` max) so the background scenery and story props remain crisp and readable rather than heavily blurred.
3. **LITERAL STORY PROPS & VISUAL STORYTELLING:**
   - Build clear, colorful 3D props from primitives/textures representing the exact objects in the Malayalam story (e.g., mango tree with bright yellow/orange mangoes, house, glass/cup on a table, boat on river, rain drops, bag, letters, food) positioned clearly beside or behind the characters (`z = -1.5` to `-3.5`, `x = -1.8` to `+1.8`) so the viewer immediately sees every story element!
4. **ENGINE COMPATIBILITY:**
   - Preserve the exact same ES module `import` paths and `export` signatures (`SHOTS`, `shotAt`, `camAt`, `dofAt`, `LIGHTS`, `lightFor`, `worldAt`, `actorsAt`, `fxAt`, etc.) used in the reference `story.js`.
   - Define or import every helper function you call (never redeclare imported names).
   - Match shot timing directly to `phrases.json` below (`endFrame` of the last shot must cover the full `total_frames`).
   - Keep characters properly grounded on the ground/deck (`y` aligned to surface), facing the camera (`yaw` near `0`) or angled slightly toward each other, with valid outfit keys, poses, and expressions from `roman.js`.
   - Return ONLY valid JavaScript code for `story.js` (no markdown explanation outside code).

### MALAYALAM STORY SCRIPT:
{story_text}

### TIMING DATA (`phrases.json`):
{phrases_json_str}

### REFERENCE `roman.js` (Outfits, Poses, Expressions):
{roman_js_head}

### REFERENCE `motion.js` (Camera & Idle helpers):
{motion_js_head}

### WORKING REFERENCE `example/soldier/story.js` (Follow this exact API & structure):
{example_story_js}
"""
    raw = call_gemini_text(prompt, expect_json=False)
    code = extract_js_code(raw)
    return inject_safe_math_helpers(code)


async def build_video_from_story(story_text, custom_audio_path=None):
    if not os.path.exists(KIT_DIR):
        raise RuntimeError(f"Kit directory not found at {KIT_DIR}. Run Unzip workflow first!")

    if os.path.exists(PROJECT_DIR):
        shutil.rmtree(PROJECT_DIR)

    # 1. Setup project using kit's setup.sh
    setup_script = os.path.abspath(os.path.join(KIT_DIR, "tools", "setup.sh"))
    abs_project = os.path.abspath(PROJECT_DIR)
    run_cmd(f"bash '{setup_script}' '{abs_project}'")

    # Copy example audio.py as baseline synth/SFX generator
    example_audio = os.path.join(KIT_DIR, "example", "soldier", "audio.py")
    if os.path.exists(example_audio):
        shutil.copy(example_audio, os.path.join(PROJECT_DIR, "audio.py"))

    # 2. Prepare Malayalam script & Voiceover
    script_txt_path = os.path.join(PROJECT_DIR, "script.txt")
    with open(script_txt_path, "w", encoding="utf-8") as f:
        f.write(story_text.strip())

    voice_mp3_path = os.path.join(PROJECT_DIR, "voice.mp3")
    if custom_audio_path and os.path.exists(custom_audio_path):
        shutil.copy(custom_audio_path, voice_mp3_path)
    else:
        await generate_malayalam_voiceover(story_text, voice_mp3_path)

    # 3. Align timing with timing.py
    work_sub = os.path.join(PROJECT_DIR, "work")
    os.makedirs(work_sub, exist_ok=True)
    run_cmd("python3 timing.py voice.mp3 script.txt --out work", cwd=PROJECT_DIR)

    phrases_path = os.path.join(work_sub, "phrases.json")
    with open(phrases_path, "r", encoding="utf-8") as f:
        phrases_json_str = f.read()

    # 4. Generate custom story.js for this Malayalam story
    send_tg_message("🎨 3D/2D Toon സീനുകളും ഒബ്ജക്റ്റുകളും ക്യാമറ മൂവ്‌മെന്റുകളും തയ്യാറാക്കുന്നു...")
    story_js_code = generate_story_js(story_text, phrases_json_str)

    # Write story.js to both root and web/ (depending on where index.html imports it)
    for target in [os.path.join(PROJECT_DIR, "story.js"), os.path.join(PROJECT_DIR, "web", "story.js")]:
        if os.path.exists(os.path.dirname(target)):
            with open(target, "w", encoding="utf-8") as f:
                f.write(story_js_code)

    # 5. Generate music + SFX stems and mix at 50% (-6 dB)
    if os.path.exists(os.path.join(PROJECT_DIR, "audio.py")):
        run_cmd("python3 audio.py", cwd=PROJECT_DIR)
    if os.path.exists(os.path.join(PROJECT_DIR, "mix.py")) and os.path.exists(os.path.join(PROJECT_DIR, "music.wav")):
        run_cmd("python3 mix.py voice.mp3 music.wav sfx.wav", cwd=PROJECT_DIR)

    # 6. Render frames via Playwright + Chromium SwiftShader
    phrases_data = json.loads(phrases_json_str)
    total_frames = int(phrases_data.get("total_frames") or phrases_data.get("frames") or 450)
    last_frame = max(30, total_frames - 1)

    send_tg_message(f"🎬 {total_frames} ഫ്രെയിമുകൾ 3D Toon എഞ്ചിനിൽ റെൻഡർ ചെയ്യുന്നു (ഏകദേശം 2-3 മിനിറ്റ്)...")
    run_cmd(f'node render.mjs frames "0-{last_frame}"', cwd=PROJECT_DIR)

    # 7. Encode final MP4 via finish.sh (or ffmpeg fallback)
    if os.path.exists(os.path.join(PROJECT_DIR, "finish.sh")):
        run_cmd('bash finish.sh "Kuttettan Malayalam Story"', cwd=PROJECT_DIR)

    # Locate generated MP4
    rendered_mp4 = None
    for root, _, files in os.walk(PROJECT_DIR):
        for fn in files:
            if fn.endswith(".mp4"):
                rendered_mp4 = os.path.join(root, fn)
                break
        if rendered_mp4:
            break

    if not rendered_mp4 or not os.path.exists(rendered_mp4):
        rendered_mp4 = OUTPUT_VIDEO
        audio_input = os.path.join(PROJECT_DIR, "mixed.wav") if os.path.exists(os.path.join(PROJECT_DIR, "mixed.wav")) else voice_mp3_path
        run_cmd(
            f'ffmpeg -y -framerate 30 -i "{PROJECT_DIR}/frames/f%04d.jpg" -i "{audio_input}" '
            f'-c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 192k -shortest "{OUTPUT_VIDEO}"'
        )
    else:
        shutil.copy(rendered_mp4, OUTPUT_VIDEO)

    send_video_for_approval(
        OUTPUT_VIDEO,
        "🎬 3D/2D Toon പ്രിവ്യൂ വീഡിയോ തയ്യാറായി!\n\nYouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യാൻ താഴെ 'Approve' അമർത്തുക, അല്ലെങ്കിൽ മാറ്റങ്ങൾ വരുത്താൻ 'Modify' തിരഞ്ഞെടുക്കുക."
    )
    return OUTPUT_VIDEO
