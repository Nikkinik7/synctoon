#!/usr/bin/env python3
"""ENGINE tool: last check of a RENDERED video before it goes to the user (picture stability + sync + sound).
usage: python3 final_check.py <render.mp4> <voice.wav> [--flash 3.2,7.9] [--master out.mp4]
  --flash   real seconds of intentional white flashes (takes.ts FLASHES) - not reported as flicker
  --master  also write a copy mastered to -14 LUFS / -1.5 dBTP (gain only, picture copied untouched -> sync unchanged)
Reports (FAIL = must fix before delivery, warn = look at it):
  SYNC      the voice inside the render is offset from the original voice by > 20 ms        (FAIL)
  LENGTH    render length differs from the voice by more than ~0.6 s                        (FAIL)
  FLICKER   the whole frame brightness jumps for 1-2 frames and comes back (not a cut/flash) (FAIL)
  SHIMMER   one area of the frame blinks on/off again and again (shadow acne, z-fighting)   (FAIL if >= 6 blinks)
  STUTTER   an exact duplicate frame in the middle of motion (a dropped/held frame)         (FAIL)
  BLACK     a black frame that is not the very first / last frame                           (FAIL)
  LOUD      integrated loudness / true peak far from the -14 LUFS / -1 dBTP master target    (warn; --master fixes)"""
import sys, subprocess, json, numpy as np

a = sys.argv[1:]
if len(a) < 2: print(__doc__); sys.exit(2)
src, voice = a[0], a[1]
flashes = [float(x) for x in a[a.index('--flash') + 1].split(',')] if '--flash' in a else []
master = a[a.index('--master') + 1] if '--master' in a else None
FAIL, WARN = [], []

def probe(p, k):
    return float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', f'format={k}', '-of', 'csv=p=0', p]).decode().strip())
def pcm(p, sr=8000, secs=None):
    cmd = ['ffmpeg', '-v', 'error', '-i', p] + (['-t', str(secs)] if secs else []) + ['-vn', '-ac', '1', '-ar', str(sr), '-f', 's16le', '-']
    r = subprocess.run(cmd, capture_output=True)
    return np.frombuffer(r.stdout, '<i2').astype(np.float32) / 32768 if r.returncode == 0 else np.zeros(0, np.float32)

# ---------- length + sync ----------
dv, dr = probe(voice, 'duration'), probe(src, 'duration')
if abs(dr - dv) > 0.6: FAIL.append(f'LENGTH render {dr:.2f} s vs voice {dv:.2f} s')
sr = 8000; A = pcm(src, sr, 30); B = pcm(voice, sr, 30); n = min(len(A), len(B))
if len(A) == 0: FAIL.append('SYNC the render has no audio track'); sync_line = 'no audio'
elif n > sr:
    A, B = A[:n] - A[:n].mean(), B[:n] - B[:n].mean()
    N = 1 << int(np.ceil(np.log2(2 * n)))
    xc = np.fft.irfft(np.fft.rfft(A, N) * np.conj(np.fft.rfft(B, N)), N)
    lag = int(np.argmax(np.concatenate([xc[-sr // 2:], xc[:sr // 2]]))) - sr // 2   # search +-0.5 s
    off = lag / sr * 1000
    corr = float(np.max(xc) / (np.linalg.norm(A) * np.linalg.norm(B) + 1e-9))
    if corr < 0.3: FAIL.append(f'SYNC the voice is not found in the render (similarity {corr:.2f}) - wrong voice file, or AUDIO.voice not set?')
    elif abs(off) > 20: FAIL.append(f'SYNC voice offset {off:+.0f} ms (similarity {corr:.2f})')
    sync_line = f'voice sync offset {off:+.0f} ms (similarity {corr:.2f})'
else:
    sync_line = 'voice too short to measure sync'; WARN.append('SYNC could not measure')

# ---------- picture: per-frame luma, 8x8 grid ----------
fps = 30; W, H = 72, 128
p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', src, '-vf', f'fps={fps},scale={W}:{H}', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'], stdout=subprocess.PIPE)
fr = []
while True:
    b = p.stdout.read(W * H)
    if len(b) < W * H: break
    fr.append(np.frombuffer(b, np.uint8).astype(np.float32).reshape(H, W))
F = np.array(fr); nF = len(F)
Y = F.mean(axis=(1, 2))
G = F.reshape(nF, 8, H // 8, 8, W // 8).mean(axis=(2, 4))          # 8x8 cells
D = np.abs(np.diff(F, axis=0)).mean(axis=(1, 2))                     # frame-to-frame change
cut = np.zeros(nF, bool); cut[1:] = D > 28                           # hard cuts (whole picture changes)
near_flash = lambda i: any(abs(i / fps - t) < 0.2 for t in flashes)
flick = set()
for i in range(1, nF - 1):   # whole-frame brightness spike: up and back down (A B A), not a cut, not a flash
    j, k = Y[i] - Y[i - 1], Y[i] - Y[i + 1]
    if abs(j) > 6 and abs(k) > 6 and np.sign(j) == np.sign(k) and abs(Y[i + 1] - Y[i - 1]) < 2.5 and not near_flash(i) and not (cut[i] and cut[i + 1] and D[i] > 60):
        flick.add(i); FAIL.append(f'FLICKER frame {i} ({i / fps:.2f} s): brightness {Y[i - 1]:.0f} -> {Y[i]:.0f} -> {Y[i + 1]:.0f}'
                                  ' - look at the frame; a broken/tiled frame = render glitch -> re-render with --concurrency=1')
blink = np.zeros((8, 8), int); first = {}
for i in range(1, nF - 1):   # local blink: one cell flips and returns while the frame around it is steady
    if cut[i] or cut[i + 1] or near_flash(i) or i in flick: continue
    a_, b_, c_ = G[i - 1], G[i], G[i + 1]
    m = (np.abs(b_ - a_) > 10) & (np.abs(b_ - c_) > 10) & (np.abs(c_ - a_) < 3) & (np.sign(b_ - a_) == np.sign(b_ - c_))
    if m.sum() > 16: continue   # a large part of the frame changed = motion, not a local blink
    for (r, c) in zip(*np.nonzero(m)): blink[r, c] += 1; first.setdefault((r, c), i)
hot = sorted(((blink[r, c], r, c, i) for (r, c), i in first.items() if blink[r, c] >= 3), reverse=True)
for b, r, c, i in hot[:6]:
    (FAIL if b >= 6 else WARN).append(f'SHIMMER area row {r + 1}/8 col {c + 1}/8 blinks {b}x (first at {i / fps:.2f} s) - shadow acne / z-fighting / popping prop?')
for i in range(2, nF - 2):   # exact duplicate frame between moving frames = a held / dropped frame (stutter)
    if D[i - 1] < 0.05 and D[i - 2] > 1.0 and D[i] > 1.0: FAIL.append(f'STUTTER frame {i} ({i / fps:.2f} s) repeats the previous frame mid-motion')
for i in range(1, nF - 1):
    if Y[i] < 3 and not near_flash(i): FAIL.append(f'BLACK frame {i} ({i / fps:.2f} s)')

# ---------- loudness ----------
def lufs(p):
    o = subprocess.run(['ffmpeg', '-nostats', '-i', p, '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'], capture_output=True, text=True).stderr
    return json.loads(o[o.rindex('{'):o.rindex('}') + 1])
L = lufs(src) if len(A) else {'input_i': '-70', 'input_tp': '-70'}; I, TP = float(L['input_i']), float(L['input_tp'])
if len(A) and abs(I + 14) > 2 or TP > -0.5: WARN.append(f'LOUD integrated {I:.1f} LUFS, true peak {TP:.1f} dBTP (target -14 / <= -1) - use --master')
if master and len(A):
    flt = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={L['input_i']}:measured_TP={L['input_tp']}:measured_LRA={L['input_lra']}:"
           f"measured_thresh={L['input_thresh']}:offset={L['target_offset']}:linear=true")
    subprocess.check_call(['ffmpeg', '-v', 'error', '-y', '-i', src, '-c:v', 'copy', '-af', flt, '-ar', '48000', '-c:a', 'aac', '-b:a', '192k', master])
    M = lufs(master); print(f'mastered -> {master}: {float(M["input_i"]):.1f} LUFS, {float(M["input_tp"]):.1f} dBTP')

print(f'render {dr:.2f} s · voice {dv:.2f} s · {nF} frames · {sync_line} · {I:.1f} LUFS / {TP:.1f} dBTP')
for x in FAIL: print('FAIL ', x)
for x in WARN: print('warn ', x)
print(f"\nFINAL CHECK: {'PASS' if not FAIL else 'FAIL'}  fails={len(FAIL)} warnings={len(WARN)}")
sys.exit(1 if FAIL else 0)
