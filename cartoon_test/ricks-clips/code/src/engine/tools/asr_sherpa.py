#!/usr/bin/env python3
"""Hindi/English phrase transcription WITHOUT huggingface.co (engine v3): sherpa-onnx + Whisper from GitHub releases.
Setup (once):  pip install --break-system-packages sherpa-onnx
               curl -sSL -o m.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-medium.tar.bz2 && tar xjf m.tar.bz2
usage:
  asr_sherpa.py phrases <voice.wav> <model_dir> <out.json> [--lang hi] [--sil -42] [--min 0.12]
      splits the voice at pauses (ffmpeg silencedetect) and transcribes every phrase -> [{s, e, text}]
  asr_sherpa.py span <voice.wav> <model_dir> 27.9-31.2 [28.0-28.7 ...] [--lang hi]
      re-transcribes chosen spans (use on any phrase that looks wrong)
Then write phrases.tsv (start<TAB>end<TAB>Roman Hindi words) by hand from the output, splitting at every inner pause >= 0.1 s,
and run align_phrases.py to get words.json for timeline.py. Note: task is always 'transcribe' (never translate)."""
import sys, os, re, json, subprocess, numpy as np, sherpa_onnx
args = sys.argv[1:]; opt = {}
for k in ('--lang', '--sil', '--min'):
    if k in args: i = args.index(k); opt[k] = args[i + 1]; del args[i:i + 2]
mode, wav, mdir = args[:3]; lang = opt.get('--lang', 'hi')
pre = next(f for f in os.listdir(mdir) if f.endswith('-encoder.int8.onnx')).replace('-encoder.int8.onnx', '')
x = np.frombuffer(subprocess.check_output(['ffmpeg', '-v', 'error', '-i', wav, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-']), np.float32)
rec = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=f'{mdir}/{pre}-encoder.int8.onnx', decoder=f'{mdir}/{pre}-decoder.int8.onnx',
                                                 tokens=f'{mdir}/{pre}-tokens.txt', language=lang, task='transcribe', num_threads=2)
def run(s, e):
    st = rec.create_stream(); st.set_option('max_tokens_per_second', '40')   # without this, Hindi output is cut short
    st.accept_waveform(16000, x[max(0, int(s * 16000)):min(len(x), int(e * 16000))]); rec.decode_stream(st); return st.result.text.strip()
if mode == 'span':
    for sp in args[3:]: s, e = map(float, sp.split('-')); print(f'{s}-{e}: {run(s, e)}', flush=True)
    sys.exit()
out = args[3]; T = len(x) / 16000
log = subprocess.run(['ffmpeg', '-hide_banner', '-i', wav, '-af', f"silencedetect=noise={opt.get('--sil', '-42')}dB:d={opt.get('--min', '0.12')}", '-f', 'null', '-'], capture_output=True, text=True).stderr
st_ = [float(v) for v in re.findall(r'silence_start: ([0-9.]+)', log)]; en_ = [float(v) for v in re.findall(r'silence_end: ([0-9.]+)', log)]
spans, t = [], 0.0
for a, b in zip(st_, en_):
    if a - t > 0.08: spans.append([t, a])
    t = b
if T - t > 0.08: spans.append([t, T])
merged = []
for s in spans:   # whisper dislikes clips under 0.6 s: merge them into a neighbour
    if merged and (s[1] - s[0] < 0.6 or merged[-1][1] - merged[-1][0] < 0.6) and s[1] - merged[-1][0] < 6: merged[-1][1] = s[1]
    else: merged.append(s)
res = []
for s, e in merged:
    txt = run(max(0, s - 0.05), e + 0.05); res.append({'s': round(s, 3), 'e': round(e, 3), 'text': txt}); print(f'{s:6.2f}-{e:6.2f}  {txt}', flush=True)
json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1)
