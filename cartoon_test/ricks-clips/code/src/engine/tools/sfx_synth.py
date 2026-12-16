#!/usr/bin/env python3
"""ENGINE tool: build the bundled sound-effect library (public/sfx/*.wav) from code - no downloads, no licences.
usage: python3 sfx_synth.py [out_dir=public/sfx] [--list]
Soft, rounded cartoon SFX made to sit UNDER a voice: no harsh highs, short tails, clean starts/ends (no clicks).
Every file is levelled the same way (active-part RMS ~ -20 dBFS, peak <= -3 dBFS), so a cue volume of 0.20-0.30
in sfx.ts means the same loudness for every sound (~10-14 dB under the voice).
Your own licensed SFX can live next to them (public/sfx/<name>.wav) - level them with --level <file.wav>."""
import sys, os, wave
import numpy as np
from scipy import signal

SR = 44100
rng = np.random.default_rng(7)
t_ = lambda d: np.arange(int(SR * d)) / SR

def env(n, a=0.005, r=0.1, curve=4.0):
    """attack (s) then exponential-ish release over the rest; a and r in seconds"""
    e = np.ones(n); na = max(1, int(a * SR)); e[:na] = np.linspace(0, 1, na) ** 2
    nr = max(1, n - na); x = np.linspace(0, 1, nr); e[na:] = np.exp(-curve * x) * (1 - x) ** 0.5
    return e
def edge(x, fi=0.002, fo=0.02):
    """click-free start/end"""
    x = x.copy(); a, b = max(1, int(fi * SR)), max(1, int(fo * SR))
    x[:a] *= np.linspace(0, 1, a); x[-b:] *= np.linspace(1, 0, b) ** 2; return x
def bp(x, lo, hi, order=2): return signal.sosfilt(signal.butter(order, [lo, hi], 'bandpass', fs=SR, output='sos'), x)
def lp(x, f, order=2): return signal.sosfilt(signal.butter(order, f, 'lowpass', fs=SR, output='sos'), x)
def hp(x, f, order=2): return signal.sosfilt(signal.butter(order, f, 'highpass', fs=SR, output='sos'), x)
def noise(d): return rng.standard_normal(int(SR * d))
def sweep_filter(x, f0, f1, q=1.2, steps=64):
    """band-pass whose centre glides f0 -> f1 (log), block-wise with crossfaded blocks"""
    n = len(x); out = np.zeros(n); blk = n // steps + 1
    fs = np.geomspace(f0, f1, steps)
    for i, fc in enumerate(fs):
        a, b = i * blk, min(n, (i + 1) * blk + blk)
        if a >= n: break
        lo, hi = fc / (1 + 1 / q), min(fc * (1 + 1 / q), SR / 2 - 100)
        y = bp(x[max(0, a - blk):b], lo, hi)[(a - max(0, a - blk)):]
        w = np.ones(len(y)); k = min(blk, len(y)); w[-k:] = np.linspace(1, 0, k) if b < n else 1
        if i > 0: w[:min(blk, len(y))] *= np.linspace(0, 1, min(blk, len(y)))
        out[a:a + len(y)] += y * w
    return out
def tone(f, d, partials=((1, 1),), decay=6.0, a=0.003):
    t = t_(d); x = sum(g * np.sin(2 * np.pi * f * m * t) * np.exp(-decay * m ** 0.5 * t) for m, g in partials)
    return x * np.minimum(1, t / a)
def bell(f, d=1.2, decay=4.0):
    # inharmonic bell partials (soft): fundamental strongest, highs decay fast
    P = ((1, 1.0), (2.0, 0.35), (2.76, 0.25), (4.07, 0.12), (5.4, 0.06))
    t = t_(d); x = sum(g * np.sin(2 * np.pi * f * m * t + m) * np.exp(-decay * m * t) for m, g in P)
    return x * np.minimum(1, t / 0.002)
def glide(f0, f1, d, shape=2.0):
    t = t_(d); u = (t / d) ** (1 / shape); f = f0 * (f1 / f0) ** u
    return np.sin(2 * np.pi * np.cumsum(f) / SR)
def pad(x, d): y = np.zeros(int(SR * d)); y[:min(len(x), len(y))] = x[:len(y)]; return y
def mix(*parts):
    n = max(int(off * SR) + len(p) for off, p in parts); y = np.zeros(n)
    for off, p in parts: o = int(off * SR); y[o:o + len(p)] += p
    return y

# ---------------- the library ----------------
def whoosh(d=0.55, f0=300, f1=2400, peak=0.45):
    x = sweep_filter(noise(d), f0, f1, q=1.5); t = t_(d)
    e = np.where(t < peak * d, (t / (peak * d)) ** 2, np.exp(-5 * (t - peak * d) / d)); return lp(x * e, 6000)
def S():
    s = {}
    s['whoosh'] = whoosh()                                             # whip pan / fast camera travel
    s['whoosh_soft'] = whoosh(0.8, 200, 1400, 0.5)                     # slow travel / transition
    s['swish'] = whoosh(0.28, 900, 3500, 0.35)                         # small fast move (hand, card, phone)
    r = sweep_filter(noise(1.3), 250, 3000, 2.0) * np.linspace(0, 1, int(SR * 1.3)) ** 2.2
    s['riser'] = lp(r + 0.25 * glide(180, 520, 1.3, 1.0) * np.linspace(0, 1, int(SR * 1.3)) ** 2, 5000)  # tension before the turn
    p = glide(900, 260, 0.09, 0.6) * env(int(SR * 0.09), 0.004, 0.09, 3)
    s['pop'] = lp(pad(p, 0.14), 5000)                                  # something appears
    s['pop_soft'] = lp(pad(glide(600, 220, 0.11, 0.6) * env(int(SR * 0.11), 0.004, 0.11, 3), 0.16), 3000)
    c = bp(noise(0.03), 1800, 5000) * env(int(SR * 0.03), 0.0005, 0.03, 8) + 0.4 * tone(2400, 0.03, decay=120)
    s['click'] = pad(c, 0.06)                                          # UI tap / button
    tk = bp(noise(0.05), 2500, 6000) * env(int(SR * 0.05), 0.0005, 0.05, 10) + 0.5 * tone(3200, 0.05, decay=150)
    s['tick'] = pad(tk, 0.09)                                          # clock / counter step
    s['ding'] = bell(1320, 1.3, 3.0)                                   # idea / realisation / "correct"
    s['chime_up'] = mix((0, bell(880, 0.9, 4)), (0.11, bell(1320, 1.1, 3.5)))        # success / good outcome
    s['chime_down'] = mix((0, bell(990, 0.9, 4)), (0.13, bell(660, 1.1, 3.5)))        # bad outcome / oops
    th = glide(120, 45, 0.35, 0.5) * env(int(SR * 0.35), 0.002, 0.35, 5) + 0.3 * lp(noise(0.35), 400) * env(int(SR * 0.35), 0.001, 0.1, 12)
    s['thud'] = lp(th, 1200)                                           # landing / heavy drop / kick
    im = glide(90, 38, 0.6, 0.6) * env(int(SR * 0.6), 0.002, 0.6, 4) + 0.5 * lp(noise(0.6), 900) * env(int(SR * 0.6), 0.001, 0.25, 9)
    s['impact'] = lp(im, 2000)                                         # big hit / reveal slam (use rarely)
    coin = lambda f: (bell(f, 0.45, 9) + 0.5 * pad(bell(f * 1.5, 0.35, 12), 0.45)) * 0.8
    s['coin'] = coin(2100)                                             # one coin
    s['coins'] = mix((0, coin(2100)), (0.07, coin(2350) * 0.8), (0.15, coin(1950) * 0.7), (0.21, coin(2500) * 0.5))
    s['cash'] = mix((0, bp(noise(0.08), 800, 3000) * env(int(SR * 0.08), 0.001, 0.08, 6) * 0.6), (0.06, bell(1760, 1.0, 4.5)), (0.08, bell(2217, 0.9, 5) * 0.7))  # cha-ching
    sh = bp(noise(0.12), 1200, 6000) * env(int(SR * 0.12), 0.0005, 0.12, 10)
    s['shutter'] = mix((0, sh), (0.07, sh * 0.6))                      # camera flash
    pr = np.concatenate([bp(noise(0.06), 1500, 7000) * env(int(SR * 0.06), 0.004, 0.06, 4) * g for g in (0.7, 1.0, 0.5, 0.8)])
    s['paper'] = lp(pr, 7000)                                          # newspaper / document
    t = t_(0.55); f = 220 * (1 + 0.5 * np.exp(-6 * t) * np.sin(2 * np.pi * 14 * t)) * (1 + 0.6 * t)
    s['boing'] = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(t), 0.003, 0.55, 3)  # cartoon spring / bounce
    t = t_(0.42); bz = signal.sawtooth(2 * np.pi * 140 * t) + signal.sawtooth(2 * np.pi * 147 * t)
    s['buzz_wrong'] = lp(bz, 900) * env(len(t), 0.01, 0.42, 1.5) * 0.6  # wrong answer / mistake
    s['shop_bell'] = mix((0, bell(2637, 1.0, 4.5)), (0.12, bell(2637, 0.9, 5) * 0.6), (0.22, bell(2960, 0.8, 6) * 0.4))  # shop door
    t = t_(0.5); hn = signal.sawtooth(2 * np.pi * 392 * t) + 0.8 * signal.sawtooth(2 * np.pi * 494 * t)
    s['car_horn'] = lp(hn, 1800) * np.minimum(1, t / 0.02) * np.minimum(1, (0.5 - t) / 0.06) * 0.5   # old car horn
    ty = mix(*[(0.075 * i + rng.uniform(0, 0.02), bp(noise(0.03), 1500, 5000) * env(int(SR * 0.03), 0.0005, 0.03, 9) * rng.uniform(0.5, 1)) for i in range(6)])
    s['type'] = ty                                                     # typing on a keyboard / phone
    st = lp(noise(0.2), 700) * env(int(SR * 0.2), 0.001, 0.2, 14) + 0.6 * glide(160, 70, 0.2, 0.5) * env(int(SR * 0.2), 0.001, 0.2, 10)
    s['stamp'] = st                                                    # rubber stamp / approval / "DENIED"
    s['slide'] = lp(bp(noise(0.35), 300, 2500) * np.sin(np.pi * t_(0.35) / 0.35) ** 1.5, 3000)  # card / paper sliding in
    return s

def level(x):
    x = edge(np.asarray(x, float)); x -= x.mean()
    a = np.abs(x); act = x[a > a.max() * 0.05] if a.max() > 0 else x
    rms = np.sqrt(np.mean(act ** 2)) + 1e-12
    x *= 10 ** (-20 / 20) / rms                     # active-part RMS -20 dBFS
    pk = np.abs(x).max()
    if pk > 10 ** (-3 / 20): x *= 10 ** (-3 / 20) / pk   # peak <= -3 dBFS
    return x
def write(path, x):
    y = (np.clip(x, -1, 1) * 32767).astype('<i2')
    with wave.open(path, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(y.tobytes())
def read(path):
    import subprocess
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'])
    return np.frombuffer(raw, '<i2').astype(float) / 32768

if __name__ == '__main__':
    a = sys.argv[1:]
    if '--level' in a:   # level a user's own SFX file the same way, in place (writes 44.1 kHz mono wav)
        for p in a[a.index('--level') + 1:]: write(os.path.splitext(p)[0] + '.wav', level(read(p))); print('levelled', p)
        sys.exit()
    out = next((x for x in a if not x.startswith('--')), 'public/sfx'); os.makedirs(out, exist_ok=True)
    lib = S()
    for k, x in lib.items():
        write(os.path.join(out, k + '.wav'), level(x))
        if '--list' in a: print(f'{k:12s} {len(x) / SR:5.2f} s')
    print(f'{len(lib)} sfx -> {out}')
