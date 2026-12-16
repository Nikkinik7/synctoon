# Reference code — a working mini studio (Three.js + @react-three/fiber + Remotion, TypeScript)
Tested: installs, type-checks, passes the checkers and renders the example video.

## Run it
1. Install Node.js (LTS) from nodejs.org.
2. Mac: double-click `render.command` (installs once, runs the checks, asks LIGHT: Lite / Full / Both, renders to `out/`).
   Any OS: `npm install` → `npm run gates` → `npm run still` (one frame, Lite) / `npm run still:full` → `npm run preview` / `npm run preview:full`.
   Windows: set the light with `set REMOTION_LOOK=full` before the npx command.
3. Edit live: `npm run studio`.
Rendering happens on your own computer (fast). Don't render on a cloud machine.

## Make your own video
Copy `src/videos/01_example` to `src/videos/02_my_story`, then edit:
timeline.ts (words + shots; generated from your voice with `src/engine/tools/timeline.py`), stage.ts (who stands where),
takes.ts (camera), set.tsx (which sets/props), look.ts (story mood), sfx.ts (sound effects). Then run render.command and pick it.
From a voiceover: see `../references/09_VOICEOVER_CAPTIONS_SFX.md` (transcribe → Roman Hindi if Hindi → timeline → sfx) and `../references/10_STABILITY.md`.

| path | what |
|---|---|
| src/engine/chars/charparts.ts | 20 characters (LOOKS, SHAPES), body parts, faces, 16 expressions |
| src/engine/chars/rig.tsx | character rig: poses, walk, grips (cart handle), carrying, gaze, mouth |
| src/engine/kits/grocery/store.tsx | grocery interior + shop front + shopping cart + extras |
| src/engine/kits/downtown/* | 1930s street block (28 shops), cars, parking meters, street clock |
| src/engine/look/draw.ts | procedural textures (brick, tiles, wallpaper, signs, labels, coins, clock…) |
| src/engine/look/look.ts, premium.ts, ink.ts | Premium light + colour (Lite): sun shadows over the whole frame, grade, sunsets, AO (off on faces), outlines |
| src/engine/chars_full/* | Full light: sun-following ball face shading, brush line weight, wedge brows, black glasses (swapped in when REMOTION_LOOK=full) |
| src/engine/render/Video.tsx | Render: lights, post chain (AO > bloom > ink > lens > tone > colour > grade > grain), captions |
| src/engine/core/* | clock (shots/words → frames), staging (paths, cars, seats, auto-gaze) |
| src/engine/camera/* | framing solver + continuous camera "takes" |
| src/engine/check/* | logic checker, framing checker, hard gates |
| src/engine/tools/* | timeline.py (voice words → timeline), sheet.py (contact sheets), align.py, sbs.py |
| src/engine/tools/transcribe.py | user voiceover → levelled voice.wav (gain only) + Whisper word timings (words.json), optional script spelling fix |
| src/engine/tools/roman_hindi.py | Hindi words → Roman Hindi captions (draft → review → apply), timings unchanged |
| src/engine/tools/sfx_synth.py | builds the SFX library public/sfx/*.wav (or levels your own SFX files) |
| src/engine/tools/final_check.py | rendered video: voice sync, length, flicker, shimmer, stutter, black frames, loudness (+ optional -14 LUFS master) |
| src/engine/audio/* | sfx_api.ts (cue type + helpers), SfxTrack.tsx (plays the story's sfx.ts at 0.20-0.30) |
| src/engine/check/check_stability.ts, check_av.ts | stability gates (CAMJUMP POP SNAP) + caption/SFX gates, run by gates.ts |
| src/videos/<id>/sfx.ts | the story's sound-effect cues |

Light tiers: see `../references/08_PREMIUM_LIGHT.md`.

## Engine v3 additions (from the Lal Bihari "Mritak" video)
- `src/engine/kits/india/` - Azamgarh (U.P.) set: bazaar row with the tehsil office, notice board, milestone, chai stall, Lal Bihari's house, field and hut, tehsil record-room interior (desk, files, ceiling fan), award hall. `indiaData.ts` = layout + solids, `azamgarh.tsx` = `<Azamgarh/>` (static) + `<IndiaProps fx f/>` (story props driven by `stage().fx`: stamps, files, money, rulebook, nameplate, letter, form, bier, poster, ballot, banner, counter, trophy, calendars).
- Indian cast in `chars` and `chars_full`: `lalbihari`, `chacha`, `babu`, `patni`, `gramin1`-`gramin6`; new outfits `kurta` (optional `jacket` = Nehru jacket) and `saree`.
- `render/Video.tsx`: `export const STORE_FX = false` in a story's `look.ts` turns off the grocery-store lamp glows and light shafts; a stage extra `'sepia'` tints the frame (flashbacks).
- Sandbox tools in `src/engine/tools/`: `asr_sherpa.py` (transcription without huggingface.co), `align_phrases.py` (phrases -> word timings), `render_frames.py` (resumable two-worker JPEG render), `sfx_dump.ts` + `mix_sfx.py` (SFX at 30 % of the voice, voice untouched), `assemble.py` (frames + audio -> MP4).
- `src/videos/02_mritak/` - the full worked example (Hindi voiceover, 22 beats, 16 takes, 36 SFX). Its voice file is not included: put a voice at `public/viraj/voice.wav` (or change `AUDIO` in `set.tsx`) before rendering it.
