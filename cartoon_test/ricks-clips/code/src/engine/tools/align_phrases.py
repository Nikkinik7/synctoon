#!/usr/bin/env python3
"""Phrase spans (from pause detection + Whisper) -> word timings.
Inside a phrase, words get time in proportion to their syllables; every inner boundary then snaps to the quietest
10 ms frame within +-0.12 s (word gaps / stop closures). usage: align_phrases.py phrases.tsv voice.wav words.json   (engine v3; numbers spoken long are weighted in NUM)"""
import sys, re, json, subprocess, numpy as np
tsv, wav, out = sys.argv[1:4]
x = np.frombuffer(subprocess.check_output(['ffmpeg', '-v', 'error', '-i', wav, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-']), np.float32)
hop = 160; n = len(x) // hop
db = 20 * np.log10(np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(1)) + 1e-9)
db = np.convolve(db, np.ones(3) / 3, 'same')
NUM = {'18': 3, '1976': 6, '20': 1, '300': 2, '100': 1, '30': 1, '1994': 6, '2003': 4}
def syl(w):
    k = re.sub(r"[^a-z0-9]", '', w.lower())
    if k in NUM: return NUM[k]
    return max(1, len(re.findall(r'[aeiouy]+', k)))
W = []
for line in open(tsv):
    if not line.strip(): continue
    s, e, text = line.rstrip('\n').split('\t'); s, e = float(s), float(e)
    # trim the span to the voiced part (energy above -45 dB)
    i0, i1 = int(s * 100), min(n - 1, int(e * 100))
    seg = np.where(db[i0:i1] > -45)[0]
    if len(seg): s, e = (i0 + seg[0]) / 100, (i0 + seg[-1] + 1) / 100
    toks = text.split(); wt = np.array([syl(t) for t in toks], float)
    b = s + (e - s) * np.concatenate([[0], np.cumsum(wt)]) / wt.sum()
    for k in range(1, len(toks)):
        lo, hi = max(int((b[k] - 0.1) * 100), int((b[k - 1] + 0.1) * 100)), min(int((b[k] + 0.1) * 100), int((b[k + 1] - 0.1) * 100))
        if hi > lo:
            j = lo + int(np.argmin(db[lo:hi]))
            if db[j] < db[int(b[k] * 100)] - 4: b[k] = j / 100
    for k, t in enumerate(toks):
        W.append({'w': t, 's': round(float(b[k]), 3), 'e': round(float(b[k + 1]), 3), 'p': 0.9})
json.dump(W, open(out, 'w'), ensure_ascii=False, indent=0)
open(out.replace('.json', '.txt'), 'w').write(' '.join(w['w'] for w in W) + '\n')
print(len(W), 'words', W[0], W[-1])
