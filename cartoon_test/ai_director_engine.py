import os
import re
import sys
import time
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

    models = ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-2.5-pro"]
    errors = []

    for attempt in range(2):
        for model in models:
            for idx, key in enumerate(keys, 1):
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.65,
                        "maxOutputTokens": 16384
                    }
                }
                if expect_json:
                    payload["generationConfig"]["responseMimeType"] = "application/json"
                try:
                    r = requests.post(url, json=payload, timeout=180)
                    if r.status_code == 200:
                        data = r.json()
                        cand = data["candidates"][0]
                        finish_reason = cand.get("finishReason", "")
                        text = cand["content"]["parts"][0]["text"]
                        if finish_reason == "MAX_TOKENS":
                            print(f"Warning: {model} hit MAX_TOKENS, trying next...")
                            continue
                        return text
                    err_msg = f"{model} [Key#{idx}] ({r.status_code}): {r.text[:180]}"
                    print("Gemini attempt failed:", err_msg)
                    errors.append(err_msg)
                    if r.status_code in (429, 503):
                        time.sleep(5)
                except Exception as e:
                    err_msg = f"{model} [Key#{idx}] EXC: {e}"
                    print("Gemini exception:", err_msg)
                    errors.append(err_msg)
        if attempt == 0:
            time.sleep(8)

    raise RuntimeError("All Gemini API calls failed:\n" + "\n".join(errors[-4:]))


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


def patch_toon_js_safety(project_dir):
    """Wrap FACE and OUTFITS in a Proxy inside toon.js so unknown keys never return undefined."""
    for rel in ["toon.js", "web/toon.js"]:
        p = os.path.join(project_dir, rel)
        if not os.path.exists(p):
            continue
        with open(p, "r", encoding="utf-8") as f:
            code = f.read()

        # Replace 'const FACE =' or 'export const FACE =' with a Proxy-wrapped version
        patched = re.sub(
            r"\b(export\s+)?(const|let|var)\s+FACE\s*=\s*\{",
            r"\1\2 FACE = new Proxy({",
            code,
            count=1
        )
        if patched != code:
            # Find matching closing brace of FACE object and attach Proxy handler
            idx = patched.find("FACE = new Proxy({")
            brace_start = patched.find("{", idx)
            depth = 0
            end_pos = -1
            for i in range(brace_start, len(patched)):
                if patched[i] == "{":
                    depth += 1
                elif patched[i] == "}":
                    depth -= 1
                    if depth == 0:
                        end_pos = i
                        break
            if end_pos != -1:
                handler = ", { get(t, k) { if (typeof k === 'symbol') return t[k]; return (k in t && t[k]) ? t[k] : (t.neutral || Object.values(t)[0]); } })"
                patched = patched[:end_pos + 1] + handler + patched[end_pos + 1:]

        # Also wrap OUTFITS in a Proxy if present
        patched2 = re.sub(
            r"\b(export\s+)?(const|let|var)\s+OUTFITS\s*=\s*\{",
            r"\1\2 OUTFITS = new Proxy({",
            patched,
            count=1
        )
        if patched2 != patched:
            idx = patched2.find("OUTFITS = new Proxy({")
            brace_start = patched2.find("{", idx)
            depth = 0
            end_pos = -1
            for i in range(brace_start, len(patched2)):
                if patched2[i] == "{":
                    depth += 1
                elif patched2[i] == "}":
                    depth -= 1
                    if depth == 0:
                        end_pos = i
                        break
            if end_pos != -1:
                handler = ", { get(t, k) { if (typeof k === 'symbol') return t[k]; return (k in t && t[k]) ? t[k] : Object.values(t)[0]; } })"
                patched2 = patched2[:end_pos + 1] + handler + patched2[end_pos + 1:]

        if patched2 != code:
            with open(p, "w", encoding="utf-8") as f:
                f.write(patched2)
            print(f"Successfully wrapped FACE & OUTFITS with safe Proxy in {p}")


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


def inject_auto_camera_guard(js_code):
    """Automatically wraps camAt and dofAt so camera never clips inside props or over-zooms in 9:16."""
    if "export function camAt" in js_code:
        js_code = js_code.replace("export function camAt", "function _rawCamAt")
        guard = """
export function camAt(f) {
  const c = _rawCamAt(f);
  if (!c) return c;
  if (typeof c.d === 'number') {
    c.d = Math.max(5.8, Math.min(10.5, c.d));
  }
  if (typeof c.az === 'number') {
    c.az = Math.max(-0.42, Math.min(0.42, c.az));
  }
  if (typeof c.el === 'number') {
    c.el = Math.max(0.08, Math.min(0.32, c.el));
  }
  if (Array.isArray(c.target) && c.target.length === 3) {
    c.target = [
      Math.max(-2.0, Math.min(2.0, c.target[0])),
      Math.max(0.85, Math.min(1.55, c.target[1])),
      Math.max(-1.5, Math.min(1.5, c.target[2]))
    ];
  }
  return c;
}
"""
        js_code += "\n" + guard

    if "export function dofAt" in js_code:
        js_code = js_code.replace("export function dofAt", "function _rawDofAt")
        dof_guard = """
export function dofAt(f) {
  const d = _rawDofAt(f);
  if (d && typeof d.cInf === 'number') {
    d.cInf = Math.min(3.5, d.cInf);
  }
  return d;
}
"""
        js_code += "\n" + dof_guard

    return js_code


def is_valid_js_file(file_path):
    res = subprocess.run(["node", "--check", file_path], capture_output=True, text=True)
    if res.returncode != 0:
        print(f"JS syntax check failed for {file_path}: {res.stderr}")
        return False
    return True


def generate_valid_story_js(story_text, phrases_json_str, total_frames):
    example_story_path = os.path.join(KIT_DIR, "example", "soldier", "story.js")
    with open(example_story_path, "r", encoding="utf-8") as f:
        example_story_js = f.read()

    prompt = f"""
You are an expert 3D/2D Toon Animation Director using a Three.js + Canvas card engine (`story.js`).
Write a complete, concise, syntactically valid replacement `story.js` (under 280 lines) that visually illustrates the Malayalam story below, following the exact ES module imports, exports, and helper signatures of the reference `story.js`.

### RULES:
1. Keep exact ES module `import` paths and `export` signatures (`SHOTS`, `shotAt`, `camAt`, `dofAt`, `LIGHTS`, `lightFor`, `worldAt`, `actorsAt`, `fxAt`, etc.) from the reference `story.js`.
2. Build clear, colorful 3D props from primitives/textures representing the key objects in the Malayalam story, placed behind or beside the characters (`z <= -1.2`) so the front view (`z > 0`) stays open.
3. Match shot timing to `phrases.json` below (last shot must reach frame {total_frames}).
4. Keep characters grounded on the surface (`y` aligned to ground/deck) and ONLY use valid outfit keys, poses, and expressions seen in the reference `story.js` (`'neutral'`, `'happy'`, `'sad'`, `'angry'`, `'surprised'`).
5. Keep code compact and complete—ensure all braces and parentheses are properly closed. Return ONLY valid JavaScript code for `story.js`.

### MALAYALAM STORY SCRIPT:
{story_text}

### TIMING DATA (`phrases.json`):
{phrases_json_str}

### REFERENCE `example/soldier/story.js`:
{example_story_js}
"""
    temp_js = os.path.join(WORK_DIR, "candidate_story.js")
    for attempt in range(3):
        raw = call_gemini_text(prompt, expect_json=False)
        code = extract_js_code(raw)
        code = inject_safe_math_helpers(code)
        code = inject_auto_camera_guard(code)
        with open(temp_js, "w", encoding="utf-8") as f:
            f.write(code)
        if is_valid_js_file(temp_js):
            print(f"Generated valid story.js on attempt {attempt + 1} ({len(code.splitlines())} lines).")
            return code
        print(f"Attempt {attempt + 1} produced incomplete/invalid JS, regenerating...")

    print("Falling back to reference story.js with auto-camera guard.")
    return inject_auto_camera_guard(example_story_js)


def get_total_frames(phrases_json_str, voice_mp3_path):
    try:
        data = json.loads(phrases_json_str)
        if isinstance(data, dict):
            if data.get("total_frames"):
                return int(data["total_frames"])
            phrases = data.get("phrases") or []
            if phrases and isinstance(phrases[-1], dict):
                end_f = phrases[-1].get("end_frame") or phrases[-1].get("f1")
                if end_f:
                    return int(end_f) + 1
        elif isinstance(data, list) and data:
            last = data[-1]
            end_f = last.get("end_frame") or last.get("f1")
            if end_f:
                return int(end_f) + 1
    except Exception:
        pass

    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", voice_mp3_path],
            text=True
        ).strip()
        return max(60, int(round(float(out) * 30)))
    except Exception:
        return 450


async def build_video_from_story(story_text, custom_audio_path=None):
    if not os.path.exists(KIT_DIR):
        raise RuntimeError(f"Kit directory not found at {KIT_DIR}. Run Unzip workflow first!")

    if os.path.exists(PROJECT_DIR):
        shutil.rmtree(PROJECT_DIR)

    # 1. Setup project using kit's setup.sh
    setup_script = os.path.abspath(os.path.join(KIT_DIR, "tools", "setup.sh"))
    abs_project = os.path.abspath(PROJECT_DIR)
    run_cmd(f"bash '{setup_script}' '{abs_project}'")

    # Patch toon.js with Proxy-based fallback on unknown expressions/outfits
    patch_toon_js_safety(PROJECT_DIR)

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

    total_frames = get_total_frames(phrases_json_str, voice_mp3_path)
    last_frame = max(30, total_frames - 1)

    # 4. Generate & verify syntactically valid story.js
    send_tg_message("🎨 3D/2D Toon സീനുകളും ഒബ്ജക്റ്റുകളും ഓട്ടോ-ക്യാമറ ഫ്രെയിമിംഗും തയ്യാറാക്കുന്നു...")
    story_js_code = generate_valid_story_js(story_text, phrases_json_str, total_frames)

    for target in [os.path.join(PROJECT_DIR, "story.js"), os.path.join(PROJECT_DIR, "web", "story.js")]:
        if os.path.exists(os.path.dirname(target)):
            with open(target, "w", encoding="utf-8") as f:
                f.write(story_js_code)

    # Verify patched toon.js is also valid syntax
    for toon_p in [os.path.join(PROJECT_DIR, "toon.js"), os.path.join(PROJECT_DIR, "web", "toon.js")]:
        if os.path.exists(toon_p) and not is_valid_js_file(toon_p):
            raise RuntimeError(f"Syntax error in {toon_p} after patching!")

    # 5. Generate music + SFX stems and mix at 50% (-6 dB)
    if os.path.exists(os.path.join(PROJECT_DIR, "audio.py")):
        run_cmd("python3 audio.py", cwd=PROJECT_DIR)
    if os.path.exists(os.path.join(PROJECT_DIR, "mix.py")) and os.path.exists(os.path.join(PROJECT_DIR, "music.wav")):
        run_cmd("python3 mix.py voice.mp3 music.wav sfx.wav", cwd=PROJECT_DIR)

    # 6. Render frames via Playwright + Chromium SwiftShader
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
