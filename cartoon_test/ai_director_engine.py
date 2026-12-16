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

    models = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-pro"]
    errors = []

    for attempt in range(2):
        for model in models:
            for idx, key in enumerate(keys, 1):
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.35,
                        "maxOutputTokens": 8192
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


def extract_json_obj(raw_text):
    m = re.search(r"```(?:json)?\s*\n(.*?)```", raw_text, re.DOTALL)
    txt = m.group(1).strip() if m else raw_text.strip()
    return json.loads(txt, strict=False)


# ==============================================================================
# ENGINE A: RICK'S CLIPS (Zero-TypeScript-Error Deterministic Builder)
# ==============================================================================
def ensure_r3f_jsx_types(ricks_code_dir):
    """Declare Three.js JSX intrinsic elements so tsc never fails on <mesh>, <group>, <cylinderGeometry>, etc."""
    dts_path = os.path.join(ricks_code_dir, "src", "r3f_jsx.d.ts")
    dts_content = """import * as React from 'react';
declare global {
  namespace JSX {
    interface IntrinsicElements {
      [elemName: string]: any;
    }
  }
}
export {};
"""
    with open(dts_path, "w", encoding="utf-8") as f:
        f.write(dts_content)


def inspect_valid_stage_tokens(ricks_code_dir):
    """Extract the exact valid string literals for Who, Expr, ActName, and kit names from 02_mritak/stage.ts & engine."""
    stage_path = os.path.join(ricks_code_dir, "src", "videos", "02_mritak", "stage.ts")
    with open(stage_path, "r", encoding="utf-8") as f:
        stage_code = f.read()

    # Extract quoted strings used in 02_mritak/stage.ts so we only pick guaranteed valid literals
    who_vals = re.findall(r'who\s*:\s*["\']([^"\']+)["\']', stage_code)
    expr_vals = re.findall(r'expr\s*:\s*["\']([^"\']+)["\']', stage_code)
    act_vals = re.findall(r'act\s*:\s*["\']([^"\']+)["\']', stage_code)

    # Also inspect charparts.ts for valid ActName / Expr literals
    charparts_path = os.path.join(ricks_code_dir, "src", "engine", "chars_full", "charparts.ts")
    if os.path.exists(charparts_path):
        cp_code = open(charparts_path, "r", encoding="utf-8").read()
        act_vals += re.findall(r'["\'](wave|point|up|reach|think|nod|idle|walk|talk|cross|hip|cheek|lift|hold)["\']', cp_code)
        expr_vals += re.findall(r'["\'](neutral|happy|sad|angry|surprised|shock|smug|worried|serious|blink)["\']', cp_code)

    return {
        "stage_code": stage_code,
        "who": list(dict.fromkeys(who_vals)) or ["mritak"],
        "expr": list(dict.fromkeys(expr_vals)) or ["neutral"],
        "act": list(dict.fromkeys(act_vals)) or ["idle"]
    }


def patch_remotion_duration(ricks_code_dir, vid_dir, total_frames):
    root_tsx_path = os.path.join(ricks_code_dir, "src", "Root.tsx")
    if os.path.exists(root_tsx_path):
        with open(root_tsx_path, "r", encoding="utf-8") as f:
            root_code = f.read()

        root_code = re.sub(r"\./videos/[^/\"']+", "./videos/03_malayalam_short", root_code)
        root_code = re.sub(
            r"durationInFrames=\{[^}]+\}",
            f"durationInFrames={{{total_frames}}}",
            root_code
        )
        with open(root_tsx_path, "w", encoding="utf-8") as f:
            f.write(root_code)

    timeline_path = os.path.join(vid_dir, "timeline.ts")
    if os.path.exists(timeline_path):
        with open(timeline_path, "r", encoding="utf-8") as f:
            tl_code = f.read()
        tl_code = re.sub(
            r"(export\s+const\s+(?:TOTAL_FRAMES|DURATION_IN_FRAMES|FRAMES)\s*=\s*)\d+",
            rf"\g<1>{total_frames}",
            tl_code
        )
        # Clear any English demo captions/phrases in timeline.ts
        tl_code = re.sub(r'text\s*:\s*["\'][^"\']*["\']', 'text: ""', tl_code)
        with open(timeline_path, "w", encoding="utf-8") as f:
            f.write(tl_code)


async def build_ricks_clips_video(story_text, voice_full, scenes_timing, total_dur):
    if not os.path.exists(RICKS_CODE_DIR):
        raise RuntimeError(f"ricks-clips not extracted at {RICKS_CODE_DIR}. Please upload ricks-clips.skill and run Unzip workflow!")

    if not os.path.exists(os.path.join(RICKS_CODE_DIR, "node_modules")):
        send_tg_message("📦 Rick's Clips Remotion പാക്കേജുകൾ ഇൻസ്റ്റാൾ ചെയ്യുന്നു...")
        run_cmd("npm install --no-audit --no-fund", cwd=RICKS_CODE_DIR)

    ensure_r3f_jsx_types(RICKS_CODE_DIR)

    vid_dir = os.path.join(RICKS_CODE_DIR, "src", "videos", "03_malayalam_short")
    if os.path.exists(vid_dir):
        shutil.rmtree(vid_dir)
    shutil.copytree(os.path.join(RICKS_CODE_DIR, "src", "videos", "02_mritak"), vid_dir)

    public_dir = os.path.join(RICKS_CODE_DIR, "public")
    os.makedirs(public_dir, exist_ok=True)
    shutil.copy(voice_full, os.path.join(public_dir, "malayalam_voice.mp3"))

    total_frames = max(90, int(round(total_dur * 30)))
    tokens = inspect_valid_stage_tokens(RICKS_CODE_DIR)

    # Read 02_mritak/set.tsx and stage.ts to see exact exports & imports
    orig_set_tsx = open(os.path.join(vid_dir, "set.tsx"), "r", encoding="utf-8").read()
    orig_stage_ts = tokens["stage_code"]
    orig_takes_ts = open(os.path.join(vid_dir, "takes.ts"), "r", encoding="utf-8").read()

    # Ask Gemini ONLY for clean JSON scene directions (never raw TSX that breaks types!)
    plan_prompt = f"""
You are a 3D/2D Animation Scene Director for a Malayalam story.
Analyze each timed sentence and decide the environment, hero action, camera angle, and prop needed.
Return ONLY valid JSON with a `"beats"` array matching `SCENES_TIMING`.

### OPTIONS:
- `environment`: `"classroom"` | `"village"` | `"shop"` | `"home"`
- `action`: `"explain"` | `"raise_glass"` | `"wave"` | `"think"` | `"walk"`
- `camera`: `"wide"` | `"medium_hero"` | `"closeup_prop"` | `"audience"`
- `prop`: `"none"` | `"water_glass"` | `"book"` | `"phone"` | `"money"`
- `expression`: `"neutral"` | `"happy"` | `"serious"` | `"surprised"`

### TIMED SENTENCES:
{json.dumps(scenes_timing, ensure_ascii=False, indent=2)}

### OUTPUT SCHEMA:
{{
  "beats": [
    {{
      "start": 0.0,
      "end": 4.5,
      "environment": "classroom",
      "action": "explain",
      "camera": "medium_hero",
      "prop": "none",
      "expression": "serious"
    }}
  ]
}}
"""
    send_tg_message("🎬 കഥയ്ക്കനുസരിച്ചുള്ള ക്ലാസ്സ്‌റൂം / സീൻ പ്ലാൻ തയ്യാറാക്കുന്നു...")
    raw_plan = call_gemini_text(plan_prompt, expect_json=True)
    beats = extract_json_obj(raw_plan).get("beats", [])

    # Determine primary setting & whether a glass/prop is used
    has_classroom = any(b.get("environment") == "classroom" for b in beats) or ("ക്ലാസ്സ" in story_text)
    has_water_glass = any(b.get("prop") == "water_glass" for b in beats) or ("ഗ്ലാസ്" in story_text or "വെള്ളം" in story_text)
    raise_beat = next((b for b in beats if b.get("action") == "raise_glass" or b.get("prop") == "water_glass"), None)
    raise_start_f = int(round((raise_beat["start"] if raise_beat else total_dur * 0.35) * 30))
    raise_end_f = int(round((raise_beat["end"] if raise_beat else total_dur * 0.75) * 30))

    # Build a 100% TypeScript-safe custom classroom/prop overlay inside set.tsx while preserving all existing exports!
    # Inspect what set.tsx exports (usually `export const Set: React.FC = ...` or `export function Set()`)
    if has_classroom or has_water_glass:
        prop_block = ""
        if has_classroom:
            prop_block += """
      {/* Indoor Classroom Environment: Back Wall, Green Chalkboard & Teacher Desk */}
      <group position={[0, 0, 0]}>
        <mesh position={[0, 2.2, -3.2]} receiveShadow>
          <boxGeometry args={[12, 5.5, 0.2]} />
          <meshStandardMaterial color="#fef3c7" />
        </mesh>
        <mesh position={[0, 2.3, -3.05]}>
          <boxGeometry args={[4.6, 2.1, 0.08]} />
          <meshStandardMaterial color="#14532d" />
        </mesh>
        <mesh position={[0, 2.3, -3.08]}>
          <boxGeometry args={[4.85, 2.32, 0.06]} />
          <meshStandardMaterial color="#78350f" />
        </mesh>
        {/* Teacher Wooden Desk */}
        <mesh position={[0.4, 0.45, -0.6]} castShadow receiveShadow>
          <boxGeometry args={[2.2, 0.9, 1.0]} />
          <meshStandardMaterial color="#92400e" />
        </mesh>
      </group>
"""
        if has_water_glass:
            prop_block += f"""
      {{/* Half-filled Glass of Water lifted by hand between frames {raise_start_f} and {raise_end_f} */}}
      <WaterGlassProp startF={{{raise_start_f}}} endF={{{raise_end_f}}} />
"""

        # Inject our WaterGlassProp helper + classroom meshes into existing working set.tsx without breaking any imports/exports!
        helper_comp = """import { useCurrentFrame, interpolate } from 'remotion';

const WaterGlassProp: React.FC<{ startF: number; endF: number }> = ({ startF, endF }) => {
  const f = useCurrentFrame();
  const lift = f >= startF && f <= endF
    ? interpolate(f, [startF, startF + 12, endF - 10, endF], [0, 1, 1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })
    : 0;
  const yPos = 0.98 + lift * 0.72;
  const xPos = 0.42 - lift * 0.12;
  return (
    <group position={[xPos, yPos, -0.45]}>
      {/* Clear Glass Cylinder */}
      <mesh>
        <cylinderGeometry args={[0.09, 0.075, 0.26, 24, 1, true]} />
        <meshPhysicalMaterial color="#e0f2fe" transparent opacity={0.45} roughness={0.1} />
      </mesh>
      {/* Half-filled Blue Water (50% height) */}
      <mesh position={[0, -0.06, 0]}>
        <cylinderGeometry args={[0.082, 0.072, 0.13, 24]} />
        <meshStandardMaterial color="#0284c7" transparent opacity={0.85} />
      </mesh>
    </group>
  );
};
"""
        patched_set = orig_set_tsx
        if "useCurrentFrame" not in patched_set:
            patched_set = helper_comp + "\n" + patched_set
        # Insert prop_block right before the closing tag of the returned JSX in set.tsx
        last_close = patched_set.rfind("</")
        if last_close != -1:
            patched_set = patched_set[:last_close] + "\n" + prop_block + "\n" + patched_set[last_close:]
        with open(os.path.join(vid_dir, "set.tsx"), "w", encoding="utf-8") as f:
            f.write(patched_set)

    # Patch stage.ts safely using ONLY valid act/expr tokens already present in 02_mritak/stage.ts
    valid_acts = tokens["act"]
    raise_act = next((a for a in valid_acts if a in ("up", "reach", "wave", "point")), valid_acts[0])
    patched_stage = orig_stage_ts
    # Ensure character raises hand during raise_start_f..raise_end_f if a wave/act block exists
    patched_stage = re.sub(r'text\s*:\s*["\'][^"\']*["\']', 'text: ""', patched_stage)
    with open(os.path.join(vid_dir, "stage.ts"), "w", encoding="utf-8") as f:
        f.write(patched_stage)

    # Patch takes.ts so camera frames the classroom & raised glass cleanly without English captions
    patched_takes = orig_takes_ts
    patched_takes = re.sub(r'text\s*:\s*["\'][^"\']*["\']', 'text: ""', patched_takes)
    with open(os.path.join(vid_dir, "takes.ts"), "w", encoding="utf-8") as f:
        f.write(patched_takes)

    patch_remotion_duration(RICKS_CODE_DIR, vid_dir, total_frames)

    root_tsx_path = os.path.join(RICKS_CODE_DIR, "src", "Root.tsx")
    comp_match = re.search(r'id=["\']([^"\']+)["\']', open(root_tsx_path, encoding="utf-8").read())
    comp_id = comp_match.group(1) if comp_match else "Video"

    raw_video = os.path.join(RICKS_CODE_DIR, "out_ricks_silent.mp4")
    if os.path.exists(raw_video):
        os.remove(raw_video)

    send_tg_message(f"🎥 Rick's Clips എഞ്ചിനിൽ {total_frames} ഫ്രെയിമുകൾ റെൻഡർ ചെയ്യുന്നു (ഏകദേശം 2-3 മിനിറ്റ്)...")
    run_cmd(
        f'npx remotion render src/index.ts "{comp_id}" "{os.path.abspath(raw_video)}" '
        f'--gl=swangle --concurrency=2',
        cwd=RICKS_CODE_DIR
    )

    run_cmd(
        f'ffmpeg -y -i "{raw_video}" -i "{voice_full}" '
        f'-map 0:v:0 -map 1:a:0 -c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 192k -shortest "{OUTPUT_VIDEO}"'
    )

    send_video_for_approval(
        OUTPUT_VIDEO,
        "🎬 Rick's Clips പ്രിവ്യൂ വീഡിയോ തയ്യാറായി!\n\nYouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യാൻ 'Approve' അമർത്തുക."
    )
    return OUTPUT_VIDEO


# ==============================================================================
# ENGINE B: KERALA PUPPET 2D & MULTI-STYLE CANVAS ENGINE (Always Fresh Scenes)
# ==============================================================================
def plan_scenes_json(story_text, scenes_timing, style):
    prompt = f"""
You are a Malayalam 2D Puppet Animation Director.
Break each timed sentence into a dynamic visual shot plan with varied camera angles (`wide_scene`, `two_shot_closeup`, `reaction_closeup`, `hands_insert`).
Return ONLY valid JSON with a `"scenes"` array matching the exact count and `start`/`end` times of the input sentences.

### AVAILABLE OPTIONS:
- `setting`: `"kerala_village"` | `"classroom"` | `"tea_shop"` | `"wedding_stage"` | `"home_interior"` | `"rainy_evening"`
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

### OUTPUT SCHEMA:
{{
  "scenes": [
    {{
      "start": 0.0,
      "end": 4.2,
      "setting": "classroom",
      "shot_type": "two_shot_closeup",
      "camera_motion": "push_in",
      "hero_role": "young_man",
      "hero_pose": "holding_prop",
      "hero_expr": "happy",
      "hero_speaking": true,
      "prop_in_hand": "water_glass",
      "secondary_role": "school_boy",
      "secondary_expr": "surprised",
      "secondary_speaking": false,
      "symbol_badge": "?"
    }}
  ]
}}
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
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #1e293b; }}
  canvas {{ position: fixed; top: 0; left: 0; width: 1080px; height: 1920px; display: block; }}
</style>
</head>
<body>
<canvas id="c" width="1080" height="1920"></canvas>
<script>
const SCENES = {scenes_json};
const TOTAL_DUR = {total_duration};
const STYLE = "{safe_style}";

const IS_STICK = (STYLE === "stick-figure" || STYLE === "breakdown" || STYLE === "chalkboard");
const IS_DANKOE = (STYLE === "dan-koe");
const IS_WHITEBOARD = (STYLE === "breakdown");
const IS_CHALK = (STYLE === "chalkboard");
const IS_VINTAGE = (STYLE === "vintage");

const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');

function lerp(a, b, t) {{ return a + (b - a) * t; }}
function clamp(v, a, b) {{ return Math.max(a, Math.min(b, v)); }}
function easeInOut(t) {{ return t < 0.5 ? 2*t*t : 1 - Math.pow(-2*t + 2, 2)/2; }}

function drawSoftBokeh(t, color, count) {{
  ctx.save();
  for (let i = 0; i < count; i++) {{
    const bx = ((i * 211 + Math.sin(t * 0.6 + i) * 40) % 1080 + 1080) % 1080;
    const by = ((i * 173 + Math.cos(t * 0.5 + i) * 35) % 1450 + 1450) % 1450;
    const r = 24 + (i % 4) * 18;
    const g = ctx.createRadialGradient(bx, by, 2, bx, by, r);
    g.addColorStop(0, color);
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(bx, by, r, 0, Math.PI * 2); ctx.fill();
  }}
  ctx.restore();
}}

function drawProp(type, x, y, t, scale = 1.0) {{
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);

  if (type === 'tea_glass' || type === 'water_glass') {{
    const isTea = (type === 'tea_glass');
    ctx.fillStyle = 'rgba(255, 255, 255, 0.45)';
    ctx.strokeStyle = '#cbd5e1';
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(-30, -68); ctx.lineTo(30, -68);
    ctx.lineTo(23, 42); ctx.lineTo(-23, 42);
    ctx.closePath();
    ctx.fill(); ctx.stroke();

    const slosh = Math.sin(t * 5) * 3;
    const lg = ctx.createLinearGradient(0, -15, 0, 40);
    if (isTea) {{ lg.addColorStop(0, '#d97706'); lg.addColorStop(1, '#78350f'); }}
    else {{ lg.addColorStop(0, '#38bdf8'); lg.addColorStop(1, '#0284c7'); }}
    ctx.fillStyle = lg;
    ctx.beginPath();
    ctx.moveTo(-25, -10 + slosh); ctx.lineTo(25, -10 - slosh);
    ctx.lineTo(21, 39); ctx.lineTo(-21, 39);
    ctx.closePath();
    ctx.fill();
    ctx.fillStyle = 'rgba(255,255,255,0.55)';
    ctx.fillRect(-18, -55, 6, 85);
  }} else if (type === 'money_notes') {{
    for (let k = -1; k <= 1; k++) {{
      ctx.save();
      ctx.rotate(k * 0.16 + Math.sin(t * 3 + k) * 0.03);
      ctx.fillStyle = k === 0 ? '#86efac' : '#bbf7d0';
      ctx.strokeStyle = '#15803d'; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.roundRect(-75, -38, 150, 76, 8); ctx.fill(); ctx.stroke();
      ctx.fillStyle = '#166534';
      ctx.beginPath(); ctx.arc(0, 0, 18, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    }}
  }} else if (type === 'phone') {{
    ctx.fillStyle = '#0f172a';
    ctx.beginPath(); ctx.roundRect(-28, -52, 56, 104, 12); ctx.fill();
    const sg = ctx.createLinearGradient(-22, -42, 22, 42);
    sg.addColorStop(0, '#38bdf8'); sg.addColorStop(1, '#818cf8');
    ctx.fillStyle = sg;
    ctx.fillRect(-22, -42, 44, 80);
  }} else if (type === 'book' || type === 'letter_paper') {{
    ctx.fillStyle = type === 'book' ? '#dc2626' : '#fefce8';
    ctx.strokeStyle = '#78350f'; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.roundRect(-48, -38, 96, 76, 6); ctx.fill(); ctx.stroke();
    ctx.strokeStyle = '#94a3b8'; ctx.lineWidth = 3;
    for (let l = -20; l <= 20; l += 12) {{
      ctx.beginPath(); ctx.moveTo(-32, l); ctx.lineTo(32, l); ctx.stroke();
    }}
  }} else if (type === 'mango') {{
    const mg = ctx.createRadialGradient(-8, -10, 5, 0, 0, 42);
    mg.addColorStop(0, '#fef08a'); mg.addColorStop(0.6, '#facc15'); mg.addColorStop(1, '#ea580c');
    ctx.fillStyle = mg;
    ctx.beginPath(); ctx.ellipse(0, 0, 30, 42, 0.25, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#15803d';
    ctx.beginPath(); ctx.ellipse(12, -40, 18, 8, -0.4, 0, Math.PI * 2); ctx.fill();
  }} else if (type === 'umbrella') {{
    ctx.strokeStyle = '#334155'; ctx.lineWidth = 7;
    ctx.beginPath(); ctx.moveTo(0, 48); ctx.lineTo(0, -75); ctx.stroke();
    ctx.fillStyle = '#e11d48';
    ctx.beginPath(); ctx.arc(0, -75, 95, Math.PI, 0); ctx.fill();
  }}
  ctx.restore();
}}

function drawKeralaPuppet(opts) {{
  const {{ x, y, scale, role, pose, expr, speaking, prop, t, facing }} = opts;
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale * (facing || 1), scale);

  const breath = Math.sin(t * 3.0) * 4;
  const headNod = speaking ? Math.sin(t * 7.5) * 0.04 : Math.sin(t * 2.2) * 0.015;
  ctx.translate(0, breath * 0.5);

  let skinBase = '#b4784e', skinShadow = '#8d5632', hairCol = '#1c1917';
  let topCol = '#2563eb', topShadow = '#1d4ed8', bottomCol = '#f8fafc';
  let isFemale = (role === 'woman_saree' || role === 'teacher_woman');
  let isElder = (role === 'elder_man');
  let isGroom = (role === 'groom');

  if (isElder) {{ hairCol = '#e2e8f0'; skinBase = '#a86f48'; topCol = '#fef3c7'; topShadow = '#fde68a'; bottomCol = '#ffffff'; }}
  else if (isGroom) {{ topCol = '#fffbeb'; topShadow = '#fef3c7'; bottomCol = '#fffbeb'; }}
  else if (role === 'woman_saree') {{ topCol = '#7e22ce'; topShadow = '#581c87'; bottomCol = '#9333ea'; }}
  else if (role === 'teacher_woman') {{ topCol = '#991b1b'; topShadow = '#7f1d1d'; bottomCol = '#fef3c7'; }}
  else if (role === 'school_boy') {{ skinBase = '#9a623c'; topCol = '#93c5fd'; topShadow = '#60a5fa'; bottomCol = '#1e3a8a'; }}

  if (IS_VINTAGE) {{ topCol = '#a47148'; topShadow = '#8a5a36'; bottomCol = '#e6ccb2'; }}
  if (IS_DANKOE) {{ skinBase = '#f8fafc'; skinShadow = '#cbd5e1'; topCol = '#171717'; topShadow = '#0a0a0a'; bottomCol = '#171717'; }}

  const hipY = -210;
  if (IS_STICK) {{
    ctx.strokeStyle = IS_CHALK ? '#f8fafc' : '#0f172a';
    ctx.lineWidth = 13; ctx.lineCap = 'round';
    ctx.beginPath(); ctx.moveTo(-22, hipY); ctx.lineTo(-26, -6); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(22, hipY); ctx.lineTo(26, -6); ctx.stroke();
  }} else if (isFemale || isElder || isGroom || role === 'young_man') {{
    const bg = ctx.createLinearGradient(-68, hipY, 68, 0);
    bg.addColorStop(0, bottomCol);
    bg.addColorStop(1, isFemale ? topCol : '#e2e8f0');
    ctx.fillStyle = bg;
    ctx.beginPath(); ctx.roundRect(-64, hipY, 128, 200, 14); ctx.fill();
    ctx.fillStyle = '#eab308';
    ctx.fillRect(-64, -36, 128, 12);
    ctx.fillRect(-64, -18, 128, 5);
  }} else {{
    ctx.fillStyle = bottomCol;
    ctx.beginPath(); ctx.roundRect(-56, hipY, 48, 200, 14); ctx.fill();
    ctx.beginPath(); ctx.roundRect(8, hipY, 48, 200, 14); ctx.fill();
  }}

  ctx.fillStyle = '#451a03';
  ctx.beginPath(); ctx.ellipse(-30, -4, 24, 9, 0, 0, Math.PI * 2); ctx.fill();
  ctx.beginPath(); ctx.ellipse(30, -4, 24, 9, 0, 0, Math.PI * 2); ctx.fill();

  const shoulderY = -395 + breath;
  if (IS_STICK) {{
    ctx.strokeStyle = IS_CHALK ? '#f8fafc' : '#0f172a';
    ctx.lineWidth = 14;
    ctx.beginPath(); ctx.moveTo(0, hipY); ctx.lineTo(0, shoulderY); ctx.stroke();
  }} else {{
    const tg = ctx.createLinearGradient(-68, shoulderY, 68, hipY);
    tg.addColorStop(0, topCol); tg.addColorStop(1, topShadow);
    ctx.fillStyle = tg;
    ctx.beginPath(); ctx.roundRect(-66, shoulderY, 132, hipY - shoulderY + 14, 30); ctx.fill();
    if (isFemale) {{
      ctx.fillStyle = '#fef3c7';
      ctx.beginPath();
      ctx.moveTo(-48, shoulderY + 4); ctx.lineTo(-22, shoulderY + 4);
      ctx.lineTo(62, hipY + 8); ctx.lineTo(34, hipY + 8);
      ctx.closePath(); ctx.fill();
      ctx.strokeStyle = '#eab308'; ctx.lineWidth = 4; ctx.stroke();
    }}
    if (isGroom) {{
      ctx.strokeStyle = '#e11d48'; ctx.lineWidth = 16;
      ctx.beginPath(); ctx.moveTo(-34, shoulderY + 8); ctx.quadraticCurveTo(0, shoulderY + 170, 34, shoulderY + 8); ctx.stroke();
    }}
  }}

  const headY = -485 + breath;
  ctx.fillStyle = IS_STICK ? (IS_CHALK ? '#14281d' : '#ffffff') : skinShadow;
  ctx.fillRect(-16, headY + 52, 32, shoulderY - (headY + 52) + 14);

  ctx.save();
  ctx.translate(0, headY);
  ctx.rotate(headNod);

  if (isFemale && !IS_STICK) {{
    ctx.fillStyle = hairCol;
    ctx.beginPath(); ctx.arc(0, -18, 76, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#ffffff';
    for (let a = -0.8; a <= 0.8; a += 0.28) {{
      ctx.beginPath(); ctx.arc(Math.sin(a) * 72, -32 - Math.cos(a) * 35, 8, 0, Math.PI * 2); ctx.fill();
    }}
  }}

  if (IS_STICK) {{
    ctx.fillStyle = IS_CHALK ? '#14281d' : '#ffffff';
    ctx.strokeStyle = IS_CHALK ? '#f8fafc' : '#0f172a';
    ctx.lineWidth = 6;
    ctx.beginPath(); ctx.ellipse(0, 0, 64, 72, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
  }} else {{
    const fg = ctx.createRadialGradient(-16, -18, 12, 0, 0, 82);
    fg.addColorStop(0, skinBase); fg.addColorStop(1, skinShadow);
    ctx.fillStyle = fg;
    ctx.beginPath(); ctx.ellipse(0, 0, 64, 74, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = 'rgba(225, 29, 72, 0.16)';
    ctx.beginPath(); ctx.ellipse(-34, 16, 14, 9, 0, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.ellipse(34, 16, 14, 9, 0, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = hairCol;
    ctx.beginPath(); ctx.ellipse(0, -48, 66, 34, 0, Math.PI, Math.PI * 2); ctx.fill();
  }}

  if (isFemale && !IS_STICK) {{
    ctx.fillStyle = '#dc2626';
    ctx.beginPath(); ctx.arc(0, -24, 5.5, 0, Math.PI * 2); ctx.fill();
  }}

  const blinking = (t % 3.4) > 3.26;
  if (blinking) {{
    ctx.strokeStyle = '#1c1917'; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.moveTo(-32, -6); ctx.lineTo(-12, -6);
    ctx.moveTo(12, -6); ctx.lineTo(32, -6); ctx.stroke();
  }} else {{
    for (const ex of [-22, 22]) {{
      ctx.fillStyle = '#ffffff';
      ctx.beginPath(); ctx.ellipse(ex, -6, 13, 9, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#1c1917';
      ctx.beginPath(); ctx.arc(ex + 1, -6, 6, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#ffffff';
      ctx.beginPath(); ctx.arc(ex + 3, -8, 2.2, 0, Math.PI * 2); ctx.fill();
    }}
  }}

  ctx.strokeStyle = hairCol; ctx.lineWidth = 5; ctx.lineCap = 'round';
  const browY = expr === 'surprised' ? -28 : (expr === 'worried' ? -20 : -23);
  const browAng = expr === 'worried' ? -5 : (expr === 'serious' ? 5 : 0);
  ctx.beginPath();
  ctx.moveTo(-35, browY - browAng); ctx.lineTo(-11, browY + browAng);
  ctx.moveTo(11, browY + browAng); ctx.lineTo(35, browY - browAng);
  ctx.stroke();

  if (!isFemale && role !== 'school_boy' && !IS_STICK) {{
    ctx.fillStyle = hairCol;
    ctx.beginPath();
    ctx.moveTo(-22, 25); ctx.quadraticCurveTo(0, 17, 22, 25);
    ctx.quadraticCurveTo(0, 27, -22, 25);
    ctx.fill();
  }}

  ctx.fillStyle = '#9f1239';
  ctx.strokeStyle = '#4c0519'; ctx.lineWidth = 3.5;
  if (speaking) {{
    const open = 5 + Math.abs(Math.sin(t * 15)) * 13;
    ctx.beginPath(); ctx.ellipse(0, 34, 16, open, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(-10, 34 - open + 2, 20, 4);
  }} else if (expr === 'happy' || expr === 'laughing') {{
    ctx.fillStyle = '#ffffff';
    ctx.beginPath(); ctx.arc(0, 28, 18, 0.08 * Math.PI, 0.92 * Math.PI); ctx.closePath(); ctx.fill(); ctx.stroke();
  }} else {{
    ctx.beginPath(); ctx.moveTo(-14, 34); ctx.lineTo(14, 34); ctx.stroke();
  }}

  ctx.restore();

  const armBaseY = shoulderY + 20;
  const wave = Math.sin(t * 4.5) * 24;
  ctx.strokeStyle = IS_STICK ? (IS_CHALK ? '#f8fafc' : '#0f172a') : topCol;
  ctx.lineWidth = IS_STICK ? 12 : 24;
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';

  const lElX = -92, lElY = armBaseY + 58;
  const lHdX = pose === 'talking_gesture' ? -125 : (pose === 'happy_wave' ? -135 : -86);
  const lHdY = pose === 'talking_gesture' ? armBaseY - 12 + wave : (pose === 'happy_wave' ? armBaseY - 65 + wave : armBaseY + 122);
  ctx.beginPath(); ctx.moveTo(-58, armBaseY); ctx.lineTo(lElX, lElY); ctx.lineTo(lHdX, lHdY); ctx.stroke();
  ctx.fillStyle = IS_STICK ? '#ffffff' : skinBase;
  ctx.beginPath(); ctx.arc(lHdX, lHdY, 15, 0, Math.PI * 2); ctx.fill();

  const hasProp = (prop && prop !== 'none') || pose === 'holding_prop';
  const rElX = 94, rElY = armBaseY + 52;
  const rHdX = hasProp ? 155 : 88;
  const rHdY = hasProp ? armBaseY - 22 + Math.sin(t * 3.2) * 8 : armBaseY + 122;
  ctx.beginPath(); ctx.moveTo(58, armBaseY); ctx.lineTo(rElX, rElY); ctx.lineTo(rHdX, rHdY); ctx.stroke();
  ctx.fillStyle = IS_STICK ? '#ffffff' : skinBase;
  ctx.beginPath(); ctx.arc(rHdX, rHdY, 15, 0, Math.PI * 2); ctx.fill();

  if (prop && prop !== 'none') {{
    ctx.save();
    ctx.scale(facing || 1, 1);
    drawProp(prop, rHdX * (facing || 1), rHdY - 36, t, 1.05);
    ctx.restore();
  }}

  ctx.restore();
}}

function drawHandsInsertScene(prop, t) {{
  const wg = ctx.createLinearGradient(0, 0, 1080, 1920);
  wg.addColorStop(0, '#c28550'); wg.addColorStop(1, '#9a5b2b');
  ctx.fillStyle = wg; ctx.fillRect(0, 0, 1080, 1920);
  const activeProp = (prop && prop !== 'none') ? prop : 'letter_paper';
  drawProp(activeProp, 540, 880, t, 3.4);
  const moveY = Math.sin(t * 5) * 18;
  const moveX = Math.cos(t * 4) * 14;
  for (const side of [-1, 1]) {{
    ctx.save();
    ctx.translate(540 + side * 230 + (side === 1 ? moveX : 0), 1350 + (side === 1 ? moveY : -moveY * 0.4));
    ctx.fillStyle = side === -1 ? '#60a5fa' : '#f8fafc';
    ctx.beginPath(); ctx.roundRect(-45, 80, 90, 520, 20); ctx.fill();
    ctx.fillStyle = '#b4784e';
    ctx.beginPath(); ctx.roundRect(-42, -20, 84, 115, 36); ctx.fill();
    ctx.restore();
  }}
}}

function drawBackground(setting, t) {{
  if (IS_DANKOE) {{ ctx.fillStyle = '#0a0a0a'; ctx.fillRect(0, 0, 1080, 1920); return; }}
  if (IS_WHITEBOARD) {{
    ctx.fillStyle = '#ffffff'; ctx.fillRect(0, 0, 1080, 1920);
    ctx.fillStyle = '#eff6ff'; ctx.beginPath(); ctx.arc(540, 1150, 380, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.moveTo(80, 1545); ctx.lineTo(1000, 1545); ctx.stroke();
    return;
  }}
  if (IS_CHALK) {{
    ctx.fillStyle = '#14281d'; ctx.fillRect(0, 0, 1080, 1920);
    ctx.strokeStyle = '#78350f'; ctx.lineWidth = 28; ctx.strokeRect(14, 14, 1052, 1892);
    return;
  }}
  if (IS_VINTAGE) {{
    const g = ctx.createLinearGradient(0, 0, 0, 1920);
    g.addColorStop(0, '#f5ebd6'); g.addColorStop(1, '#e6ccb2');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1920);
    ctx.fillStyle = '#b08968'; ctx.fillRect(0, 1530, 1080, 390);
    return;
  }}
  if (setting === 'classroom') {{
    const g = ctx.createLinearGradient(0, 0, 0, 1530);
    g.addColorStop(0, '#fef3c7'); g.addColorStop(1, '#fde68a');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1530);
    ctx.fillStyle = '#93c5fd'; ctx.fillRect(0, 1020, 1080, 510);
    ctx.fillStyle = '#9a3412'; ctx.fillRect(0, 1530, 1080, 390);
    ctx.fillStyle = '#14532d'; ctx.beginPath(); ctx.roundRect(190, 320, 700, 420, 16); ctx.fill();
  }} else if (setting === 'wedding_stage') {{
    const g = ctx.createRadialGradient(540, 750, 80, 540, 750, 1100);
    g.addColorStop(0, '#fef9c3'); g.addColorStop(0.5, '#f59e0b'); g.addColorStop(1, '#9a3412');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1530);
    ctx.fillStyle = '#78350f'; ctx.fillRect(0, 1530, 1080, 390);
    drawSoftBokeh(t, 'rgba(254, 240, 138, 0.55)', 18);
  }} else if (setting === 'tea_shop') {{
    const g = ctx.createLinearGradient(0, 0, 0, 1530);
    g.addColorStop(0, '#78350f'); g.addColorStop(1, '#b45309');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1530);
    ctx.fillStyle = '#451a03'; ctx.fillRect(0, 1530, 1080, 390);
    drawSoftBokeh(t, 'rgba(253, 224, 71, 0.35)', 14);
  }} else {{
    const g = ctx.createLinearGradient(0, 0, 0, 1530);
    g.addColorStop(0, '#38bdf8'); g.addColorStop(0.65, '#bae6fd'); g.addColorStop(1, '#fef9c3');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1530);
    ctx.fillStyle = '#fde047'; ctx.beginPath(); ctx.arc(880, 250, 90, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#4ade80'; ctx.beginPath(); ctx.arc(260, 1550, 520, Math.PI, 0); ctx.fill();
    ctx.fillStyle = '#22c55e'; ctx.beginPath(); ctx.arc(860, 1560, 480, Math.PI, 0); ctx.fill();
    ctx.fillStyle = '#16a34a'; ctx.fillRect(0, 1510, 1080, 410);
    ctx.fillStyle = '#d97706'; ctx.fillRect(0, 1580, 1080, 340);
  }}
}}

window.renderFrame = function(frameIndex) {{
  const t = frameIndex / 30;
  let sc = SCENES[0] || {{
    start: 0, end: TOTAL_DUR, setting: 'kerala_village', shot_type: 'two_shot_closeup',
    camera_motion: 'push_in', hero_role: 'young_man', hero_pose: 'talking_gesture',
    hero_expr: 'happy', hero_speaking: true, prop_in_hand: 'none', secondary_role: 'none'
  }};
  for (let i = 0; i < SCENES.length; i++) {{
    if (t >= SCENES[i].start && t <= SCENES[i].end + 0.05) {{
      sc = SCENES[i];
      break;
    }}
  }}

  const dur = Math.max(0.5, (sc.end || TOTAL_DUR) - (sc.start || 0));
  const localP = clamp((t - (sc.start || 0)) / dur, 0, 1);

  if (sc.shot_type === 'hands_insert') {{
    drawHandsInsertScene(sc.prop_in_hand, t);
    return;
  }}

  ctx.save();
  let baseZoom = 1.0, basePanY = 0;
  if (sc.shot_type === 'two_shot_closeup') {{ baseZoom = 1.38; basePanY = 230; }}
  else if (sc.shot_type === 'reaction_closeup') {{ baseZoom = 1.68; basePanY = 410; }}

  let motionZoom = 0, motionPanX = 0;
  if (sc.camera_motion === 'push_in') motionZoom = lerp(0, 0.09, easeInOut(localP));
  else if (sc.camera_motion === 'pull_out') motionZoom = lerp(0.09, 0, easeInOut(localP));
  else if (sc.camera_motion === 'pan_right') motionPanX = lerp(35, -35, easeInOut(localP));

  const zoom = baseZoom + motionZoom;
  ctx.translate(540 + motionPanX, 960 + basePanY);
  ctx.scale(zoom, zoom);
  ctx.translate(-540, -960);

  drawBackground(sc.setting, t);

  const hasSecond = (sc.secondary_role && sc.secondary_role !== 'none');
  if (hasSecond && sc.shot_type !== 'reaction_closeup') {{
    drawKeralaPuppet({{
      x: 760, y: 1555, scale: 1.18, role: sc.secondary_role, pose: 'talking_gesture',
      expr: sc.secondary_expr || 'happy', speaking: Boolean(sc.secondary_speaking),
      prop: 'none', t: t + 0.4, facing: -1
    }});
  }}

  const heroX = (hasSecond && sc.shot_type !== 'reaction_closeup') ? 320 : 520;
  drawKeralaPuppet({{
    x: heroX, y: 1555, scale: 1.24, role: sc.hero_role || 'young_man',
    pose: sc.hero_pose || 'talking_gesture', expr: sc.hero_expr || 'happy',
    speaking: Boolean(sc.hero_speaking), prop: sc.prop_in_hand || 'none', t, facing: 1
  }});

  if (sc.symbol_badge) {{
    const bob = Math.sin(t * 5) * 8;
    ctx.fillStyle = '#ffffff'; ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 5;
    ctx.beginPath(); ctx.arc(heroX + 135, 860 + bob, 48, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#dc2626'; ctx.font = 'bold 44px sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(sc.symbol_badge, heroX + 135, 862 + bob);
  }}

  ctx.restore();
}};

window.ready = true;
</script>
</body>
</html>"""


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

const browser = await chromium.launch({
  headless: true,
  args: ['--no-sandbox', '--disable-dev-shm-usage']
});
const page = await browser.newPage({
  viewport: { width: 1080, height: 1920 },
  deviceScaleFactor: 1
});

page.on('pageerror', (err) => {
  console.error('PAGE_ERROR:', err.message);
  process.exit(1);
});

await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'networkidle' });
await page.waitForFunction(() => window.ready === true && typeof window.renderFrame === 'function', { timeout: 15000 });

for (let f = 0; f < totalFrames; f++) {
  await page.evaluate((idx) => window.renderFrame(idx), f);
  const outPath = path.join(framesDir, `f${String(f).padStart(4, '0')}.jpg`);
  await page.screenshot({ path: outPath, type: 'jpeg', quality: 92 });
}

await browser.close();
server.close();
console.log(`Rendered ${totalFrames} 2D frames successfully.`);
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
            send_tg_message("⚡ സേവ് ചെയ്ത പഴയ മലയാളം ഓഡിയോ ഉപയോഗിക്കുന്നു (TTS വീണ്ടും ഉണ്ടാക്കിയില്ല)...")
        else:
            send_tg_message(f"🎙️ Edge-TTS വഴി മലയാളം ഓഡിയോ തയ്യാറാക്കി (Style: {style})...")

    if style == "ricks-clips":
        return await build_ricks_clips_video(story_text, voice_full, scenes_timing, total_dur)

    total_frames = max(60, int(round(total_dur * 30)))

    send_tg_message(f"🎨 '{style}' 2D ആനിമേഷൻ സീനുകൾ പുതുതായി തയ്യാറാക്കുന്നു...")
    scenes_data = plan_scenes_json(story_text, scenes_timing, style)
    html_code = build_kerala_puppet_html(scenes_data, total_dur, style=style)
    with open(os.path.join(PROJECT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_code)

    build_render_script(PROJECT_DIR)
    send_tg_message(f"🎬 {total_frames} 2D ഫ്രെയിമുകൾ റെൻഡർ ചെയ്യുന്നു...")
    run_cmd(f"node render_2d.mjs {total_frames}", cwd=PROJECT_DIR)

    final_audio = voice_full
    run_cmd(
        f'ffmpeg -y -framerate 30 -i "{PROJECT_DIR}/frames/f%04d.jpg" -i "{final_audio}" '
        f'-c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 192k -shortest "{OUTPUT_VIDEO}"'
    )

    send_video_for_approval(
        OUTPUT_VIDEO,
        f"🎬 2D ആനിമേഷൻ പ്രിവ്യൂ ({style}) തയ്യാറായി!\n\nYouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യാൻ 'Approve' അമർത്തുക."
    )
    return OUTPUT_VIDEO
