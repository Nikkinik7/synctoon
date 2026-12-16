---
name: "ricks-clips"
description: "Ricks-clips - make viral-style 2D-character / 3D-world animated story shorts (YouTube Shorts, TikTok, Reels) with Claude, Three.js and Remotion, including turning a user's voiceover (English or Hindi) into a finished, perfectly synced video with word-synced captions (English, or Roman Hindi for Hindi audio) and subtle sound effects. Use when someone wants to plan, script, build, check or improve an animated short, or sends a voiceover / audio file to animate — story formula, 20 ready characters, grocery-store and 1930s-downtown sets, camera rules, agent team, logic/framing/stability checkers, caption + SFX pipeline and a version workflow. Use it even if they only say \"make a video from this audio\", \"Ricks clips\" or \"animate my voiceover\"."
---

# Ricks-clips

A starter kit from a real 2-video project (a 1930s shopping-cart story and a parking-meter story).
It gets you to roughly 80% of a finished short on day one; your own taste and the last round of fixes do the rest.

## Saved defaults: don't ask, just build
The user has already made these choices. Do not ask about them again. When a voiceover arrives, start building straight away and only stop for something that truly cannot be guessed. Say in one line which defaults you used.
- **Voice = master, untouched.** No trimming, pause removal, speed change, re-ordering or denoising. Only gain levelling (`transcribe.py prep`); confirm the length is unchanged and the level changed by under 0.1 dB. The user usually sends an already-cleaned file.
- **Story = the voiceover.** Plan the beats from the transcript and go straight to the shot plan; no script questions. If the story is set outside the kit's 1930s America, build matching sets, outfits and Roman-script signs in the kit's style. For India, reuse `kits/india` (Azamgarh town row, tehsil office, record room, field, award hall) and the Indian cast (`lalbihari`, `chacha`, `babu`, `patni`, `gramin1`-`gramin6`; `kurta` / `saree` outfits). Never draw real politicians or other real public figures; show them through posters, ballots or text.
- **Captions:** Hindi voice → Roman Hindi (as people type it in comments, numbers as digits); English voice → English. House style unchanged.
- **Render:** in the cloud sandbox, final 1080x1920 at 30 fps, with `tools/render_frames.py` (see Sandbox recipes). Do not offer `render.command`.
- **Light:** Lite.
- **Sound effects:** each cue at **30 % of the voiceover's level** (SFX active RMS = 0.30 × voice active RMS, done by `tools/mix_sfx.py`). Keep them sparse: about one every 2–3 s (roughly 30–40 in a 90 s video). Every cue starts on the **exact frame its action appears on screen**; take times from the stage/fx keyframes and the camera cut frames, never from the spoken word. Whooshes only on scene cuts (start 0.12 s before the cut), not on every camera move. No sound over something that isn't visible (off-screen landings, tiny background details, pure "tension" risers).
- **SFX changes after delivery:** never re-render the video. Edit `sfx.ts`, run `tools/sfx_dump.ts` and `tools/mix_sfx.py`, mux the new audio onto the existing video stream (`ffmpeg -i old.mp4 -i mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 320k`), and re-run `final_check.py`.
- **Deliver** the MP4 once final checks pass, with a short summary and one natural next step.

## Sandbox recipes (engine v3, learned on `videos/02_mritak`)
- **Word timings when huggingface.co is blocked:** use `tools/asr_sherpa.py` (sherpa-onnx + Whisper medium from GitHub releases; setup is in its header). The `phrases` mode splits the voice at pauses and transcribes each phrase. Use the `span` mode on any phrase that looks wrong. Write `phrases.tsv` (start, end, Roman Hindi words), split again at every inner pause ≥ 0.1 s, then run `tools/align_phrases.py` to get `words.json` for `timeline.py`. Example: `videos/02_mritak/source/`.
- **Rendering survives restarts:** `tools/render_frames.py` renders a JPEG image sequence in resumable sub-chunks, because the sandbox can restart and kill long jobs. Run two workers on separate frame ranges, keep the bundle outside `/tmp`, and poll in the foreground (`sleep` ≤ 9.5 min), because background jobs stop after the reply ends. Expect about 2.6 s per frame per worker at 1080x1920, so a 90 s video takes about 70 min with two workers. Then `tools/sfx_dump.ts` + `tools/mix_sfx.py` for the audio and `tools/assemble.py` for the MP4.
- **Before rendering:** no coplanar faces in new sets (z-fighting shows up as SHIMMER on doors and plinths). Every cached canvas texture's cache key must include every state it draws (e.g. a stamp that appears later), or the change never shows up in a continuous render. Map stage scenes from `shotAt(f).name`, not from your own second marks, so scene and camera switch on the same frame. Stories outside the grocery store set `STORE_FX = false` in `look.ts`. A stage extra `'sepia'` tints a flashback.
- **final_check SHIMMER** on walking or waving limbs is motion, not a glitch. Look at the frames before re-rendering anything.

## What is inside
| Folder | What | Read it when |
|---|---|---|
| `references/01_WORKFLOW.md` | The 4-step method + versions, render, checks | Always first |
| `references/02_STORY_FORMULA.md` | Hook, story arc, details, ending, captions, sound | Writing the script |
| `references/03_CAMERA_GRAMMAR.md` | Measured camera rules (push-ins, travel instead of cutting, framing) | Planning shots |
| `references/04_SHAPE_GUIDE.md` | Character shapes, proportions, line weight | Building/editing characters |
| `references/05_AGENT_TEAM.md` | Ready prompts for the agent team, the director and the judge | Improving a version |
| `references/06_CHECKS.md` | Logic + framing checklists and hard gates | Before every render |
| `references/07_BASIC_LIGHT.md` | Simple light rules | Lighting a scene |
| `references/08_PREMIUM_LIGHT.md` | Premium light: the measure → compare → prompt method, the two light tiers (Lite / Full) and every prompt we used | Making it look premium (always, after v1) |
| `references/09_VOICEOVER_CAPTIONS_SFX.md` | Voiceover → word timings → captions (English / Roman Hindi) → sound effects at 20–30 % | The user gives a voiceover (always), adding SFX |
| `references/10_STABILITY.md` | Smooth, glitch-free animation: build rules, stability gates, final render check (sync, flicker, stutter) | Before every render and before delivery |
| `library/characters/` | 20 characters (JSON + description) | Casting |
| `library/environments/` | Grocery store, workshop, downtown street, cars, props, base palette | Building the set |
| `code/src/engine/kits/india` + `code/src/videos/02_mritak` | Azamgarh (India) set, Indian cast, a finished Hindi-voiceover video | A story set in India, or as a worked voiceover example |
| `code/` | A working mini studio (tested): characters/rig, sets, camera, checkers, premium render with two light tiers (Lite / Full), `render.command`, SFX library + track, caption/SFX/stability gates, voice tools | Building the video — read `code/CODE_README.md` |

## How to work with the user
1. If the user sent a voiceover, skip this: the voiceover is the story (see Saved defaults). Otherwise ask what the story is (or help pick one), fact-check it, and check nobody has already made the same short.
2. Write the script with `02_STORY_FORMULA.md` (45–65 s, one-sentence hook, no year/"once upon a time" opening).
3. Plan shots with `03_CAMERA_GRAMMAR.md`. Reuse what the kit already has as much as possible: cast from the 20 characters in `library/characters`, build sets from `library/environments` and the code kits (grocery store, 1930s downtown street, cars, parking meters, props). Only build something new when the story really goes somewhere the kit doesn't cover — and build it in the same style.
4. Build with `code/` (see `code/CODE_README.md`): copy `src/videos/01_example`, edit timeline/stage/takes/set. Missing pieces: write them in the same style (flat toon materials, dark ink outlines, white ball heads).
5. Run the checks in `06_CHECKS.md` with code, not by eye. Then render in the cloud sandbox with Lite light (Saved defaults; don't ask), using `tools/render_frames.py`.
6. Watch the WHOLE preview (contact sheets every ~0.5 s), fix, and keep every version (v1, v2, v3…) in an archive.
7. The user is the final judge: an agent checks everything word for word; cartoon magic (a chair becoming a cart) is fine.

## Light
Version 2 of this kit includes the premium light from our second video: two tiers, **Lite** (premium light + colour) and **Full** (Lite + sun-following face shading + brush line weight). This user's default is **Lite**; don't ask. After v1, use the method in `08_PREMIUM_LIGHT.md`: measure against the reference, fix the biggest difference, measure again.

## When the user gives a voiceover
The audio is the master: build the whole video to it and never edit its timing (`09_VOICEOVER_CAPTIONS_SFX.md`). It slots into the steps above: the voice replaces step 2 (the script is what is spoken), steps 3–7 stay the same.
1. Level the voice by gain only → `public/<id>/voice.wav`, then get word timings with Whisper (`tools/transcribe.py`). Read the whole transcript; listen wherever Whisper was unsure.
2. Caption language follows the voice: **English audio → English captions; Hindi audio → Roman Hindi captions** (Hindi in English letters via `tools/roman_hindi.py`, every word reviewed). Same words, same order, same meaning — never translate or reword. The caption style stays exactly as it is.
3. Insert `[shot]` markers into the transcript → `timeline.py` → stage, takes and set in the kit's style (steps 3–4 above).
4. Sound effects in `sfx.ts`: one per visible event, starting on that event's frame, about one every 2–3 s, each mixed at 30 % of the voice level with `tools/mix_sfx.py` (library in `public/sfx/`; see Saved defaults).
5. Build smoothly (`10_STABILITY.md`), then gates (now also captions, SFX and stability) → render → `tools/final_check.py` (sync ±20 ms, flicker, stutter, loudness) → contact sheets → fix. Deliver only when everything passes.