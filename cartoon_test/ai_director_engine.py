import os
import re
import sys
import time
import json
import shutil
import math
import hashlib
import asyncio
import subprocess
import requests
import edge_tts

# ----------------------------------------------------------------------------
# CONFIG
# ----------------------------------------------------------------------------
BOT_TOKEN = os.environ.get("CARTOON_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TG_BASE = "https://api.telegram.org/bot" + BOT_TOKEN

RICKS_DIR = os.environ.get("RICKS_DIR", "cartoon_test/ricks-clips")
SKILLS_DIR = os.environ.get("SKILLS_DIR", "cartoon_test/claude-animation-skills-main")
CODE_DIR = os.path.join(RICKS_DIR, "code")
STORY_ID = "03_malayalam_short"                       # the folder the engine renders
STORY_DIR = os.path.join(CODE_DIR, "src", "videos", STORY_ID)
BASE_STORY_DIR = os.path.join(CODE_DIR, "src", "videos", "01_example")   # clean template
VOICE_REL = "malayalam/voice.wav"                     # path inside public/ (used by set.tsx AUDIO)
OUTPUT_VIDEO = "cartoon_test/preview_output.mp4"
PROJECT_DIR = "cartoon_test/active_2d_short"
WORK_DIR = "cartoon_test/work"
CACHE_DIR = "cartoon_test/cache"
CACHE_VERSION = "v3"
VOICE = "ml-IN-MidhunNeural"
FPS = 30
TG_MAX_VIDEO_BYTES = 49 * 1024 * 1024                 # Telegram bot upload limit is 50 MB

# Gemini 2.5 models are no longer available to new users, so they are not in the list.
# Every model below is tried in order; if one fails, the next one is tried.
# Override from the workflow with the GEMINI_MODELS env var (comma separated).
GEMINI_MODELS = [m.strip() for m in os.environ.get(
    "GEMINI_MODELS",
    "gemini-3.8-flash,gemini-3.7-flash,gemini-3.6-flash,"
    "gemini-3.5-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite"
).split(",") if m.strip()]

os.makedirs(WORK_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)


# ----------------------------------------------------------------------------
# SMALL HELPERS
# ----------------------------------------------------------------------------
def engine_env():
    """Environment for every npx call. The engine picks the story ONLY through VIDEO."""
    env = dict(os.environ)
    env["VIDEO"] = STORY_ID
    env["REMOTION_LOOK"] = "lite"
    return env


def run(cmd, cwd=None, env=None, timeout=None):
    print(f"RUN [{cwd or '.'}]: {cmd}")
    return subprocess.run(cmd, shell=True, cwd=cwd, env=env, text=True,
                          capture_output=True, timeout=timeout)


def run_ok(cmd, cwd=None, env=None, timeout=None):
    res = run(cmd, cwd=cwd, env=env, timeout=timeout)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({res.returncode}): {cmd}\n{(res.stderr or res.stdout)[-1200:]}")
    return res.stdout


def get_audio_duration(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path], text=True).strip()
    return max(0.05, float(out))


def story_hash(text):
    norm = re.sub(r"\s+", " ", text.strip())
    return hashlib.sha256((CACHE_VERSION + norm).encode("utf-8")).hexdigest()[:16]


def split_sentences(text):
    parts = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", text.strip()) if s.strip()]
    return parts or [text.strip()]


# ----------------------------------------------------------------------------
# GEMINI
# ----------------------------------------------------------------------------
def get_gemini_keys():
    keys = []
    for i in range(1, 10):
        k = os.environ.get(f"GEMINI_API_KEY_{i}", "").strip()
        if k and k not in keys:
            keys.append(k)
    for k in os.environ.get("GEMINI_API_KEYS", "").split(","):
        k = k.strip()
        if k and k not in keys:
            keys.append(k)
    return keys


def gemini_text(prompt, json_mode=False):
    """Try every model in GEMINI_MODELS in order, with every key for each model.
    If a model fails (404 gone, 400, 429 quota, empty answer, cut off), move on to the next model.
    Gemini is used ONLY for text/JSON/code. Voice is always Edge TTS (see tts_clip)."""
    keys = get_gemini_keys()
    if not keys:
        raise RuntimeError("GEMINI_API_KEY environment variable set cheyyuka.")
    errors = []
    for model in GEMINI_MODELS:
        skip_model = False                      # 404 / 400 / MAX_TOKENS: other keys will not help
        for idx, key in enumerate(keys, 1):
            if skip_model:
                break
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
            gen_cfg = {"temperature": 0.3, "maxOutputTokens": 32768}
            if json_mode:
                gen_cfg["responseMimeType"] = "application/json"
            payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gen_cfg}
            for attempt in range(2):
                try:
                    r = requests.post(url, json=payload, timeout=600)
                except Exception as e:
                    errors.append(f"{model} key#{idx} exception: {e}")
                    break
                if r.status_code == 200:
                    cand = (r.json().get("candidates") or [{}])[0]
                    parts = (cand.get("content") or {}).get("parts") or []
                    text = "".join(p.get("text", "") for p in parts)
                    if cand.get("finishReason") == "MAX_TOKENS":
                        errors.append(f"{model}: output cut off (MAX_TOKENS)")
                        skip_model = True
                        break
                    if text.strip():
                        print(f"Gemini OK: {model} key#{idx}")
                        return text
                    errors.append(f"{model} key#{idx}: empty response")
                    break
                errors.append(f"{model} key#{idx} HTTP {r.status_code}: {r.text[:160]}")
                if r.status_code in (400, 404):
                    skip_model = True
                    break
                if r.status_code == 503 and attempt == 0:
                    time.sleep(5)
                    continue
                break                            # 429 etc: next key, then next model
        print(f"Gemini model '{model}' failed, trying next model...")
    raise RuntimeError("All Gemini calls failed:\n" + "\n".join(errors[-12:]))


def call_gemini_text(prompt, expect_json=False):
    """Name the controller imports."""
    return gemini_text(prompt, json_mode=expect_json)


def parse_file_blocks(raw):
    files = {}
    pattern = re.compile(r"===FILE:\s*([A-Za-z0-9_.\-]+)\s*===\s*\n(.*?)\n?===END===", re.DOTALL)
    for m in pattern.finditer(raw):
        content = m.group(2).strip()
        content = re.sub(r"^```[A-Za-z]*\s*\n", "", content)
        content = re.sub(r"\n```\s*$", "", content)
        files[m.group(1).strip()] = content.strip()
    return files


def script_from_idea(idea):
    prompt = (
        "നീ ഒരു മലയാളം കാർട്ടൂൺ ഷോർട്ട് വീഡിയോയുടെ എഴുത്തുകാരനാണ്.\n"
        "ഈ ഐഡിയയിൽ നിന്ന് 8 മുതൽ 14 വരെ ചെറിയ വാക്യങ്ങളുള്ള മലയാളം voiceover സ്ക്രിപ്റ്റ് എഴുതുക.\n"
        "ഓരോ വാക്യവും '.', '!' അല്ലെങ്കിൽ '?' കൊണ്ട് അവസാനിക്കണം. തലക്കെട്ടോ English വാക്കുകളോ വേണ്ട.\n"
        "സ്ക്രിപ്റ്റ് മാത്രം തരിക.\n\nഐഡിയ: " + idea
    )
    return gemini_text(prompt).strip()


def romanize_sentences(sentences):
    """Malayalam -> Manglish (Latin). One Latin token per Malayalam token, same count.
    Captions must be Latin for the kit's caption gate, so this is required."""
    token_lists = [s.split() for s in sentences]
    expected = [len(t) for t in token_lists]
    payload = json.dumps(token_lists, ensure_ascii=False)
    prompt = (
        "Below is a JSON list of Malayalam sentences, each already split into words.\n"
        "Return ONLY a JSON list of the same shape: for every Malayalam word write its Manglish "
        "(Malayalam pronounced in Roman letters, lowercase). Keep the SAME number of words in every sentence "
        "and the same order. Keep punctuation attached as in the input. No English translation.\n\n"
        + payload
    )
    last_err = ""
    for _ in range(2):
        raw = gemini_text(prompt, json_mode=True)
        try:
            data = json.loads(raw)
            ok = (isinstance(data, list) and len(data) == len(expected) and
                  all(isinstance(row, list) and len(row) == n for row, n in zip(data, expected)))
            if ok:
                return data
            last_err = "word counts do not match"
        except Exception as e:
            last_err = str(e)
        prompt = prompt + f"\n\nPrevious answer was wrong ({last_err}). Fix it."
    raise RuntimeError("Romanization failed: " + last_err)


# ----------------------------------------------------------------------------
# TELEGRAM
# ----------------------------------------------------------------------------
def tg_send(text):
    if not BOT_TOKEN or not CHAT_ID:
        print("TG (no token):", text[:200])
        return
    requests.post(f"{TG_BASE}/sendMessage", data={"chat_id": CHAT_ID, "text": text[:4000]}, timeout=30)


def tg_send_photo(path, caption=""):
    if not os.path.exists(path):
        return
    with open(path, "rb") as f:
        requests.post(f"{TG_BASE}/sendPhoto", data={"chat_id": CHAT_ID, "caption": caption[:1000]},
                      files={"photo": ("preview.jpg", f, "image/jpeg")}, timeout=120)


def shrink_for_telegram(path):
    if os.path.getsize(path) <= TG_MAX_VIDEO_BYTES:
        return path
    small = os.path.join(WORK_DIR, "telegram_small.mp4")
    run_ok(f'ffmpeg -y -i "{path}" -c:v libx264 -crf 28 -preset veryfast -vf "scale=720:1280" '
           f'-c:a aac -b:a 96k "{small}"')
    return small


def tg_send_video_for_approval(path, caption):
    send_path = shrink_for_telegram(path)
    keyboard = {"inline_keyboard": [
        [{"text": "✅ Approve & Upload to YouTube", "callback_data": "approve_yt"}],
        [{"text": "✏️ Modify Story", "callback_data": "modify_req"}],
        [{"text": "🎭 Change Animation Style", "callback_data": "open_style_menu"}],
    ]}
    with open(send_path, "rb") as vf:
        r = requests.post(f"{TG_BASE}/sendVideo",
                          data={"chat_id": CHAT_ID, "caption": caption[:1000],
                                "reply_markup": json.dumps(keyboard)},
                          files={"video": ("preview.mp4", vf, "video/mp4")}, timeout=600)
    print("sendVideo:", r.status_code, r.text[:200])


def tg_get_updates(offset):
    r = requests.get(f"{TG_BASE}/getUpdates",
                     params={"timeout": 50, "offset": offset}, timeout=70)
    return r.json().get("result", [])


def tg_answer_callback(cq_id):
    requests.post(f"{TG_BASE}/answerCallbackQuery", data={"callback_query_id": cq_id}, timeout=20)


# ----------------------------------------------------------------------------
# VOICE + TIMING (sentence = one beat; word times from edge-tts when they line up)
# The voice is ALWAYS Edge TTS (normal and test mode). Gemini never generates audio.
# ----------------------------------------------------------------------------
async def tts_clip(text, out_mp3):
    comm = edge_tts.Communicate(text, VOICE, rate="+0%")
    events = []
    with open(out_mp3, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                events.append((chunk["offset"] / 1e7, chunk["duration"] / 1e7))
    return events


DEFAULT_SETTINGS = ["kerala_village", "classroom", "tea_shop", "ocean_beach",
                    "sky_clouds", "home_interior", "rainy_evening", "wedding_stage"]


def default_scenes(scenes_timing):
    """No-Gemini scene plan. Used only as a last resort in test mode if every Gemini model fails."""
    out = []
    for i, st in enumerate(scenes_timing):
        out.append({"setting": DEFAULT_SETTINGS[i % len(DEFAULT_SETTINGS)], "shot_type": "wide_scene",
                    "camera_motion": "gentle_float", "hero_role": "young_man", "hero_pose": "talking_gesture",
                    "hero_expr": "happy", "hero_speaking": True, "prop_in_hand": "none",
                    "secondary_role": "none", "secondary_expr": "happy", "secondary_speaking": False,
                    "symbol_badge": "", "start": st["start"], "end": st["end"]})
    return out


def beats_from_duration(sentences, total, romanized=None):
    """Spread known total duration over sentences by length (for a user's own audio)."""
    weights = [max(1, len(s)) for s in sentences]
    wsum = float(sum(weights))
    beats, t = [], 0.0
    for i, (sent, w) in enumerate(zip(sentences, weights)):
        dur = total * w / wsum
        tokens = sent.split()
        manglish = romanized[i] if romanized else tokens
        n = len(tokens)
        spans = [(manglish[j], round(t + dur * j / n, 3), round(t + dur * (j + 1) / n, 3)) for j in range(n)]
        beats.append({"name": f"b{i:02d}", "start": round(t, 3), "end": round(t + dur, 3),
                      "text": sent, "words": spans})
        t += dur
    return beats, round(total, 3)


async def build_voice_and_beats(sentences, romanized, work_dir):
    clips_dir = os.path.join(work_dir, "clips")
    os.makedirs(clips_dir, exist_ok=True)
    list_path = os.path.join(work_dir, "concat.txt")
    beats = []
    t = 0.0
    with open(list_path, "w", encoding="utf-8") as cf:
        for i, sent in enumerate(sentences):
            manglish = romanized[i] if romanized else sent.split()
            clean = re.sub(r'["“”]', "", sent).strip()
            mp3 = os.path.join(clips_dir, f"s{i:02d}.mp3")
            events = await tts_clip(clean, mp3)
            dur = get_audio_duration(mp3)
            tokens = sent.split()
            if len(events) == len(tokens):
                spans = [(s, min(s + d, dur)) for s, d in events]
            else:  # fallback: split the sentence by character length
                weights = [max(1, len(tok)) for tok in tokens]
                total_w = float(sum(weights))
                spans, acc = [], 0.0
                for w in weights:
                    spans.append((acc / total_w * dur, (acc + w) / total_w * dur))
                    acc += w
            words = [(manglish[j], round(t + s, 3), round(t + max(e, s + 0.12), 3))
                     for j, (s, e) in enumerate(spans)]
            beats.append({"name": f"b{i:02d}", "start": round(t, 3), "end": round(t + dur, 3),
                          "text": sent, "words": words})
            cf.write(f"file '{os.path.abspath(mp3)}'\n")
            t += dur
    voice_wav = os.path.join(work_dir, "voice.wav")
    run_ok(f'ffmpeg -y -f concat -safe 0 -i "{list_path}" -ar 44100 -ac 1 "{voice_wav}"')
    return voice_wav, beats, round(t, 3)


# ----------------------------------------------------------------------------
# GENERATED ENGINE FILES (deterministic parts written by code, not by Gemini)
# ----------------------------------------------------------------------------
def timeline_ts(beats, voice_end):
    words, caps = [], []
    shot_real, shot_start = {}, {}
    for b in beats:
        shot_real[b["name"]] = round(b["start"], 3)
        shot_start[b["name"]] = int(round(b["start"] * FPS))
        first = len(words)
        words.extend([w[0], w[1], w[2]] for w in b["words"])
        last = len(words) - 1
        i = first
        while i <= last:
            j = min(i + 2, last)           # 1 to 3 words per caption, never across beats
            caps.append([i, j])
            i = j + 1
    total = int(math.ceil(voice_end * FPS))
    js = lambda x: json.dumps(x, ensure_ascii=False)
    return (
        "// GENERATED by the bot from the voiceover timing. Do not edit by hand.\n"
        "export const FPS = 30;\n"
        f"export const OLD_TOTAL = {total};\n"
        f"export const WORDS: [string, number, number][] = {js(words)};\n"
        f"export const CAPS: [number, number][] = {js(caps)};\n"
        f"export const SHOT_START: Record<string, number> = {js(shot_start)};\n"
        f"export const SHOT_REAL: Record<string, number> = {js(shot_real)};\n"
        "export const WORDS_REAL: [string, number, number][] = WORDS;\n"
        f"export const END_REAL = {voice_end};\n"
        f"export const VOICE_END = {voice_end};\n"
        f"export const WARP: [number, number][] = [[0, 0], [{voice_end}, {voice_end}]];\n"
        "export const warp = (t: number) => t;\n"
    )


SFX_TS = (
    "// No sound effects yet (generated). Add cues here later.\n"
    "import type {Sfx} from '../../engine/audio/sfx_api';\n"
    "export const SFX: Sfx[] = [];\n"
)


def read_text(path, limit=None):
    if not os.path.exists(path):
        return ""
    txt = open(path, "r", encoding="utf-8").read()
    return txt if limit is None else txt[:limit]


def base_context():
    """FULL text of the engine files the model must match. No truncation: cut-off types cause TS errors."""
    rels = [
        "src/engine/core/clock.ts",
        "src/engine/core/staging.ts",
        "src/engine/camera/takes_api.ts",
        "src/engine/chars/rig.tsx",
        "src/engine/chars/charparts.ts",
        "src/engine/kits/downtown/street.tsx",
        "src/engine/kits/india/indiaData.ts",
        "src/engine/kits/india/azamgarh.tsx",
    ]
    examples = [
        "src/videos/02_mritak/stage.ts",
        "src/videos/02_mritak/takes.ts",
        "src/videos/01_example/set.tsx",
        "src/videos/01_example/stage.ts",
    ]
    parts = []
    for rel in examples + rels:
        txt = read_text(os.path.join(CODE_DIR, rel))
        if txt:
            parts.append(f"=== {rel} ===\n{txt}")
    skill_md = read_text(os.path.join(RICKS_DIR, "SKILL.md"), 6000)
    chars_md = read_text(os.path.join(RICKS_DIR, "library", "characters", "CHARACTERS.md"))
    parts.append("=== SKILL.md (excerpt) ===\n" + skill_md)
    parts.append("=== CHARACTERS.md ===\n" + chars_md)
    return "\n\n".join(parts)


GEN_PROMPT = """You are writing the scene for a Malayalam 3D cartoon short using the Ricks-clips engine (Three.js + React Three Fiber + Remotion, TypeScript).

## OUTPUT FORMAT (mandatory)
Output exactly these three files, each wrapped in markers, nothing else:
===FILE: stage.ts===
...code...
===END===
===FILE: takes.ts===
...code...
===END===
===FILE: set.tsx===
...code...
===END===

## BEATS (one beat per spoken sentence; times in seconds)
Each beat name is exactly the key you must use. Beat text is the Malayalam sentence the viewer hears.
<<BEATS>>

## HARD RULES
1. Build the scene that the Malayalam beat texts describe: the setting, the people, the props and their actions. Invent details that follow the story; no English text in the scene.
2. stage.ts: export TOTAL, shotAt, stage and type Stage exactly as in the example. stage(f) must return a valid Stage for every frame 0..TOTAL-1 with a default case. Switch on shotAt(f).name, using ONLY the beat names listed above.
3. Timing: import SHOT_REAL from './timeline' and use numbers from it (for example SHOT_REAL['b03'] + 0.5). Do NOT use the T() or W() helpers from core/clock: they match words by Latin letters and cannot find Malayalam words.
4. takes.ts: export PROPS, TAKES, KICKS, WHIPS, FLASHES with the same shapes as the 02_mritak example. Use the beat names above. Every shot must frame the subject with the face inside the frame, no camera inside geometry.
5. set.tsx: export useSetData, SetBefore and SetAfter with the same signatures as the 01_example set. Do NOT export AUDIO; the bot adds it. Build props with standard Three.js JSX (group, mesh, boxGeometry, cylinderGeometry, planeGeometry, sphereGeometry, meshStandardMaterial), or reuse the india kit if the story is set in India.
6. Use ONLY identifiers that exist in the source below (character ids like 'lalbihari', 'chacha', 'gramin1'... from charparts; Expr/ActName/Who strings from staging.ts and charparts.ts). Check each one.
7. Nothing in these files may be an English demo leftover.
8. The code must pass `tsc` with the project tsconfig (strict is off).

## SOURCE (full text of the engine and two working examples)
<<CONTEXT>>
"""


def generate_scene_files(beats, feedback=""):
    beats_json = json.dumps([{"name": b["name"], "start": round(b["start"], 3),
                              "end": round(b["end"], 3), "text": b["text"]} for b in beats],
                            ensure_ascii=False, indent=1)
    prompt = GEN_PROMPT.replace("<<BEATS>>", beats_json).replace("<<CONTEXT>>", base_context())
    if feedback:
        prompt += ("\n\n## PREVIOUS ATTEMPT FAILED THESE CHECKS. Fix every item and return all three files:\n"
                   + feedback[:6000])
    files = parse_file_blocks(gemini_text(prompt))
    for name in ("stage.ts", "takes.ts", "set.tsx"):
        if len(files.get(name, "")) < 40:
            raise RuntimeError(f"Gemini did not return {name}")
    return files


def write_story_workspace(beats, voice_wav, timeline, files):
    if os.path.exists(STORY_DIR):
        shutil.rmtree(STORY_DIR)
    shutil.copytree(BASE_STORY_DIR, STORY_DIR)
    # the template's solids/look/tsconfig/ENGINE stay; the story files below replace the demo ones
    with open(os.path.join(STORY_DIR, "timeline.ts"), "w", encoding="utf-8") as f:
        f.write(timeline)
    with open(os.path.join(STORY_DIR, "sfx.ts"), "w", encoding="utf-8") as f:
        f.write(SFX_TS)
    set_src = files["set.tsx"].rstrip() + (
        f"\n\n// Voice file the render plays (bot writes it to public/{VOICE_REL})\n"
        f"export const AUDIO: {{voice: string | null; bed: string | null}} = {{voice: '{VOICE_REL}', bed: null}};\n")
    files = dict(files, **{"set.tsx": set_src})
    for name in ("stage.ts", "takes.ts", "set.tsx"):
        with open(os.path.join(STORY_DIR, name), "w", encoding="utf-8") as f:
            f.write(files[name].rstrip() + "\n")
    public_voice = os.path.join(CODE_DIR, "public", VOICE_REL)
    os.makedirs(os.path.dirname(public_voice), exist_ok=True)
    shutil.copy(voice_wav, public_voice)


# ----------------------------------------------------------------------------
# CHECKS: TypeScript of THIS story only, then the skill's own gates
# ----------------------------------------------------------------------------
HARD_KINDS = ("LOGIC", "FLOOR", "CAMIN", "CAMFACE", "CROP", "OCCL", "FGBLOCK",
              "CAMJUMP", "POP", "SNAP", "CAPWORDS", "CAPLEN", "CAPLANG", "CAPTIME",
              "SFXVOL", "SFXFILE", "SFXTIME", "SFXSTACK")


def check_story():
    """Returns [] when the story is clean, else a list of error lines for the model.
    The kit's own gates (gates.ts) are the check: they run the real stage/camera over every frame.
    Plain `tsc` is NOT used: the engine itself reports ~300 JSX/type errors under tsc, which Remotion ignores."""
    story_tsconfig = f"src/videos/{STORY_ID}/tsconfig.json"
    gates = run(f"npx tsx --tsconfig {story_tsconfig} src/engine/check/gates.ts",
                cwd=CODE_DIR, env=engine_env(), timeout=900)
    out = gates.stdout + gates.stderr
    hard_lines = [ln for ln in out.splitlines() if any(f" {k} " in ln for k in HARD_KINDS)]
    passed = gates.returncode == 0 and "GATES: PASS" in out and not hard_lines
    if passed:
        return []
    detail = "\n".join(hard_lines[:40]) or out[-2500:]
    return ["CHECK FAILURES:\n" + detail]


# ----------------------------------------------------------------------------
# RENDER
# ----------------------------------------------------------------------------
def render_story(story_text, voice_wav, total_dur):
    stills_dir = os.path.abspath(os.path.join(WORK_DIR, "stills"))
    os.makedirs(stills_dir, exist_ok=True)
    total_frames = int(round(total_dur * FPS))
    stills = []
    for idx, frame in enumerate([5, total_frames // 2, max(10, total_frames - 10)]):
        sp = os.path.join(stills_dir, f"s{idx}.jpg")
        res = run(f'npx remotion still src/index.ts Video "{sp}" --frame={frame} --gl=swangle',
                  cwd=CODE_DIR, env=engine_env(), timeout=600)
        if res.returncode == 0 and os.path.exists(sp):
            stills.append(sp)
    if len(stills) == 3:
        grid = os.path.join(stills_dir, "grid.jpg")
        run_ok(f'ffmpeg -y -i "{stills[0]}" -i "{stills[1]}" -i "{stills[2]}" '
               f'-filter_complex "hstack=inputs=3,scale=1620:-1" "{grid}"')
        tg_send_photo(grid, "📸 സീൻ പ്രിവ്യൂ. ഫുൾ വീഡിയോ റെൻഡർ തുടങ്ങുന്നു...")

    raw = os.path.abspath(os.path.join(WORK_DIR, "raw_silent.mp4"))
    if os.path.exists(raw):
        os.remove(raw)
    tg_send(f"🎥 {total_frames} ഫ്രെയിമുകൾ റെൻഡർ ചെയ്യുന്നു. ഇതിന് ഏറെ സമയമെടുക്കും.")
    run_ok(f'npx remotion render src/index.ts Video "{raw}" --codec h264 --concurrency=2',
           cwd=CODE_DIR, env=engine_env())

    os.makedirs(os.path.dirname(OUTPUT_VIDEO), exist_ok=True)
    # video stream copied as is (no second encode); voice from the bot's own wav
    run_ok(f'ffmpeg -y -i "{raw}" -i "{voice_wav}" -map 0:v:0 -map 1:a:0 '
           f'-c:v copy -c:a aac -b:a 192k -shortest "{OUTPUT_VIDEO}"')
    return OUTPUT_VIDEO


# ----------------------------------------------------------------------------
# ENGINE B: 2D CANVAS ENGINE (alternative styles)
# ----------------------------------------------------------------------------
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
    raw = gemini_text(prompt, json_mode=True)
    parsed = extract_json_obj(raw)
    scenes = parsed.get("scenes", [])
    if not scenes:
        raise RuntimeError("Gemini returned empty scenes JSON")
    for i, sc in enumerate(scenes):
        if i < len(scenes_timing):
            sc["start"] = scenes_timing[i]["start"]
            sc["end"] = scenes_timing[i]["end"]
    return scenes


KERALA_CHAR_JS = r'''
const ROLE = {
  young_man:     {body:'#2563eb', skin:'#f1c27d', hair:'#1f2937', dress:null},
  elder_man:     {body:'#7c3aed', skin:'#d9a066', hair:'#e5e7eb', dress:null},
  woman_saree:   {body:'#db2777', skin:'#e0a96d', hair:'#111827', dress:'#f59e0b'},
  teacher_woman: {body:'#0f766e', skin:'#f1c27d', hair:'#374151', dress:null},
  school_boy:    {body:'#f97316', skin:'#f1c27d', hair:'#111827', dress:null},
  groom:         {body:'#1e3a8a', skin:'#e8b07a', hair:'#111827', dress:null}
};

function handPos(pose) {
  switch (pose) {
    case 'holding_prop':    return {lx:-140, ly:300, rx:150, ry:250};
    case 'talking_gesture': return {lx:-140, ly:300, rx:150, ry:160};
    case 'happy_wave':      return {lx:-140, ly:300, rx:160, ry:10};
    case 'thinking_chin':   return {lx:-140, ly:300, rx:40,  ry:70};
    case 'worried_hands':   return {lx:-40,  ly:230, rx:40,  ry:230};
    default:                return {lx:-140, ly:330, rx:140, ry:330};
  }
}

function limb(x1, y1, x2, y2) {
  ctx.strokeStyle = '#1f2937'; ctx.lineWidth = 28; ctx.lineCap = 'round';
  ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke();
}

function drawProp(name) {
  ctx.save();
  if (name === 'tea_glass' || name === 'water_glass') {
    ctx.fillStyle = name === 'tea_glass' ? '#b45309' : '#7dd3fc';
    ctx.beginPath(); ctx.roundRect(-30, -50, 60, 90, 8); ctx.fill();
    ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 4; ctx.strokeRect(-30, -50, 60, 90);
  } else if (name === 'book') {
    ctx.fillStyle = '#92400e'; ctx.fillRect(-45, -30, 90, 60);
  } else if (name === 'phone') {
    ctx.fillStyle = '#111827'; ctx.beginPath(); ctx.roundRect(-25, -45, 50, 90, 10); ctx.fill();
  } else if (name === 'mango') {
    ctx.fillStyle = '#facc15'; ctx.beginPath(); ctx.arc(0, 0, 38, 0, Math.PI * 2); ctx.fill();
  } else if (name === 'umbrella') {
    ctx.fillStyle = '#ef4444'; ctx.beginPath(); ctx.arc(0, -40, 70, Math.PI, 0); ctx.fill();
    ctx.strokeStyle = '#111'; ctx.lineWidth = 6; ctx.beginPath(); ctx.moveTo(0, -40); ctx.lineTo(0, 80); ctx.stroke();
  } else if (name === 'money_notes') {
    ctx.fillStyle = '#16a34a'; ctx.fillRect(-55, -25, 110, 50);
  } else if (name === 'letter_paper') {
    ctx.fillStyle = '#f8fafc'; ctx.fillRect(-45, -35, 90, 70);
    ctx.strokeStyle = '#64748b'; ctx.lineWidth = 3; ctx.strokeRect(-45, -35, 90, 70);
  }
  ctx.restore();
}

function drawPerson(o, x, y, s, t, bob) {
  const r = ROLE[o.role] || ROLE.young_man;
  const hands = handPos(o.pose);
  const open = o.speaking ? 0.5 + 0.5 * Math.sin(t * 16) : 0;
  ctx.save();
  ctx.translate(x, y + bob);
  ctx.scale(s, s);

  limb(-90, 150, hands.lx, hands.ly);
  limb(90, 150, hands.rx, hands.ry);

  ctx.fillStyle = r.dress || r.body;
  ctx.beginPath(); ctx.roundRect(-90, 120, 180, 300, 40); ctx.fill();

  ctx.fillStyle = r.skin;
  ctx.fillRect(-18, 85, 36, 45);
  ctx.beginPath(); ctx.arc(0, 0, 90, 0, Math.PI * 2); ctx.fill();

  ctx.fillStyle = r.hair;
  ctx.beginPath(); ctx.arc(0, -15, 92, Math.PI, 0); ctx.fill();

  ctx.fillStyle = '#111';
  ctx.beginPath(); ctx.arc(-32, -5, 9, 0, Math.PI * 2); ctx.arc(32, -5, 9, 0, Math.PI * 2); ctx.fill();

  const worried = o.expr === 'worried';
  ctx.strokeStyle = '#111'; ctx.lineWidth = 7; ctx.lineCap = 'round';
  ctx.beginPath();
  ctx.moveTo(-50, worried ? -28 : -35); ctx.lineTo(-18, worried ? -40 : -38);
  ctx.moveTo(50, worried ? -28 : -35);  ctx.lineTo(18, worried ? -40 : -38);
  ctx.stroke();

  ctx.beginPath();
  if (open > 0.3) {
    ctx.fillStyle = '#7f1d1d';
    ctx.ellipse(0, 45, 22, 14 * open, 0, 0, Math.PI * 2); ctx.fill();
  } else if (o.expr === 'happy' || o.expr === 'laughing') {
    ctx.arc(0, 30, 30, 0, Math.PI); ctx.stroke();
  } else if (worried) {
    ctx.arc(0, 62, 28, Math.PI, 0); ctx.stroke();
  } else {
    ctx.moveTo(-22, 50); ctx.lineTo(22, 50); ctx.stroke();
  }

  if (o.prop && o.prop !== 'none') {
    ctx.save(); ctx.translate(hands.rx, hands.ry); drawProp(o.prop); ctx.restore();
  }
  ctx.restore();
}

function drawCharacters(sc, t) {
  const motion = sc.camera_motion || 'gentle_float';
  const span = Math.max(0.01, sc.end - sc.start);
  const p = Math.min(1, Math.max(0, (t - sc.start) / span));
  let dx = 0, dy = 0, zoom = 1;
  if (motion === 'push_in') zoom = 1 + 0.08 * p;
  else if (motion === 'pull_out') zoom = 1.08 - 0.08 * p;
  else if (motion === 'pan_right') dx = -60 * p;
  else dy = Math.sin(t * 1.5) * 8;

  const closeup = sc.shot_type === 'two_shot_closeup' || sc.shot_type === 'reaction_closeup';
  const baseScale = closeup ? 2.1 : 1.55;
  const hasSecondary = sc.secondary_role && sc.secondary_role !== 'none';

  ctx.save();
  ctx.translate(540 + dx, 0);
  ctx.scale(zoom, zoom);
  ctx.translate(-540, dy);

  const hero = {role: sc.hero_role, pose: sc.hero_pose, expr: sc.hero_expr,
                speaking: sc.hero_speaking, prop: sc.prop_in_hand};
  drawPerson(hero, hasSecondary ? 390 : 540, 1000, baseScale, t,
             sc.hero_speaking ? Math.sin(t * 8) * 5 : 0);

  if (hasSecondary) {
    const sec = {role: sc.secondary_role, pose: 'talking_gesture', expr: sc.secondary_expr,
                 speaking: sc.secondary_speaking, prop: 'none'};
    drawPerson(sec, 760, 1040, baseScale * 0.9, t,
               sc.secondary_speaking ? Math.sin(t * 8 + 1) * 5 : 0);
  }
  ctx.restore();

  if (sc.symbol_badge) {
    ctx.save();
    ctx.fillStyle = '#111827'; ctx.font = 'bold 110px sans-serif'; ctx.textAlign = 'center';
    ctx.fillText(sc.symbol_badge, 880, 420);
    ctx.restore();
  }
}
'''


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
{KERALA_CHAR_JS}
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
  drawCharacters(sc, t);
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


def render_2d_video(story_text, scenes_timing, voice_wav, total_dur, style, test_mode=False):
    os.makedirs(PROJECT_DIR, exist_ok=True)
    total_frames = max(60, int(round(total_dur * FPS)))

    # Gemini plans the scenes in every mode (test mode too).
    # Test mode only falls back to the built-in default scenes if EVERY Gemini model fails.
    try:
        scenes_data = plan_scenes_json(story_text, scenes_timing, style)
    except Exception as e:
        if not test_mode:
            raise
        print("Gemini scene plan failed, using default scenes (test mode):", e)
        tg_send("⚠️ Gemini സീൻ പ്ലാൻ പരാജയപ്പെട്ടു. ടെസ്റ്റ് മോഡിൽ ഡിഫോൾട്ട് സീനുകൾ ഉപയോഗിക്കുന്നു.")
        scenes_data = default_scenes(scenes_timing)

    html_code = build_kerala_puppet_html(scenes_data, total_dur, style=style)
    with open(os.path.join(PROJECT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_code)
    build_render_script(PROJECT_DIR)
    run_ok(f"node render_2d.mjs {total_frames}", cwd=PROJECT_DIR)
    os.makedirs(os.path.dirname(OUTPUT_VIDEO), exist_ok=True)
    run_ok(
        f'ffmpeg -y -framerate {FPS} -i "{PROJECT_DIR}/frames/f%04d.jpg" -i "{voice_wav}" '
        f'-c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 192k -shortest "{OUTPUT_VIDEO}"'
    )
    tg_send_video_for_approval(OUTPUT_VIDEO, f"🎬 2D പ്രിവ്യൂ ({style}) തയ്യാറായി!")
    return OUTPUT_VIDEO


# ----------------------------------------------------------------------------
# QUICK ANIMATION SKILLS (claude-animation-skills-main): spec.json -> build.py -> mp4
# ----------------------------------------------------------------------------
QUICK_SKILLS = ("graph", "map-route", "breakdown", "minimalistic-graphics",
                "low-poly", "minecraft", "kurzgesagt", "dan-koe")


def skill_dir_for(style):
    return os.path.join(SKILLS_DIR, "skills", style)


def ensure_quick_kit():
    """GSAP (cdnjs) and three.js (npm) are fetched by the skills' own setup.sh, once."""
    kit = os.path.join(SKILLS_DIR, "kit")
    gsap = os.path.join(kit, "vendor", "gsap.min.js")
    three = os.path.join(kit, "node_modules", "three")
    if not (os.path.exists(gsap) and os.path.exists(three)):
        tg_send("📦 ആനിമേഷൻ സ്കിൽ കിറ്റ് ഇൻസ്റ്റാൾ ചെയ്യുന്നു (ആദ്യതവണ മാത്രം, കുറച്ചു സമയമെടുക്കും)...")
        run_ok(f'bash "{os.path.join(kit, "setup.sh")}"', timeout=1800)


def build_quick_spec(style, story_text, feedback=""):
    sd = skill_dir_for(style)
    retry_note = ""
    if feedback:
        retry_note = "PREVIOUS ATTEMPT FAILED. Fix this error and return the full spec:\n" + feedback
    skill_md = read_text(os.path.join(sd, "SKILL.md"))
    build_py = read_text(os.path.join(sd, "build.py"))
    prompt = f"""You are writing the spec JSON for the animation skill `{style}`, used for a Malayalam YouTube Short.
Follow SKILL.md and build.py exactly.

RULES:
- Return ONLY one JSON object: the spec. Use only the keys listed in DEFAULTS in build.py. Do not add 'out' or 'template'.
- Every caption, label or text must use Latin letters. The skill's fonts cannot draw Malayalam script. Write short Manglish (Malayalam in Latin letters) or short English that tells the story.
- Respect every length and count limit in check() in build.py.
- Use the story below for the content. Never invent real statistics; numbers should be illustrative.
- Do not ask questions. Just produce the spec.
{retry_note}

=== SKILL.md ===
{skill_md}

=== build.py ===
{build_py}

=== STORY (Malayalam) ===
{story_text}
"""
    raw = gemini_text(prompt, json_mode=True)
    spec = json.loads(raw, strict=False)
    if isinstance(spec, list) and spec and isinstance(spec[0], dict):
        spec = spec[0]
    if not isinstance(spec, dict):
        raise RuntimeError("Gemini did not return a JSON object for the spec")
    return spec


def mux_quick_video(video, voice_wav, out):
    """The skill's animation has its own length; pad the last frame to the voice, then add the voice."""
    vid_dur = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", video], text=True).strip())
    voice_dur = get_audio_duration(voice_wav)
    pad = max(0.0, voice_dur - vid_dur)
    vf = f"tpad=stop_mode=clone:stop_duration={pad:.3f}" if pad > 0.05 else "null"
    run_ok(f'ffmpeg -y -i "{video}" -i "{voice_wav}" -filter_complex "[0:v]{vf}[v]" '
           f'-map "[v]" -map 1:a:0 -c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 192k -shortest "{out}"')


def render_quick_skill(story_text, style, voice_wav, voice_end):
    ensure_quick_kit()
    sd = skill_dir_for(style)
    build_py = os.path.join(sd, "build.py")
    if not os.path.exists(build_py):
        raise RuntimeError(f"skill '{style}' not found at {sd}")
    work = os.path.abspath(os.path.join(WORK_DIR, "quick", style))
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)
    spec_path = os.path.join(work, "story.json")
    anim_mp4 = os.path.join(work, "story.mp4")

    feedback = ""
    for attempt in range(1, 4):
        spec = build_quick_spec(style, story_text, feedback)
        spec.pop("out", None)
        spec.pop("template", None)
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(spec, f, ensure_ascii=False, indent=2)
        if os.path.exists(anim_mp4):
            os.remove(anim_mp4)
        res = run(f'python3 "{build_py}" "{spec_path}"', timeout=1800)
        if res.returncode == 0 and os.path.exists(anim_mp4):
            print(f"quick skill '{style}' built on attempt {attempt}")
            break
        feedback = (res.stdout + res.stderr)[-2000:]
        print(f"quick skill attempt {attempt} failed:\n{feedback[-800:]}")
        if attempt == 3:
            raise RuntimeError(f"'{style}' build failed after 3 attempts:\n{feedback[-1200:]}")

    os.makedirs(os.path.dirname(OUTPUT_VIDEO), exist_ok=True)
    mux_quick_video(anim_mp4, voice_wav, OUTPUT_VIDEO)
    tg_send_video_for_approval(OUTPUT_VIDEO, f"🎬 {style} പ്രിവ്യൂ തയ്യാറായി!\n\nYouTube-ലേക്ക് 'Approve' അമർത്തുക.")
    return OUTPUT_VIDEO


# ----------------------------------------------------------------------------
# PIPELINE
# ----------------------------------------------------------------------------
SUPPORTED_RENDERERS = ("ricks-clips", "kerala-puppet") + QUICK_SKILLS


def _build_sync(story_text, style, custom_audio_path, test_mode):
    story_text = (story_text or "").strip()
    if not story_text:
        raise RuntimeError("സ്ക്രിപ്റ്റ് ശൂന്യമാണ്.")
    if style not in SUPPORTED_RENDERERS:
        tg_send(f"ℹ️ '{style}' സ്റ്റൈൽ ഇതുവരെ ബന്ധിപ്പിച്ചിട്ടില്ല. Kerala Puppet 2D ഉപയോഗിക്കുന്നു.")
        style = "kerala-puppet"

    # NOTE: test mode no longer forces kerala-puppet.
    # Test mode only means: voice = Edge TTS (which is the default in every mode anyway).
    # Gemini is still used for everything else (scene plan, spec, scene files, romanization).

    need_rom = style == "ricks-clips"
    sentences = split_sentences(story_text)
    os.makedirs(WORK_DIR, exist_ok=True)

    if custom_audio_path:
        voice_wav = os.path.join(WORK_DIR, "custom_voice.wav")
        run_ok(f'ffmpeg -y -i "{custom_audio_path}" -ar 44100 -ac 1 "{voice_wav}"')
        total = get_audio_duration(voice_wav)
        romanized = romanize_sentences(sentences) if need_rom else None
        beats, voice_end = beats_from_duration(sentences, total, romanized)
    else:
        key = story_hash(story_text) + ("_rom" if need_rom else "_raw")
        cache = os.path.join(CACHE_DIR, f"story_{key}")
        cache_json = os.path.join(cache, "beats.json")
        cache_wav = os.path.join(cache, "voice.wav")
        if os.path.exists(cache_json) and os.path.exists(cache_wav):
            tg_send("⚡ സേവ് ചെയ്ത വോയ്‌സ് ഉപയോഗിക്കുന്നു.")
            cached = json.load(open(cache_json, encoding="utf-8"))
            beats, voice_end = cached["beats"], cached["voice_end"]
            voice_wav = cache_wav
        else:
            tg_send("🎙️ മലയാളം വോയ്‌സ് തയ്യാറാക്കുന്നു (Edge TTS)...")
            romanized = romanize_sentences(sentences) if need_rom else None
            work = os.path.join(WORK_DIR, "voice")
            shutil.rmtree(work, ignore_errors=True)
            os.makedirs(work, exist_ok=True)
            voice_wav, beats, voice_end = asyncio.run(build_voice_and_beats(sentences, romanized, work))
            os.makedirs(cache, exist_ok=True)
            shutil.copy(voice_wav, cache_wav)
            with open(cache_json, "w", encoding="utf-8") as f:
                json.dump({"beats": beats, "voice_end": voice_end}, f, ensure_ascii=False)
            voice_wav = cache_wav

    if style == "ricks-clips":
        return build_ricks_video(story_text, voice_wav, beats, voice_end)
    if style in QUICK_SKILLS:
        return render_quick_skill(story_text, style, voice_wav, voice_end)

    scenes_timing = [{"index": i, "text": b["text"], "start": b["start"], "end": b["end"],
                      "duration": round(b["end"] - b["start"], 3)} for i, b in enumerate(beats)]
    if os.path.exists(PROJECT_DIR):
        shutil.rmtree(PROJECT_DIR)
    return render_2d_video(story_text, scenes_timing, voice_wav, voice_end, style, test_mode=test_mode)


async def build_video_from_story(story_text, style="ricks-clips", custom_audio_path=None, test_mode=False):
    """Async because telegram_controller.py awaits it. The heavy work runs in a thread."""
    return await asyncio.to_thread(_build_sync, story_text, style, custom_audio_path, test_mode)


def build_ricks_video(story_text, voice_wav, beats, voice_end):
    if not os.path.exists(BASE_STORY_DIR):
        raise RuntimeError(f"Ricks-clips code not found at {CODE_DIR}")
    if not os.path.exists(os.path.join(CODE_DIR, "node_modules")):
        tg_send("📦 Remotion പാക്കേജുകൾ ഇൻസ്റ്റാൾ ചെയ്യുന്നു...")
        run_ok("npm install --no-audit --no-fund", cwd=CODE_DIR, timeout=1200)

    timeline = timeline_ts(beats, voice_end)
    tg_send("🎬 കഥയ്ക്കനുസരിച്ച് സീനും ക്യാരക്ടറുകളും ഉണ്ടാക്കുന്നു...")

    feedback = ""
    for attempt in range(1, 4):
        files = generate_scene_files(beats, feedback)
        write_story_workspace(beats, voice_wav, timeline, files)
        problems = check_story()
        if not problems:
            print(f"Checks passed on attempt {attempt}")
            break
        feedback = "\n\n".join(problems)
        print(f"Attempt {attempt} failed:\n{feedback[:1500]}")
        if attempt == 3:
            tg_send("❌ സീൻ പരിശോധനയിൽ പരാജയപ്പെട്ടു. റെൻഡർ ചെയ്തില്ല.\n\n" + feedback[:3000])
            raise RuntimeError("checks failed after 3 attempts")

    video = render_story(story_text=None, voice_wav=voice_wav, total_dur=voice_end)
    tg_send_video_for_approval(
        video, "🎬 പ്രിവ്യൂ വീഡിയോ തയ്യാറായി!\n\nYouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യാൻ 'Approve' അമർത്തുക.")
    return video