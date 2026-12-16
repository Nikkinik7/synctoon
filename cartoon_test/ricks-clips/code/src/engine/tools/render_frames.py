#!/usr/bin/env python3
"""Resumable sandbox render (engine v3). Renders the missing frames of [a, b] as JPEGs in sub-chunks, so a sandbox restart
loses at most one sub-chunk. Run two workers on separate ranges (2-core sandbox), from the studio root:
  VIDEO=<id> npx remotion bundle src/index.ts --out-dir ~/bundle_<id>        # keep the bundle OUTSIDE /tmp
  python3 src/engine/tools/render_frames.py ~/bundle_<id> out/frames_<v> 0 1299 &
  python3 src/engine/tools/render_frames.py ~/bundle_<id> out/frames_<v> 1300 2598 &
Poll in the foreground (sleep <= 9.5 min) until both print 'complete'. ~2.6 s/frame/worker at 1080x1920.
Re-render a range after a fix: delete those frames, re-bundle, run a worker on that range."""
import sys, os, re, subprocess, time
bundle, D, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]); ch = int(sys.argv[5]) if len(sys.argv) > 5 else 120
os.makedirs(D, exist_ok=True)
def have():
    s = set()
    for n in os.listdir(D):
        m = re.fullmatch(r'element-0*(\d+)\.jpeg', n)
        if m and os.path.getsize(os.path.join(D, n)) > 1000: s.add(int(m.group(1)))
    return s
while True:
    H = have(); miss = [f for f in range(a, b + 1) if f not in H]
    if not miss: print('worker', a, b, 'complete', time.strftime('%T'), flush=True); break
    s = miss[0]; e = s
    while e + 1 <= b and e + 1 - s < ch and (e + 1) not in H: e += 1
    t = time.time()
    r = subprocess.run(['npx', 'remotion', 'render', bundle, 'Video', D, '--sequence', '--image-format=jpeg', '--jpeg-quality=94', '--concurrency=1', '--gl=swangle',
                        '--browser-executable=/usr/bin/google-chrome', f'--frames={s}-{e}', '--timeout=600000', '--log=error'], capture_output=True, text=True)
    print(f'{time.strftime("%T")} frames {s}-{e} rc={r.returncode} {time.time() - t:.0f}s', (r.stderr or '')[-300:].strip(), flush=True)
    if r.returncode != 0: time.sleep(5)
