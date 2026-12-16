#!/usr/bin/env python3
"""ENGINE tool: the user's voiceover -> word timings (words.json) for timeline.py. The voice is the master clock:
nothing here trims, speeds up or re-times the audio - captions and animation follow the voice exactly as recorded.

usage:
  python3 transcribe.py prep  <user_voice.(wav|mp3|m4a)> <public/<id>/voice.wav>
        level the voice to -16 LUFS by GAIN ONLY (two-pass linear loudnorm), 48 kHz. Same length, same timing.
  python3 transcribe.py words <voice.wav> <words.json> [--lang auto|en|hi] [--model small|medium|large-v3|<dir>] [--script script.txt]
        Whisper (faster-whisper, else openai-whisper) with word timestamps, task=transcribe (never translate).
        auto: English -> English words; Hindi (or Urdu, which Whisper confuses with Hindi) -> re-run as Hindi.
        --script: the user's own script (Latin letters; [shot] markers are ignored). Fixes Whisper's spelling of
                  words that were heard slightly wrong while KEEPING Whisper's timings. Big differences are only
                  reported (the voice may have ad-libbed - the voice wins, captions must say what is SPOKEN).
  writes words.json  [{"w","s","e","p"}...]   words.meta.json  {"lang","model","needs_roman","low_conf":[...]}
         words.txt   the plain transcript (read it; listen where low_conf words are)
Hindi: Whisper usually writes Devanagari -> next run roman_hindi.py (captions must be Roman Hindi)."""
import sys, os, re, json, subprocess, difflib

def run(cmd): return subprocess.run(cmd, capture_output=True, text=True)
def dur(p): return float(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p]).decode())

def prep(src, dst):
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    o = run(['ffmpeg', '-nostats', '-i', src, '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-']).stderr
    L = json.loads(o[o.rindex('{'):o.rindex('}') + 1])
    flt = (f"loudnorm=I=-16:TP=-1.5:LRA=11:measured_I={L['input_i']}:measured_TP={L['input_tp']}:measured_LRA={L['input_lra']}:"
           f"measured_thresh={L['input_thresh']}:offset={L['target_offset']}:linear=true")
    subprocess.check_call(['ffmpeg', '-v', 'error', '-y', '-i', src, '-af', flt, '-ar', '48000', '-c:a', 'pcm_s16le', dst])
    a, b = dur(src), dur(dst)
    print(f'voice {L["input_i"]} LUFS -> -16 LUFS (gain only) · {a:.3f} s -> {b:.3f} s')
    if abs(a - b) > 0.03: print('WARNING: length changed - check the file'); sys.exit(1)

DEVA = re.compile(r'[ऀ-ॿ]')
URDU = re.compile(r'[؀-ۿ]')
norm = lambda s: re.sub(r"[^a-z0-9']", '', s.lower())

def whisper(path, lang, model):
    """returns (words [(w, s, e, p)], detected language)"""
    try:
        from faster_whisper import WhisperModel
        m = WhisperModel(model, device='auto', compute_type='int8')
        segs, info = m.transcribe(path, language=lang, task='transcribe', word_timestamps=True, beam_size=5,
                                  condition_on_previous_text=False, vad_filter=False)
        W = [(w.word.strip(), w.start, w.end, w.probability) for s in segs for w in (s.words or []) if w.word.strip()]
        return W, info.language
    except ImportError:
        import whisper as ow
        m = ow.load_model(model)
        r = m.transcribe(path, language=lang, task='transcribe', word_timestamps=True, condition_on_previous_text=False)
        W = [(w['word'].strip(), w['start'], w['end'], w.get('probability', 1.0)) for s in r['segments'] for w in s.get('words', []) if w['word'].strip()]
        return W, r.get('language', lang)

def fix_with_script(W, script):
    """replace Whisper's spelling by the script's where they are the same words (small differences); keep timings"""
    toks = [t for t in script.split() if not re.fullmatch(r'\[\w+\]', t)]
    a, b = [norm(w[0]) for w in W], [norm(t) for t in toks]
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False); out, report = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == 'equal':
            out += [(toks[j], *W[i][1:]) for i, j in zip(range(i1, i2), range(j1, j2))]
        elif op == 'replace' and (i2 - i1) <= 3 and (j2 - j1) <= 3:
            s, e = W[i1][1], W[i2 - 1][2]; n = j2 - j1; L = [len(norm(t)) or 1 for t in toks[j1:j2]]; acc = s
            for k, t in enumerate(toks[j1:j2]):   # spread the heard span over the script words by letter count
                d = (e - s) * L[k] / sum(L); out.append((t, round(acc, 3), round(acc + d, 3), min(w[3] for w in W[i1:i2]))); acc += d
            report.append(f'  fixed  {" ".join(w[0] for w in W[i1:i2])!r} -> {" ".join(toks[j1:j2])!r} @ {s:.2f}s')
        else:   # insert/delete or a big block: the audio is the truth -> keep what was heard, flag it
            out += W[i1:i2]
            if i2 > i1 or j2 > j1:
                report.append(f'  CHECK  heard {" ".join(w[0] for w in W[i1:i2])!r} vs script {" ".join(toks[j1:j2])!r}'
                              f' @ {W[i1][1] if i1 < len(W) else W[-1][2]:.2f}s  (kept what was heard - listen and decide)')
    return out, report

if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) < 3 or a[0] not in ('prep', 'words'): print(__doc__); sys.exit(2)
    if a[0] == 'prep': prep(a[1], a[2]); sys.exit()
    voice, out = a[1], a[2]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    lang, model = opt('--lang', 'auto'), opt('--model', 'medium')
    try:
        W, det = whisper(voice, None if lang == 'auto' else lang, model)
    except ImportError:
        print('No Whisper here. pip install faster-whisper (or openai-whisper). The model downloads from huggingface.co on first use;'
              '\nif the sandbox blocks it, run this same command on your own computer, or allow huggingface.co for this sandbox.'); sys.exit(3)
    joined = ' '.join(w[0] for w in W)
    if lang == 'auto' and (det in ('hi', 'ur') or URDU.search(joined)):   # Whisper often labels Hindi speech as Urdu
        W, det = whisper(voice, 'hi', model); det = 'hi'; joined = ' '.join(w[0] for w in W)
    rep = []
    if '--script' in a:
        sc = open(opt('--script')).read()
        if DEVA.search(joined) and not DEVA.search(sc): print('script is in Latin letters but the words are Devanagari: run roman_hindi.py first, then --script there')
        else: W, rep = fix_with_script(W, sc)
    words = [{'w': w, 's': round(s, 3), 'e': round(max(e, s + 0.02), 3), 'p': round(float(p), 3)} for w, s, e, p in W]
    low = [f"{x['w']} @{x['s']:.2f}s ({x['p']:.2f})" for x in words if x['p'] < 0.5]
    meta = {'lang': det, 'model': model, 'needs_roman': bool(DEVA.search(joined) or URDU.search(joined)), 'low_conf': low, 'script_fixes': rep}
    json.dump(words, open(out, 'w'), ensure_ascii=False, indent=0)
    base = os.path.splitext(out)[0]
    json.dump(meta, open(base + '.meta.json', 'w'), ensure_ascii=False, indent=1)
    open(base + '.txt', 'w').write(' '.join(x['w'] for x in words) + '\n')
    print(f"{len(words)} words · language {det} · {'NEEDS ROMAN HINDI -> roman_hindi.py' if meta['needs_roman'] else 'Latin letters ok'}"
          f" · {len(low)} low-confidence words")
    for r in rep: print(r)
    if low: print('  listen to:', ', '.join(low[:20]) + (' ...' if len(low) > 20 else ''))
