import os
import re
import sys
import time
import json
import shutil
import hashlib
import asyncio
import subprocess
import requests
import edge_tts

BOT_TOKEN = os.environ.get("CARTOON_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TG_BASE = "".join(["ht", "tps://", "api.telegram.org/bot", BOT_TOKEN])

RICKS_DIR = "cartoon_test/ricks-clips"
RICKS_CODE_DIR = "cartoon_test/ricks-clips/code"
SKILLS_DIR = "cartoon_test/claude-animation-skills-main"
PROJECT_DIR = "cartoon_test/active_2d_short"
OUTPUT_VIDEO = "cartoon_test/preview_output.mp4"
WORK_DIR = "cartoon_test/work"
CACHE_DIR = "cartoon_test/cache"

os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)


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
                        "temperature": 0.4,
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
                        if cand.get("finishReason") == "MAX_TOKENS":
                            continue
                        return cand["content"]["parts"][0]["text"]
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


def send_tg_photo(photo_path, caption_text=""):
    if not BOT_TOKEN or not CHAT_ID or not os.path.exists(photo_path):
        return
    with open(photo_path, "rb") as pf:
        requests.post(
            f"{TG_BASE}/sendPhoto",
            data={"chat_id": CHAT_ID, "caption": caption_text[:1000]},
            files={"photo": ("preview_stills.jpg", pf, "image/jpeg")},
            timeout=60
        )


def send_video_for_approval(video_path, caption_text):
    if not BOT_TOKEN or not CHAT_ID:
        return
    keyboard = {
        "inline_keyboard": [
            [{"text": "✅ Approve & Upload to YouTube", "callback_data": "approve_yt"}],
            [{"text": "✏️ Modify Story / Visuals", "callback_data": "modify_req"}],
            [{"text": "🎭 Change Animation Style", "callback_data": "open_style_menu"}]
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


def run_cmd(cmd, cwd=None):
    print(f"RUN [{cwd or '.'}]: {cmd}")
    res = subprocess.run(cmd, shell=True, cwd=cwd, text=True, capture_output=True)
    if res.stdout:
        print(res.stdout[-1500:])
    if res.returncode != 0:
        print("STDERR:", res.stderr[-2000:])
        raise RuntimeError(f"Command failed ({res.returncode}): {cmd}\n{res.stderr[-800:]}")
    return res.stdout


def get_audio_duration(audio_path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", audio_path],
        text=True
    ).strip()
    return max(3.0, float(out))


def story_hash(text):
    norm = re.sub(r"\s+", " ", text.strip())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


async def generate_sentence_audios(story_text, work_dir):
    """Caches ONLY the generated voiceover & timing so identical scripts don't re-generate audio."""
    h = story_hash(story_text)
    story_cache = os.path.join(CACHE_DIR, f"audio_{h}")
    cached_mp3 = os.path.join(story_cache, "voice_full.mp3")
    cached_json = os.path.join(story_cache, "timing.json")

    if os.path.exists(cached_mp3) and os.path.exists(cached_json):
        print(f"AUDIO CACHE HIT ({h}): Reusing saved voiceover & timing.")
        with open(cached_json, "r", encoding="utf-8") as f:
            meta = json.load(f)
        dest_mp3 = os.path.join(work_dir, "voice_full.mp3")
        shutil.copy(cached_mp3, dest_mp3)
        return dest_mp3, meta["scenes_timing"], meta["total_dur"], True

    raw_sentences = [s.strip() for s in re.split(r'(?<=[.!?।])\s+', story_text.strip()) if s.strip()]
    if not raw_sentences:
        raw_sentences = [story_text.strip()]

    scenes_timing = []
    concat_list_path = os.path.join(work_dir, "concat.txt")
    current_t = 0.0

    with open(concat_list_path, "w", encoding="utf-8") as cf:
        for i, sent in enumerate(raw_sentences):
            clean_sent = re.sub(r'["“”]', '', sent).strip()
            clip_path = os.path.join(work_dir, f"part_{i:02d}.mp3")
            comm = edge_tts.Communicate(clean_sent, "ml-IN-MidhunNeural", rate="+0%")
            await comm.save(clip_path)
            dur = get_audio_duration(clip_path)
            scenes_timing.append({
                "index": i,
                "text": sent,
                "start": round(current_t, 3),
                "end": round(current_t + dur, 3),
                "duration": round(dur, 3)
            })
            cf.write(f"file '{os.path.abspath(clip_path)}'\n")
            current_t += dur

    full_audio = os.path.join(work_dir, "voice_full.mp3")
    run_cmd(f'ffmpeg -y -f concat -safe 0 -i "{concat_list_path}" -c copy "{full_audio}"')

    os.makedirs(story_cache, exist_ok=True)
    shutil.copy(full_audio, cached_mp3)
    with open(cached_json, "w", encoding="utf-8") as f:
        json.dump({"scenes_timing": scenes_timing, "total_dur": round(current_t, 3)}, f, ensure_ascii=False)

    return full_audio, scenes_timing, round(current_t, 3), False


def parse_file_blocks(raw_text):
    files = {}
    pattern = re.compile(r"===FILE:\s*([a-zA-Z0-9_.-]+)===\s*\n(.*?)\n===END===", re.DOTALL)
    for m in pattern.finditer(raw_text):
        fname = m.group(1).strip()
        content = m.group(2).strip()
        content = re.sub(r"^```[a-zA-Z]*\n", "", content)
        content = re.sub(r"\n```$", "", content)
        files[fname] = content.strip()
    return files


# ==============================================================================
# ENGINE A: RICK'S CLIPS SKILL (100% Dynamic Story-Driven Generation)
# ==============================================================================
def ensure_r3f_jsx_types(ricks_code_dir):
    """Allow standard Three.js JSX elements inside set.tsx so tsc never complains about JSX.IntrinsicElements."""
    dts_path = os.path.join(ricks_code_dir, "src", "r3f_jsx.d.ts")
    with open(dts_path, "w", encoding="utf-8") as f:
        f.write("import * as React from 'react';\ndeclare global { namespace JSX { interface IntrinsicElements { [k: string]: any; } } }\nexport {};\n")


def wire_root_to_dynamic_video(ricks_code_dir, vid_dir, total_frames):
    """Point Root.tsx to src/videos/03_malayalam_short and sync exact durationInFrames."""
    root_tsx_path = os.path.join(ricks_code_dir, "src", "Root.tsx")
    root_code = open(root_tsx_path, "r", encoding="utf-8").read()

    # Replace any ./videos/01_example or ./videos/02_mritak import path with ./videos/03_malayalam_short
    root_code = re.sub(r"\./videos/[^/\"']+", "./videos/03_malayalam_short", root_code)
    root_code = re.sub(r"durationInFrames=\{[^}]+\}", f"durationInFrames={{{total_frames}}}", root_code)
    with open(root_tsx_path, "w", encoding="utf-8") as f:
        f.write(root_code)

    tl_path = os.path.join(vid_dir, "timeline.ts")
    if os.path.exists(tl_path):
        tl_code = open(tl_path, "r", encoding="utf-8").read()
        tl_code = re.sub(
            r"(export\s+const\s+(?:TOTAL_FRAMES|DURATION_IN_FRAMES|FRAMES)\s*=\s*)\d+",
            rf"\g<1>{total_frames}",
            tl_code
        )
        with open(tl_path, "w", encoding="utf-8") as f:
            f.write(tl_code)


def check_video_typescript_errors(ricks_code_dir):
    """Check TypeScript errors ONLY inside src/videos/03_malayalam_short/."""
    res = subprocess.run(["npx", "tsc", "--noEmit"], cwd=ricks_code_dir, capture_output=True, text=True)
    if res.returncode == 0:
        return ""
    combined = res.stdout + "\n" + res.stderr
    video_errs = []
    capture = False
    for line in combined.splitlines():
        if "src/videos/03_malayalam_short/" in line:
            capture = True
            video_errs.append(line)
        elif capture and (line.startswith(" ") or line.startswith("\t")):
            video_errs.append(line)
        else:
            capture = False
    return "\n".join(video_errs)[-2500:]


def load_ricks_skill_context(ricks_dir, ricks_code_dir):
    """Load SKILL.md, references, character/environment libraries, and working 02_mritak template."""
    ctx_parts = []

    skill_md = os.path.join(ricks_dir, "SKILL.md")
    if os.path.exists(skill_md):
        ctx_parts.append("=== ricks-clips/SKILL.md ===\n" + open(skill_md, "r", encoding="utf-8").read()[:4000])

    for ref_name in ["02_STORY_FORMULA.md", "03_CAMERA_GRAMMAR.md", "04_SHAPE_GUIDE.md", "10_STABILITY.md"]:
        rp = os.path.join(ricks_dir, "references", ref_name)
        if os.path.exists(rp):
            ctx_parts.append(f"=== references/{ref_name} ===\n" + open(rp, "r", encoding="utf-8").read()[:2500])

    for lib_rel in ["library/characters/CHARACTERS.md", "library/environments/ENVIRONMENTS.md"]:
        lp = os.path.join(ricks_dir, lib_rel)
        if os.path.exists(lp):
            ctx_parts.append(f"=== {lib_rel} ===\n" + open(lp, "r", encoding="utf-8").read()[:4000])

    # Load exact working code from 02_mritak + engine type definitions so Gemini knows every valid type & export
    code_rels = [
        "src/videos/02_mritak/timeline.ts",
        "src/videos/02_mritak/stage.ts",
        "src/videos/02_mritak/takes.ts",
        "src/videos/02_mritak/set.tsx",
        "src/videos/01_example/set.tsx",
        "src/engine/core/staging.ts",
        "src/engine/chars_full/charparts.ts",
        "src/engine/kits/india/indiaData.ts",
        "src/engine/kits/downtown/townData.ts"
    ]
    for rel in code_rels:
        cp = os.path.join(ricks_code_dir, rel)
        if os.path.exists(cp):
            ctx_parts.append(f"=== code/{rel} ===\n" + open(cp, "r", encoding="utf-8").read()[:5500])

    return "\n\n".join(ctx_parts)


async def build_ricks_clips_video(story_text, voice_full, scenes_timing, total_dur):
    if not os.path.exists(RICKS_CODE_DIR):
        raise RuntimeError(f"ricks-clips not extracted at {RICKS_CODE_DIR}.")

    if not os.path.exists(os.path.join(RICKS_CODE_DIR, "node_modules")):
        send_tg_message("📦 Rick's Clips Remotion പാക്കേജുകൾ ഇൻസ്റ്റാൾ ചെയ്യുന്നു...")
        run_cmd("npm install --no-audit --no-fund", cwd=RICKS_CODE_DIR)

    ensure_r3f_jsx_types(RICKS_CODE_DIR)

    # Create fresh video workspace copied from 02_mritak so look.ts, sfx.ts, solids.ts, ENGINE, tsconfig.json exist
    vid_dir = os.path.join(RICKS_CODE_DIR, "src", "videos", "03_malayalam_short")
    if os.path.exists(vid_dir):
        shutil.rmtree(vid_dir)
    shutil.copytree(os.path.join(RICKS_CODE_DIR, "src", "videos", "02_mritak"), vid_dir)

    public_dir = os.path.join(RICKS_CODE_DIR, "public")
    os.makedirs(public_dir, exist_ok=True)
    shutil.copy(voice_full, os.path.join(public_dir, "malayalam_voice.mp3"))

    total_frames = max(90, int(round(total_dur * 30)))
    skill_context = load_ricks_skill_context(RICKS_DIR, RICKS_CODE_DIR)

    base_prompt = f"""
You are executing the `ricks-clips` animation skill inside `code/src/videos/03_malayalam_short/`.
Read the `SKILL.md`, `references/`, `CHARACTERS.md`, `ENVIRONMENTS.md`, and the working `02_mritak` files below.
Your job is to dynamically write the 4 video files (`timeline.ts`, `stage.ts`, `takes.ts`, `set.tsx`) tailored 100% to the Malayalam story provided—whether the story is set in a classroom, ocean, sky, village, home, shop, or anywhere else!

### OUTPUT FORMAT (MANDATORY):
Output each of the 4 files wrapped in exact markers:
===FILE: timeline.ts===
// code
===END===

===FILE: stage.ts===
// code
===END===

===FILE: takes.ts===
// code
===END===

===FILE: set.tsx===
// code
===END===

### STRICT RULES (DO NOT BREAK):
1. **DYNAMIC STORY ADAPTATION (NO DEMO LEFTOVERS):**
   - Completely replace the `02_mritak` / `01_example` scene with the exact environment, characters, props, and actions described in the Malayalam story below!
   - Do NOT leave any English demo text (`"a test"`, `"watch him wave"`, etc.)—keep captions/phrases text empty (`""` or `[]`).
   - Span `0` to `{total_frames}` frames (`{total_dur}` seconds at 30 fps) matching the exact sentence timestamps in `SCENES_TIMING`.
2. **EXACT ENGINE TYPES (`tsc --noEmit` MUST PASS):**
   - Preserve the exact exported function/constant names and signatures from `02_mritak` (`timeline.ts`, `stage.ts`, `takes.ts`, `set.tsx`).
   - In `stage.ts`, use ONLY valid string literals defined in `staging.ts`, `charparts.ts`, `CHARACTERS.md`, and `02_mritak/stage.ts` for `Who`, `Expr`, `ActName`, and kit FX types!
   - Build any custom story props or environment geometry (e.g., classroom desk & water glass, ocean waves, sky clouds, trees, furniture) cleanly inside `set.tsx` using standard Three.js JSX (`<group>`, `<mesh>`, `<boxGeometry>`, `<cylinderGeometry>`, `<planeGeometry>`, `<sphereGeometry>`, `<meshStandardMaterial>`, `<meshPhysicalMaterial>`) alongside or instead of the built-in kits (`IndiaSet`, `DowntownStreet`, `GroceryStore`) as appropriate for the story!
   - In `takes.ts`, position cameras cleanly facing the characters and props with zero wall/object obstructions.

### MALAYALAM STORY & EXACT SENTENCE TIMINGS:
{json.dumps(scenes_timing, ensure_ascii=False, indent=2)}

### RICKS-CLIPS SKILL DOCS, LIBRARIES & WORKING TEMPLATE:
{skill_context}
"""
    send_tg_message("🎬 Rick's Clips സ്കിൽ ഉപയോഗിച്ച് കഥയ്ക്കനുസരിച്ചുള്ള സീനുകളും ക്യാരക്ടറുകളും ബാക്ക്ഗ്രൗണ്ടും നിർമ്മിക്കുന്നു...")

    current_prompt = base_prompt
    for attempt in range(3):
        raw = call_gemini_text(current_prompt, expect_json=False)
        files_map = parse_file_blocks(raw)

        for fname in ["timeline.ts", "stage.ts", "takes.ts", "set.tsx"]:
            if fname in files_map and len(files_map[fname]) > 20:
                with open(os.path.join(vid_dir, fname), "w", encoding="utf-8") as f:
                    f.write(files_map[fname])

        wire_root_to_dynamic_video(RICKS_CODE_DIR, vid_dir, total_frames)
        ts_err = check_video_typescript_errors(RICKS_CODE_DIR)
        if not ts_err and len(files_map) >= 3:
            print(f"Rick's Clips TypeScript check passed cleanly on attempt {attempt + 1}!")
            break

        print(f"Attempt {attempt + 1} TypeScript errors:\n{ts_err}")
        if attempt == 2:
            raise RuntimeError(f"Rick's Clips compilation failed after 3 attempts:\n{ts_err[:900]}")

        current_prompt = (
            f"{base_prompt}\n\n"
            f"### PREVIOUS ATTEMPT HAD TYPESCRIPT ERRORS IN `03_malayalam_short` — FIX ALL OF THESE:\n{ts_err}\n"
            "Return all 4 files using ===FILE: name=== ... ===END=== markers."
        )

    root_tsx_path = os.path.join(RICKS_CODE_DIR, "src", "Root.tsx")
    comp_match = re.search(r'id=["\']([^"\']+)["\']', open(root_tsx_path, encoding="utf-8").read())
    comp_id = comp_match.group(1) if comp_match else "Video"

    # Send 3 quick preview stills in ~15s so you immediately see the generated scene before full video render completes
    stills_dir = os.path.join(WORK_DIR, "stills")
    os.makedirs(stills_dir, exist_ok=True)
    still_paths = []
    for idx, f_num in enumerate([5, total_frames // 2, max(10, total_frames - 10)]):
        sp = os.path.abspath(os.path.join(stills_dir, f"s{idx}.jpg"))
        try:
            run_cmd(
                f'npx remotion still src/index.ts "{comp_id}" "{sp}" --frame={f_num} --gl=swangle --scale=0.5',
                cwd=RICKS_CODE_DIR
            )
            if os.path.exists(sp):
                still_paths.append(sp)
        except Exception as e:
            print("Still preview skipped:", e)

    if len(still_paths) == 3:
        grid_jpg = os.path.abspath(os.path.join(stills_dir, "stills_grid.jpg"))
        run_cmd(
            f'ffmpeg -y -i "{still_paths[0]}" -i "{still_paths[1]}" -i "{still_paths[2]}" '
            f'-filter_complex "hstack=inputs=3" "{grid_jpg}"'
        )
        send_tg_photo(grid_jpg, "📸 സീൻ പ്രിവ്യൂ സ്റ്റിൽസ് തയ്യാറായി! ഫുൾ വീഡിയോ റെൻഡർ തുടങ്ങുന്നു...")

    raw_video = os.path.join(RICKS_CODE_DIR, "out_ricks_silent.mp4")
    if os.path.exists(raw_video):
        os.remove(raw_video)

    send_tg_message(f"🎥 Rick's Clips എഞ്ചിനിൽ {total_frames} ഫ്രെയിമുകൾ റെൻഡർ ചെയ്യുന്നു (~8-12 മിനിറ്റ്)...")
    run_cmd(
        f'npx remotion render src/index.ts "{comp_id}" "{os.path.abspath(raw_video)}" '
        f'--gl=swangle --scale=0.67 --concurrency=4',
        cwd=RICKS_CODE_DIR
    )

    run_cmd(
        f'ffmpeg -y -i "{raw_video}" -i "{voice_full}" '
        f'-filter:v "scale=1080:1920:flags=lanczos" '
        f'-map 0:v:0 -map 1:a:0 -c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 192k -shortest "{OUTPUT_VIDEO}"'
    )

    send_video_for_approval(
        OUTPUT_VIDEO,
        "🎬 Rick's Clips പ്രിവ്യൂ വീഡിയോ തയ്യാറായി!\n\nYouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യാൻ 'Approve' അമർത്തുക."
    )
    return OUTPUT_VIDEO


# ==============================================================================
# ENGINE B: 2D CANVAS ENGINE (Fallback / Alternative Styles)
# ==============================================================================
def extract_json_obj(raw_text):
    m = re.search(r"```(?:json)?\s*\n(.*?)```", raw_text, re.DOTALL)
    txt = m.group(1).strip() if m else raw_text.strip()
    return json.loads(txt, strict=False)


def plan_scenes_json(story_text, scenes_timing, style):
    prompt = f"""
You are a Malayalam 2D Animation Director.
Convert each timed sentence into a visual scene plan matching the exact setting, characters, and actions of the story.
Return ONLY valid JSON with a `"scenes"` array matching `SCENES_TIMING`.

### OPTIONS:
- `setting`: `"kerala_village"` | `"classroom"` | `"tea_shop"` | `"wedding_stage"` | `"home_interior"` | `"rainy_evening"` | `"ocean_beach"` | `"sky_clouds"`
- `shot_type`: `"wide_scene"` | `"two_shot_closeup"` | `"reaction_closeup"` | `"hands_insert"`
- `camera_motion`: `"push_in"` | `"pull_out"` | `"pan_right"` | `"gentle_float"`
- `hero_role`: `"young_man"` | `"elder_man"` | `"woman_saree"` | `"teacher_woman"` | `"school_boy"` | `"groom"`
- `hero_pose`: `"talking_gesture"` | `"holding_prop"` | `"thinking_chin"` | `"happy_wave"` | `"worried_hands"`
- `hero_expr`: `"happy"` | `"worried"` | `"surprised"` | `"serious"` | `"laughing"`
- `hero_speaking`: `true` or `false`
- `prop_in_hand`: `"none"` | `"tea_glass"` | `"water_glass"` | `"money_notes"` | `"phone"` | `"book"` | `"mango"` | `"umbrella"` | `"letter_paper"`
- `secondary_role`: `"none"` | `"elder_man"` | `"woman_saree"` | `"young_man"` | `"school_boy"`
- `secondary_expr`: `"happy"` | `"worried"` | `"surprised"` | `"serious"`
- `secondary_speaking`: `true` or `false`
- `symbol_badge`: `""` | `"?"` | `"!"` | `"₹"` | `"100g"`

### INPUT TIMED SENTENCES:
{json.dumps(scenes_timing, ensure_ascii=False, indent=2)}
"""
    raw = call_gemini_text(prompt, expect_json=True)
    parsed = extract_json_obj(raw)
    scenes = parsed.get("scenes", [])
    if not scenes:
        raise RuntimeError("Gemini returned empty scenes JSON")
    for i, sc in enumerate(scenes):
        if i < len(scenes_timing):
            sc["start"] = scenes_timing[i]["start"]
            sc["end"] = scenes_timing[i]["end"]
    return scenes


def build_kerala_puppet_html(scenes_data, total_duration, style="kerala-puppet"):
    scenes_json = json.dumps(scenes_data, ensure_ascii=False)
    safe_style = style or "kerala-puppet"
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #1e293b; }}
  canvas {{ position: fixed; top: 0; left: 0; width: 1080px; height: 1920px; display: block; }}
</style>
</head>
<body><canvas id="c" width="1080" height="1920"></canvas>
<script>
const SCENES = {scenes_json};
const TOTAL_DUR = {total_duration};
const STYLE = "{safe_style}";
const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');
function lerp(a, b, t) {{ return a + (b - a) * t; }}
function clamp(v, a, b) {{ return Math.max(a, Math.min(b, v)); }}

function drawBackground(setting, t) {{
  if (setting === 'ocean_beach') {{
    const g = ctx.createLinearGradient(0, 0, 0, 1250);
    g.addColorStop(0, '#0284c7'); g.addColorStop(1, '#bae6fd');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1250);
    ctx.fillStyle = '#0369a1'; ctx.fillRect(0, 1200, 1080, 360);
    ctx.fillStyle = '#fde68a'; ctx.fillRect(0, 1520, 1080, 400);
  }} else if (setting === 'sky_clouds') {{
    const g = ctx.createLinearGradient(0, 0, 0, 1920);
    g.addColorStop(0, '#38bdf8'); g.addColorStop(1, '#e0f2fe');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1920);
  }} else if (setting === 'classroom') {{
    ctx.fillStyle = '#fef3c7'; ctx.fillRect(0, 0, 1080, 1530);
    ctx.fillStyle = '#9a3412'; ctx.fillRect(0, 1530, 1080, 390);
    ctx.fillStyle = '#14532d'; ctx.beginPath(); ctx.roundRect(190, 320, 700, 420, 16); ctx.fill();
  }} else {{
    const g = ctx.createLinearGradient(0, 0, 0, 1530);
    g.addColorStop(0, '#38bdf8'); g.addColorStop(1, '#fef9c3');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1530);
    ctx.fillStyle = '#22c55e'; ctx.fillRect(0, 1510, 1080, 410);
  }}
}}

window.renderFrame = function(frameIndex) {{
  const t = frameIndex / 30;
  let sc = SCENES[0] || {{ start: 0, end: TOTAL_DUR, setting: 'kerala_village' }};
  for (let i = 0; i < SCENES.length; i++) {{
    if (t >= SCENES[i].start && t <= SCENES[i].end + 0.05) {{ sc = SCENES[i]; break; }}
  }}
  drawBackground(sc.setting, t);
}};
window.ready = true;
</script></body></html>"""


def build_render_script(project_dir):
    global_nm = subprocess.check_output(["npm", "root", "-g"], text=True).strip()
    local_nm = os.path.join(project_dir, "node_modules")
    if not os.path.exists(local_nm):
        os.symlink(global_nm, local_nm)

    render_mjs = """
import { chromium } from 'playwright';
import http from 'http';
import fs from 'fs';
import path from 'path';

const totalFrames = parseInt(process.argv[2] || '300', 10);
const framesDir = path.resolve('frames');
fs.mkdirSync(framesDir, { recursive: true });

const server = http.createServer((req, res) => {
  const filePath = path.resolve('index.html');
  res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
  fs.createReadStream(filePath).pipe(res);
});

await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
const port = server.address().port;

const browser = await chromium.launch({ headless: true, args: ['--no-sandbox', '--disable-dev-shm-usage'] });
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'networkidle' });
await page.waitForFunction(() => window.ready === true && typeof window.renderFrame === 'function', { timeout: 15000 });

for (let f = 0; f < totalFrames; f++) {
  await page.evaluate((idx) => window.renderFrame(idx), f);
  await page.screenshot({ path: path.join(framesDir, `f${String(f).padStart(4, '0')}.jpg`), type: 'jpeg', quality: 92 });
}

await browser.close();
server.close();
"""
    with open(os.path.join(project_dir, "render_2d.mjs"), "w", encoding="utf-8") as f:
        f.write(render_mjs.strip())


async def build_video_from_story(story_text, custom_audio_path=None, style="ricks-clips", test_mode=False):
    if story_text.lower().startswith("fresh:"):
        story_text = story_text.split(":", 1)[1].strip()

    if os.path.exists(PROJECT_DIR):
        shutil.rmtree(PROJECT_DIR)
    os.makedirs(PROJECT_DIR, exist_ok=True)

    if custom_audio_path and os.path.exists(custom_audio_path):
        voice_full = os.path.join(PROJECT_DIR, "voice_full.mp3")
        shutil.copy(custom_audio_path, voice_full)
        total_dur = get_audio_duration(voice_full)
        scenes_timing = [{"index": 0, "text": story_text, "start": 0.0, "end": total_dur, "duration": total_dur}]
    else:
        voice_full, scenes_timing, total_dur, was_cached = await generate_sentence_audios(story_text, PROJECT_DIR)
        if was_cached:
            send_tg_message("⚡ സേവ് ചെയ്ത പഴയ മലയാളം ഓഡിയോ ഉപയോഗിക്കുന്നു...")
        else:
            send_tg_message(f"🎙️ Edge-TTS വഴി മലയാളം ഓഡിയോ തയ്യാറാക്കി (Style: {style})...")

    if style == "ricks-clips":
        return await build_ricks_clips_video(story_text, voice_full, scenes_timing, total_dur)

    total_frames = max(60, int(round(total_dur * 30)))
    scenes_data = plan_scenes_json(story_text, scenes_timing, style)
    html_code = build_kerala_puppet_html(scenes_data, total_dur, style=style)
    with open(os.path.join(PROJECT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_code)

    build_render_script(PROJECT_DIR)
    run_cmd(f"node render_2d.mjs {total_frames}", cwd=PROJECT_DIR)
    run_cmd(
        f'ffmpeg -y -framerate 30 -i "{PROJECT_DIR}/frames/f%04d.jpg" -i "{voice_full}" '
        f'-c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 192k -shortest "{OUTPUT_VIDEO}"'
    )
    send_video_for_approval(OUTPUT_VIDEO, f"🎬 2D പ്രിവ്യൂ ({style}) തയ്യാറായി!")
    return OUTPUT_VIDEO
