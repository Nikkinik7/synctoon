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

SKILLS_DIR = "cartoon_test/claude-animation-skills-main"
PROJECT_DIR = "cartoon_test/active_2d_short"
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
            files={"video": ("cartoon_2d_preview.mp4", vf, "video/mp4")},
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


async def generate_sentence_audios(story_text, work_dir):
    """Split story into sentences and generate individual TTS audio clips so visuals sync 100% with speech."""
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
    return full_audio, scenes_timing, round(current_t, 3)


def extract_html_code(raw_text):
    m = re.search(r"```(?:html)?\s*\n(.*?)```", raw_text, re.DOTALL)
    if m:
        return m.group(1).strip()
    return raw_text.strip()


def generate_2d_animation_html(story_text, scenes_timing, total_duration):
    # Read Kurzgesagt & Stick-figure skill guidelines from extracted repo if available
    skill_notes = ""
    for rel in ["skills/kurzgesagt/SKILL.md", "skills/stick-figure/SKILL.md"]:
        p = os.path.join(SKILLS_DIR, rel)
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                skill_notes += f"\n--- {rel} ---\n" + f.read()[:2500]

    timing_json = json.dumps(scenes_timing, ensure_ascii=False, indent=2)

    prompt = f"""
You are a master 2D Vector & HTML5 Canvas Animator (Kurzgesagt / clean flat 2D illustration style).
Create a complete, self-contained single-file `index.html` (1080x1920 vertical 9:16 resolution) that animates the Malayalam story below using HTML5 `<canvas>` (2D context) with smooth 30fps deterministic frame rendering!

### CRITICAL TECHNICAL CONTRACT (MUST FOLLOW):
1. Canvas size MUST be `width="1080" height="1920"`, styled with `margin:0; padding:0; overflow:hidden; background:#0f172a;`.
2. Expose an exact global function `window.renderFrame(frameIndex)` (where `fps = 30`, so time `t = frameIndex / 30`). When `window.renderFrame(f)` is called, it synchronously draws the exact state for time `t` onto the 2D canvas. Set `window.ready = true;` once loaded.
3. Match the exact scene timings from `SCENES_TIMING` below (`total_duration = {total_duration}s`, `total_frames = {int(total_duration * 30)}`).
4. **RICH 2D VISUAL STORYTELLING (NO STICK-BOXES, NO EMPTY SCREENS):**
   - Draw rich, layered 2D scenes: sky/wall gradients, indoor/outdoor environments, tables, chairs, trees, clouds, and **every specific prop mentioned in the Malayalam story** (e.g., water glass with water level, clock/board, books, mango tree with yellow mangoes, rain drops, house, etc.) clearly positioned in the frame!
   - Draw expressive 2D cartoon characters with rounded heads, styled hair, expressive eyes (blinking periodically), eyebrows, mouth animating smoothly when speaking, torso with clothing colors, articulated arms/hands holding or pointing at props, and legs/feet firmly planted on the floor/ground (`y` around `1480`–`1580`).
   - Add smooth 2D camera ease (subtle zoom/pan per scene), floating dust/sparkles/rain particles, and clean visual transitions between scenes.
   - Do NOT draw raw Malayalam text overlays on canvas (no broken font boxes); rely purely on rich 2D visual acting, props, and expressions!
5. Ensure zero syntax errors, zero external CDN dependencies (100% offline self-contained JS inside `<script>`), and no `requestAnimationFrame` loops needed (driven directly by `window.renderFrame(f)`).
6. Return ONLY the complete `index.html` code.

### STORY & EXACT SCENE TIMINGS:
{timing_json}

### STYLE INSPIRATION FROM CLAUDE ANIMATION SKILLS:
{skill_notes}
"""
    raw = call_gemini_text(prompt, expect_json=False)
    html = extract_html_code(raw)
    if "window.renderFrame" not in html:
        raise RuntimeError("Generated HTML missing window.renderFrame(f) hook!")
    return html


def build_render_script(project_dir):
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
const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });

page.on('pageerror', (err) => {
  console.error('PAGE_ERROR:', err.message);
  process.exit(1);
});

await page.goto(`http://127.0.0.1:${port}/`, { waitUntil: 'networkidle' });
await page.waitForFunction(() => window.ready === true, { timeout: 15000 });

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


async def build_video_from_story(story_text, custom_audio_path=None):
    if os.path.exists(PROJECT_DIR):
        shutil.rmtree(PROJECT_DIR)
    os.makedirs(PROJECT_DIR, exist_ok=True)

    # 1. Generate sentence-aligned Malayalam voiceover
    send_tg_message("🎙️ മലയാളം വോയിസ്ഓവറും സീൻ ടൈമിംഗും തയ്യാറാക്കുന്നു...")
    if custom_audio_path and os.path.exists(custom_audio_path):
        voice_full = os.path.join(PROJECT_DIR, "voice_full.mp3")
        shutil.copy(custom_audio_path, voice_full)
        total_dur = get_audio_duration(voice_full)
        scenes_timing = [{"index": 0, "text": story_text, "start": 0.0, "end": total_dur, "duration": total_dur}]
    else:
        voice_full, scenes_timing, total_dur = await generate_sentence_audios(story_text, PROJECT_DIR)

    total_frames = max(60, int(round(total_dur * 30)))

    # 2. Generate 2D HTML5 Canvas Animation
    send_tg_message("🎨 2D ആനിമേഷൻ സീനുകളും കഥാപാത്രങ്ങളും പ്രോപ്സുകളും വരയ്ക്കുന്നു...")
    html_code = generate_2d_animation_html(story_text, scenes_timing, total_dur)
    with open(os.path.join(PROJECT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_code)

    # 3. Render 1080x1920 2D frames using Playwright
    build_render_script(PROJECT_DIR)
    send_tg_message(f"🎬 {total_frames} 2D ഫ്രെയിമുകൾ റെൻഡർ ചെയ്യുന്നു (ഏകദേശം 1-2 മിനിറ്റ്)...")
    run_cmd(f"node render_2d.mjs {total_frames}", cwd=PROJECT_DIR)

    # 4. Mix subtle SFX/ambient bed if kit SFX exists, then stitch final MP4
    sfx_pop = os.path.join(SKILLS_DIR, "kit", "public", "sfx", "pop.wav")
    if not os.path.exists(sfx_pop):
        # Search for pop.wav inside extracted skills folder
        for r, _, files in os.walk(SKILLS_DIR):
            if "pop.wav" in files:
                sfx_pop = os.path.join(r, "pop.wav")
                break

    final_audio = voice_full
    if os.path.exists(sfx_pop) and len(scenes_timing) > 1:
        # Place gentle transition pop at each scene change at low volume (25%)
        mixed_audio = os.path.join(PROJECT_DIR, "final_audio.m4a")
        delays = "|".join([str(int(s["start"] * 1000)) for s in scenes_timing[1:]])
        if delays:
            try:
                run_cmd(
                    f'ffmpeg -y -i "{voice_full}" -i "{sfx_pop}" '
                    f'-filter_complex "[1:a]volume=0.25,adelay={delays}[sfx];[0:a][sfx]amix=inputs=2:duration=first:dropout_transition=0[out]" '
                    f'-map "[out]" -c:a aac -b:a 192k "{mixed_audio}"'
                )
                final_audio = mixed_audio
            except Exception as e:
                print("SFX mix skipped:", e)

    run_cmd(
        f'ffmpeg -y -framerate 30 -i "{PROJECT_DIR}/frames/f%04d.jpg" -i "{final_audio}" '
        f'-c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 192k -shortest "{OUTPUT_VIDEO}"'
    )

    send_video_for_approval(
        OUTPUT_VIDEO,
        "🎬 2D ആനിമേഷൻ പ്രിവ്യൂ വീഡിയോ തയ്യാറായി!\n\nYouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യാൻ താഴെ 'Approve' അമർത്തുക, അല്ലെങ്കിൽ മാറ്റങ്ങൾ വരുത്താൻ 'Modify' തിരഞ്ഞെടുക്കുക."
    )
    return OUTPUT_VIDEO
