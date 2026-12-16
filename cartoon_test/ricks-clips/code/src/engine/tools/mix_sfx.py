#!/usr/bin/env python3
"""Mix SFX under the untouched voice: every cue's active-part RMS = RATIO x the voice's active-part RMS.
usage: mix_sfx.py voice.wav cues.json public/sfx out.wav 0.30 <video seconds + 0.05>   (engine v3; voice samples are left untouched)"""
import sys, json, numpy as np, subprocess
voice, cues, sd, out, ratio, dur = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]), float(sys.argv[6])
SR = 48000
def load(p): return np.frombuffer(subprocess.check_output(['ffmpeg', '-v', 'error', '-i', p, '-ac', '2', '-ar', str(SR), '-f', 'f32le', '-']), np.float32).reshape(-1, 2).copy()
def active_rms(x):
    m = x.mean(1); hop = 480; n = len(m) // hop; e = np.sqrt((m[:n * hop].reshape(n, hop) ** 2).mean(1))
    a = e[e > e.max() * 10 ** (-30 / 20)]; return np.sqrt((a ** 2).mean())
V = load(voice); N = int(round(dur * SR)); mix = np.zeros((N, 2), np.float32); mix[:len(V)] += V[:N]
vr = active_rms(V); print('voice active RMS', round(20 * np.log10(vr), 2), 'dBFS')
cache = {}
for c in json.load(open(cues)):
    x = cache.get(c['s'])
    if x is None: x = load(f"{sd}/{c['s']}.wav"); x *= ratio * vr / active_rms(x); cache[c['s']] = x
    i = int(round(c['t'] * SR)); j = min(N, i + len(x)); mix[i:j] += x[:j - i]
pk = np.abs(mix).max(); print('mix peak', round(20 * np.log10(pk), 2), 'dBFS')
if pk > 0.98: print('WARNING peak near clipping')
# voice samples untouched: write float wav
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'pcm_f32le', out], input=mix.tobytes(), check=True)
print('wrote', out, len(json.load(open(cues))), 'cues at', ratio, 'x voice')
