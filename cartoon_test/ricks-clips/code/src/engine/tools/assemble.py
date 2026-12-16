#!/usr/bin/env python3
"""Frames (element-N.jpeg, mixed zero padding) + audio -> MP4 (h264 crf 16, yuv420p, 30 fps, AAC 320k). engine v3
usage: assemble.py <frames_dir> <audio.wav> <out.mp4> <total_frames>"""
import os, re, sys, subprocess, tempfile
D, audio, out, total = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
M = {int(re.fullmatch(r'element-0*(\d+)\.jpeg', n).group(1)): n for n in os.listdir(D) if n.endswith('.jpeg')}
miss = [f for f in range(total) if f not in M]
if miss: print('MISSING', len(miss), miss[:10]); sys.exit(1)
L = tempfile.mkdtemp()
for f in range(total): os.symlink(os.path.abspath(os.path.join(D, M[f])), os.path.join(L, f'{f:05d}.jpg'))
subprocess.check_call(['ffmpeg', '-v', 'error', '-y', '-framerate', '30', '-i', f'{L}/%05d.jpg', '-i', audio, '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'medium', '-crf', '16',
                       '-pix_fmt', 'yuv420p', '-movflags', '+faststart', '-c:a', 'aac', '-b:a', '320k', '-t', f'{total / 30:.4f}', out])
print('wrote', out)
