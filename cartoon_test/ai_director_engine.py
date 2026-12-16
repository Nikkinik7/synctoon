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

    models = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-pro"]
    errors = []

    for attempt in range(2):
        for model in models:
            for idx, key in enumerate(keys, 1):
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.5,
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
            [{"text": "🎭 Change Animation Style", "callback_data": "set_style:stick-figure"}]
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


def plan_scenes_json(story_text, scenes_timing, style):
    """Have Gemini output structured scene choreography JSON instead of raw pixel coordinates."""
    prompt = f"""
You are a 2D Animation Director. Convert each timed Malayalam sentence into a structured visual scene plan for a 1080x1920 vertical 2D animation.
Return ONLY valid JSON with a `"scenes"` array matching the exact count and `start`/`end` times of the input sentences.

### AVAILABLE OPTIONS:
- `setting`: `"classroom"` | `"living_room"` | `"village_day"` | `"garden_mango"` | `"rainy_road"` | `"night_sky"`
- `camera`: `"wide"` | `"medium_push"` | `"close_hero"` | `"pan_left_to_right"`
- `hero_role`: `"teacher"` | `"elder"` | `"young_man"` | `"boy"` | `"woman"`
- `hero_pose`: `"explaining"` | `"holding_prop"` | `"thinking"` | `"happy_wave"` | `"walking"`
- `hero_expr`: `"neutral"` | `"happy"` | `"surprised"` | `"serious"` | `"thinking"`
- `hero_speaking`: `true` or `false`
- `prop_in_hand`: `"none"` | `"water_glass"` | `"book"` | `"mango"` | `"umbrella"` | `"phone"` | `"bag"` | `"clock"`
- `secondary_character`: `"none"` | `"students"` | `"boy"` | `"elder"` | `"friend"`
- `secondary_expr`: `"neutral"` | `"curious"` | `"happy"` | `"surprised"`
- `symbol_badge`: `""` | `"?"` | `"!"` | `"100g"` | `"1h"` | `"idea"` (NO text words, ONLY short icons/numbers)

### INPUT TIMED SENTENCES:
{json.dumps(scenes_timing, ensure_ascii=False, indent=2)}

### OUTPUT SCHEMA:
{{
  "scenes": [
    {{
      "start": 0.0,
      "end": 4.5,
      "setting": "classroom",
      "camera": "medium_push",
      "hero_role": "teacher",
      "hero_pose": "explaining",
      "hero_expr": "serious",
      "hero_speaking": true,
      "prop_in_hand": "none",
      "secondary_character": "students",
      "secondary_expr": "curious",
      "symbol_badge": ""
    }}
  ]
}}
"""
    raw = call_gemini_text(prompt, expect_json=True)
    parsed = json.loads(raw)
    scenes = parsed.get("scenes", [])
    if not scenes:
        raise RuntimeError("Gemini returned empty scenes JSON")
    # Ensure exact start/end continuity
    for i, sc in enumerate(scenes):
        if i < len(scenes_timing):
            sc["start"] = scenes_timing[i]["start"]
            sc["end"] = scenes_timing[i]["end"]
    return scenes


def build_connected_2d_html(scenes_data, total_duration, style="kurzgesagt"):
    """Deterministic, connected 2D vector/stick-figure engine with zero floating limbs and smooth 30fps motion."""
    scenes_json = json.dumps(scenes_data, ensure_ascii=False)
    is_stick = (style == "stick-figure")
    is_dankoe = (style == "dan-koe")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #e0f2fe; }}
  canvas {{ position: fixed; top: 0; left: 0; width: 1080px; height: 1920px; display: block; }}
</style>
</head>
<body>
<canvas id="c" width="1080" height="1920"></canvas>
<script>
const SCENES = {scenes_json};
const TOTAL_DUR = {total_duration};
const IS_STICK = {"true" if is_stick else "false"};
const IS_DANKOE = {"true" if is_dankoe else "false"};

const canvas = document.getElementById('c');
const ctx = canvas.getContext('2d');

function lerp(a, b, t) {{ return a + (b - a) * t; }}
function clamp(v, a, b) {{ return Math.max(a, Math.min(b, v)); }}
function easeInOut(t) {{ return t < 0.5 ? 2*t*t : 1 - Math.pow(-2*t + 2, 2)/2; }}

function drawProp(type, x, y, t) {{
  ctx.save();
  ctx.translate(x, y);
  if (type === 'water_glass') {{
    // Glass body
    ctx.fillStyle = 'rgba(224, 242, 254, 0.75)';
    ctx.strokeStyle = IS_DANKOE ? '#f8fafc' : '#0284c7';
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(-34, -75); ctx.lineTo(34, -75);
    ctx.lineTo(26, 45); ctx.lineTo(-26, 45);
    ctx.closePath();
    ctx.fill(); ctx.stroke();
    // Animated water slosh inside glass
    const slosh = Math.sin(t * 5) * 4;
    ctx.fillStyle = IS_DANKOE ? '#f59e0b' : '#38bdf8';
    ctx.beginPath();
    ctx.moveTo(-29, -12 + slosh);
    ctx.lineTo(29, -12 - slosh);
    ctx.lineTo(24, 42);
    ctx.lineTo(-24, 42);
    ctx.closePath();
    ctx.fill();
  }} else if (type === 'book') {{
    ctx.fillStyle = IS_DANKOE ? '#f59e0b' : '#ef4444';
    ctx.strokeStyle = '#1e293b';
    ctx.lineWidth = 4;
    ctx.fillRect(-45, -35, 90, 65);
    ctx.strokeRect(-45, -35, 90, 65);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(-38, -28, 34, 51);
    ctx.fillRect(4, -28, 34, 51);
  }} else if (type === 'mango') {{
    ctx.fillStyle = IS_DANKOE ? '#f59e0b' : '#facc15';
    ctx.strokeStyle = '#ca8a04';
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.ellipse(0, 0, 28, 38, 0.3, 0, Math.PI * 2);
    ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#16a34a';
    ctx.beginPath();
    ctx.ellipse(10, -38, 16, 7, -0.5, 0, Math.PI * 2);
    ctx.fill();
  }} else if (type === 'umbrella') {{
    ctx.strokeStyle = '#1e293b'; ctx.lineWidth = 6;
    ctx.beginPath(); ctx.moveTo(0, 40); ctx.lineTo(0, -70); ctx.stroke();
    ctx.fillStyle = IS_DANKOE ? '#f59e0b' : '#e11d48';
    ctx.beginPath(); ctx.arc(0, -70, 85, Math.PI, 0); ctx.fill();
  }} else if (type === 'phone') {{
    ctx.fillStyle = '#1e293b';
    ctx.beginPath(); ctx.roundRect(-22, -42, 44, 84, 8); ctx.fill();
    ctx.fillStyle = '#38bdf8';
    ctx.fillRect(-17, -33, 34, 62);
  }} else if (type === 'clock') {{
    ctx.fillStyle = '#ffffff'; ctx.strokeStyle = '#1e293b'; ctx.lineWidth = 5;
    ctx.beginPath(); ctx.arc(0, 0, 42, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, -24);
    ctx.moveTo(0, 0); ctx.lineTo(Math.cos(t*2)*20, Math.sin(t*2)*20); ctx.stroke();
  }}
  ctx.restore();
}}

function drawCharacter(opts) {{
  const {{ x, y, scale, role, pose, expr, speaking, prop, t, facing }} = opts;
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale * (facing || 1), scale);

  const breath = Math.sin(t * 3.2) * 4;
  const walkBob = pose === 'walking' ? Math.abs(Math.sin(t * 7)) * 14 : 0;
  ctx.translate(0, -walkBob);

  // Palette by role
  let shirt = '#2563eb', pants = '#1e293b', skin = '#fcd34d', hair = '#1e293b';
  if (role === 'elder') {{ hair = '#e2e8f0'; shirt = '#fef3c7'; pants = '#f8fafc'; }}
  else if (role === 'boy') {{ shirt = '#10b981'; pants = '#92400e'; }}
  else if (role === 'woman') {{ shirt = '#ec4899'; pants = '#7c3aed'; }}
  else if (role === 'teacher') {{ shirt = '#1d4ed8'; pants = '#0f172a'; }}

  if (IS_DANKOE) {{ shirt = '#171717'; pants = '#171717'; skin = '#f8fafc'; hair = '#f8fafc'; }}

  // 1. LEGS (grounded at y=0, hip at y=-190)
  const hipY = -190;
  const stride = pose === 'walking' ? Math.sin(t * 7) * 38 : 0;
  ctx.strokeStyle = IS_STICK || IS_DANKOE ? (IS_DANKOE ? '#f8fafc' : '#0f172a') : pants;
  ctx.lineWidth = IS_STICK ? 12 : 28;
  ctx.lineCap = 'round';
  // Left leg
  ctx.beginPath(); ctx.moveTo(-22, hipY); ctx.lineTo(-26 - stride, -8); ctx.stroke();
  // Right leg
  ctx.beginPath(); ctx.moveTo(22, hipY); ctx.lineTo(26 + stride, -8); ctx.stroke();
  // Shoes
  ctx.fillStyle = IS_DANKOE ? '#f59e0b' : '#334155';
  ctx.beginPath(); ctx.ellipse(-26 - stride, -4, 22, 10, 0, 0, Math.PI*2); ctx.fill();
  ctx.beginPath(); ctx.ellipse(26 + stride, -4, 22, 10, 0, 0, Math.PI*2); ctx.fill();

  // 2. TORSO (connected directly from hipY=-190 to shoulderY=-370)
  const shoulderY = -370 + breath;
  if (IS_STICK) {{
    ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 14;
    ctx.beginPath(); ctx.moveTo(0, hipY); ctx.lineTo(0, shoulderY); ctx.stroke();
  }} else {{
    ctx.fillStyle = shirt;
    ctx.strokeStyle = IS_DANKOE ? '#f8fafc' : '#0f172a';
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.roundRect(-58, shoulderY, 116, hipY - shoulderY + 10, 26);
    ctx.fill();
    if (IS_DANKOE) ctx.stroke();
    if (role === 'teacher' && !IS_DANKOE) {{
      // Tie
      ctx.fillStyle = '#ef4444';
      ctx.beginPath(); ctx.moveTo(0, shoulderY + 12); ctx.lineTo(-10, shoulderY + 95); ctx.lineTo(0, shoulderY + 112); ctx.lineTo(10, shoulderY + 95); ctx.closePath(); ctx.fill();
    }}
  }}

  // 3. NECK (connects torso at shoulderY to head at headY=-455 — ZERO GAP!)
  const headY = -455 + breath;
  ctx.fillStyle = IS_STICK ? '#ffffff' : skin;
  ctx.fillRect(-14, headY + 45, 28, shoulderY - (headY + 45) + 12);

  // 4. HEAD
  ctx.fillStyle = IS_STICK ? '#ffffff' : skin;
  ctx.strokeStyle = IS_DANKOE ? '#f8fafc' : '#0f172a';
  ctx.lineWidth = 6;
  ctx.beginPath();
  ctx.arc(0, headY, 64, 0, Math.PI * 2);
  ctx.fill(); ctx.stroke();

  // Hair
  if (!IS_STICK) {{
    ctx.fillStyle = hair;
    ctx.beginPath();
    ctx.arc(0, headY - 12, 65, Math.PI * 1.05, Math.PI * 1.95);
    ctx.fill();
  }}

  // Eyes (blink every 3.5 seconds)
  const blinking = (t % 3.5) > 3.35;
  ctx.fillStyle = IS_DANKOE ? '#0a0a0a' : '#0f172a';
  if (blinking) {{
    ctx.lineWidth = 5;
    ctx.beginPath(); ctx.moveTo(-28, headY - 6); ctx.lineTo(-12, headY - 6);
    ctx.moveTo(12, headY - 6); ctx.lineTo(28, headY - 6); ctx.stroke();
  }} else {{
    ctx.beginPath(); ctx.arc(-20, headY - 8, 7, 0, Math.PI*2); ctx.fill();
    ctx.beginPath(); ctx.arc(20, headY - 8, 7, 0, Math.PI*2); ctx.fill();
    // Glasses for teacher/elder
    if (role === 'teacher' || role === 'elder') {{
      ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 4;
      ctx.strokeRect(-35, headY - 21, 28, 24);
      ctx.strokeRect(7, headY - 21, 28, 24);
      ctx.beginPath(); ctx.moveTo(-7, headY - 10); ctx.lineTo(7, headY - 10); ctx.stroke();
    }}
  }}

  // Eyebrows
  ctx.strokeStyle = '#0f172a'; ctx.lineWidth = 5;
  const browTilt = expr === 'serious' ? 6 : (expr === 'surprised' ? -8 : 0);
  ctx.beginPath();
  ctx.moveTo(-32, headY - 26 - browTilt); ctx.lineTo(-10, headY - 26 + browTilt);
  ctx.moveTo(10, headY - 26 + browTilt); ctx.lineTo(32, headY - 26 - browTilt);
  ctx.stroke();

  // Mouth (animated lip-sync when speaking)
  ctx.fillStyle = '#be123c';
  ctx.strokeStyle = '#0f172a';
  ctx.lineWidth = 4;
  if (speaking) {{
    const open = 6 + Math.abs(Math.sin(t * 14)) * 14;
    ctx.beginPath(); ctx.ellipse(0, headY + 26, 16, open, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
  }} else if (expr === 'happy') {{
    ctx.beginPath(); ctx.arc(0, headY + 20, 18, 0.1 * Math.PI, 0.9 * Math.PI); ctx.stroke();
  }} else {{
    ctx.beginPath(); ctx.moveTo(-14, headY + 26); ctx.lineTo(14, headY + 26); ctx.stroke();
  }}

  // 5. CONNECTED ARMS & HANDS (attached directly at shoulderY + 18)
  const armBaseY = shoulderY + 18;
  const gesture = Math.sin(t * 4.5) * 22;
  ctx.strokeStyle = IS_STICK || IS_DANKOE ? (IS_DANKOE ? '#f8fafc' : '#0f172a') : shirt;
  ctx.lineWidth = IS_STICK ? 11 : 22;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';

  // Left arm (explaining gesture)
  const lElbowX = -82, lElbowY = armBaseY + 55;
  const lHandX = pose === 'explaining' ? -115 : -78;
  const lHandY = pose === 'explaining' ? armBaseY - 10 + gesture : armBaseY + 115;
  ctx.beginPath(); ctx.moveTo(-50, armBaseY); ctx.lineTo(lElbowX, lElbowY); ctx.lineTo(lHandX, lHandY); ctx.stroke();
  ctx.fillStyle = IS_STICK ? '#ffffff' : skin;
  ctx.beginPath(); ctx.arc(lHandX, lHandY, 14, 0, Math.PI * 2); ctx.fill();

  // Right arm (holds prop clearly to the side, NEVER blocking face!)
  const holding = (prop && prop !== 'none') || pose === 'holding_prop';
  const rElbowX = 85, rElbowY = armBaseY + 50;
  const rHandX = holding ? 145 : 82;
  const rHandY = holding ? armBaseY - 25 + Math.sin(t * 3) * 8 : armBaseY + 115;
  ctx.beginPath(); ctx.moveTo(50, armBaseY); ctx.lineTo(rElbowX, rElbowY); ctx.lineTo(rHandX, rHandY); ctx.stroke();
  ctx.fillStyle = IS_STICK ? '#ffffff' : skin;
  ctx.beginPath(); ctx.arc(rHandX, rHandY, 14, 0, Math.PI * 2); ctx.fill();

  // Draw held prop attached directly to Right Hand
  if (prop && prop !== 'none') {{
    ctx.save();
    ctx.scale(facing || 1, 1);
    drawProp(prop, rHandX * (facing || 1), rHandY - 35, t);
    ctx.restore();
  }}

  ctx.restore();
}}

function drawBackground(setting, t) {{
  if (IS_DANKOE) {{
    ctx.fillStyle = '#0a0a0a';
    ctx.fillRect(0, 0, 1080, 1920);
    ctx.strokeStyle = '#262626'; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(0, 1520); ctx.lineTo(1080, 1520); ctx.stroke();
    return;
  }}

  if (setting === 'classroom') {{
    const g = ctx.createLinearGradient(0, 0, 0, 1520);
    g.addColorStop(0, '#fef9c3'); g.addColorStop(1, '#fde68a');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1520);
    // Floor
    ctx.fillStyle = '#92400e'; ctx.fillRect(0, 1520, 1080, 400);
    // Window
    ctx.fillStyle = '#bae6fd'; ctx.fillRect(90, 260, 210, 320);
    ctx.strokeStyle = '#ffffff'; ctx.lineWidth = 10; ctx.strokeRect(90, 260, 210, 320);
    // Clean Blackboard (no messy text)
    ctx.fillStyle = '#1e293b'; ctx.beginPath(); ctx.roundRect(350, 250, 640, 340, 18); ctx.fill();
    ctx.strokeStyle = '#b45309'; ctx.lineWidth = 14; ctx.stroke();
  }} else if (setting === 'garden_mango' || setting === 'village_day') {{
    const g = ctx.createLinearGradient(0, 0, 0, 1520);
    g.addColorStop(0, '#38bdf8'); g.addColorStop(1, '#e0f2fe');
    ctx.fillStyle = g; ctx.fillRect(0, 0, 1080, 1520);
    // Sun & drifting clouds
    ctx.fillStyle = '#fde047'; ctx.beginPath(); ctx.arc(880, 240, 85, 0, Math.PI*2); ctx.fill();
    const cx = (t * 25) % 1200 - 100;
    ctx.fillStyle = 'rgba(255,255,255,0.9)';
    ctx.beginPath(); ctx.arc(cx, 320, 55, 0, Math.PI*2); ctx.arc(cx+55, 310, 70, 0, Math.PI*2); ctx.arc(cx+115, 325, 50, 0, Math.PI*2); ctx.fill();
    // Hills & Grass
    ctx.fillStyle = '#4ade80'; ctx.beginPath(); ctx.arc(280, 1540, 460, Math.PI, 0); ctx.fill();
    ctx.fillStyle = '#22c55e'; ctx.fillRect(0, 1500, 1080, 420);
    // Mango tree on right
    ctx.fillStyle = '#78350f'; ctx.fillRect(830, 920, 65, 600);
    ctx.fillStyle = '#15803d'; ctx.beginPath(); ctx.arc(860, 840, 190, 0, Math.PI*2); ctx.fill();
    drawProp('mango', 780, 860, t);
    drawProp('mango', 910, 820, t + 1);
  }} else if (setting === 'rainy_road') {{
    ctx.fillStyle = '#64748b'; ctx.fillRect(0, 0, 1080, 1520);
    ctx.fillStyle = '#334155'; ctx.fillRect(0, 1520, 1080, 400);
    // Animated raindrops
    ctx.strokeStyle = 'rgba(186, 230, 253, 0.7)'; ctx.lineWidth = 4;
    for (let i = 0; i < 45; i++) {{
      const rx = (i * 97 + t * 120) % 1080;
      const ry = (i * 151 + t * 950) % 1520;
      ctx.beginPath(); ctx.moveTo(rx, ry); ctx.lineTo(rx - 8, ry + 28); ctx.stroke();
    }}
  }} else if (setting === 'night_sky') {{
    ctx.fillStyle = '#0f172a'; ctx.fillRect(0, 0, 1080, 1520);
    ctx.fillStyle = '#1e293b'; ctx.fillRect(0, 1520, 1080, 400);
    ctx.fillStyle = '#fef08a'; ctx.beginPath(); ctx.arc(850, 260, 70, 0, Math.PI*2); ctx.fill();
  }} else {{
    // Warm living room
    ctx.fillStyle = '#ffedd5'; ctx.fillRect(0, 0, 1080, 1520);
    ctx.fillStyle = '#9a3412'; ctx.fillRect(0, 1520, 1080, 400);
  }}
}}

window.renderFrame = function(frameIndex) {{
  const t = frameIndex / 30;
  let sc = SCENES[0] || {{
    start: 0, end: TOTAL_DUR, setting: 'classroom', camera: 'medium_push',
    hero_role: 'teacher', hero_pose: 'explaining', hero_expr: 'happy',
    hero_speaking: true, prop_in_hand: 'none', secondary_character: 'none'
  }};
  for (let i = 0; i < SCENES.length; i++) {{
    if (t >= SCENES[i].start && t <= SCENES[i].end + 0.05) {{
      sc = SCENES[i];
      break;
    }}
  }}

  const dur = Math.max(0.5, (sc.end || TOTAL_DUR) - (sc.start || 0));
  const localP = clamp((t - (sc.start || 0)) / dur, 0, 1);

  ctx.save();
  // Smooth camera zoom/pan per scene so every frame has cinematic life
  let zoom = 1.0, panX = 0, panY = 0;
  if (sc.camera === 'medium_push') {{
    zoom = lerp(1.0, 1.08, easeInOut(localP));
    panY = lerp(0, -40, easeInOut(localP));
  }} else if (sc.camera === 'close_hero') {{
    zoom = lerp(1.12, 1.22, easeInOut(localP));
    panY = -90;
  }} else if (sc.camera === 'pan_left_to_right') {{
    zoom = 1.05;
    panX = lerp(35, -35, easeInOut(localP));
  }}

  ctx.translate(540 + panX, 960 + panY);
  ctx.scale(zoom, zoom);
  ctx.translate(-540, -960);

  drawBackground(sc.setting, t);

  // Secondary characters (grounded on floor y=1530)
  if (sc.secondary_character === 'students') {{
    drawCharacter({{ x: 240, y: 1560, scale: 0.92, role: 'boy', pose: 'neutral', expr: sc.secondary_expr || 'curious', speaking: false, prop: 'none', t, facing: 1 }});
    drawCharacter({{ x: 840, y: 1560, scale: 0.92, role: 'woman', pose: 'neutral', expr: sc.secondary_expr || 'curious', speaking: false, prop: 'none', t: t + 0.7, facing: -1 }});
  }} else if (sc.secondary_character && sc.secondary_character !== 'none') {{
    drawCharacter({{ x: 790, y: 1540, scale: 1.05, role: sc.secondary_character, pose: 'neutral', expr: sc.secondary_expr || 'happy', speaking: false, prop: 'none', t: t + 0.5, facing: -1 }});
  }}

  // Hero character (grounded at y=1535, center-left when secondary character is present)
  const heroX = (sc.secondary_character && sc.secondary_character !== 'none' && sc.secondary_character !== 'students') ? 340 : 510;
  drawCharacter({{
    x: heroX,
    y: 1535,
    scale: 1.25,
    role: sc.hero_role || 'teacher',
    pose: sc.hero_pose || 'explaining',
    expr: sc.hero_expr || 'happy',
    speaking: Boolean(sc.hero_speaking),
    prop: sc.prop_in_hand || 'none',
    t,
    facing: 1
  }});

  // Clean symbol badge above hero if specified
  if (sc.symbol_badge) {{
    const bob = Math.sin(t * 5) * 8;
    ctx.fillStyle = '#ffffff';
    ctx.strokeStyle = '#0f172a';
    ctx.lineWidth = 5;
    ctx.beginPath(); ctx.arc(heroX + 130, 820 + bob, 48, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#0f172a';
    ctx.font = 'bold 42px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(sc.symbol_badge, heroX + 130, 822 + bob);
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


async def build_video_from_story(story_text, custom_audio_path=None, style="kurzgesagt"):
    if os.path.exists(PROJECT_DIR):
        shutil.rmtree(PROJECT_DIR)
    os.makedirs(PROJECT_DIR, exist_ok=True)

    send_tg_message(f"🎙️ മലയാളം വോയിസ്ഓവറും സീൻ ടൈമിംഗും തയ്യാറാക്കുന്നു (Style: {style})...")
    if custom_audio_path and os.path.exists(custom_audio_path):
        voice_full = os.path.join(PROJECT_DIR, "voice_full.mp3")
        shutil.copy(custom_audio_path, voice_full)
        total_dur = get_audio_duration(voice_full)
        scenes_timing = [{"index": 0, "text": story_text, "start": 0.0, "end": total_dur, "duration": total_dur}]
    else:
        voice_full, scenes_timing, total_dur = await generate_sentence_audios(story_text, PROJECT_DIR)

    total_frames = max(60, int(round(total_dur * 30)))

    send_tg_message(f"🎨 '{style}' 2D ആനിമേഷൻ സീനുകളും ക്യാരക്ടറുകളും തയ്യാറാക്കുന്നു...")
    scenes_data = plan_scenes_json(story_text, scenes_timing, style)
    html_code = build_connected_2d_html(scenes_data, total_dur, style=style)
    with open(os.path.join(PROJECT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html_code)

    build_render_script(PROJECT_DIR)
    send_tg_message(f"🎬 {total_frames} 2D ഫ്രെയിമുകൾ റെൻഡർ ചെയ്യുന്നു (ഏകദേശം 1-2 മിനിറ്റ്)...")
    run_cmd(f"node render_2d.mjs {total_frames}", cwd=PROJECT_DIR)

    sfx_pop = os.path.join(SKILLS_DIR, "kit", "public", "sfx", "pop.wav")
    if not os.path.exists(sfx_pop):
        for r, _, files in os.walk(SKILLS_DIR):
            if "pop.wav" in files:
                sfx_pop = os.path.join(r, "pop.wav")
                break

    final_audio = voice_full
    if os.path.exists(sfx_pop) and len(scenes_timing) > 1:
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
        f"🎬 2D ആനിമേഷൻ പ്രിവ്യൂ ({style}) തയ്യാറായി!\n\nYouTube-ലേക്ക് അപ്‌ലോഡ് ചെയ്യാൻ 'Approve' അമർത്തുക."
    )
    return OUTPUT_VIDEO
