# Animation stability — smooth, clean, consistent
Guard rails on top of 03 (camera), 04 (shapes) and 06 (checks). They don't change the look; they stop glitches from reaching the viewer.

## What "stable" means here
- Nothing jumps inside a continuous shot: the camera, the people and the props move along eased paths. Abrupt changes happen **only on a cut** (a new take) or on a deliberate whip, flash or kick.
- No flicker: no frame that is brighter or darker than its neighbours, no patch that blinks (shadow acne, z-fighting, a prop popping in and out).
- No stutter: no held or duplicated frame in the middle of motion.
- One look for the whole video: the same light tier (Lite or Full), caption style and set style from first frame to last. Light only changes where the story says so (look.ts `TOD`).

## How to build it so it stays smooth
- **Camera:** keep the engine's eased moves and default smoothing (`smooth` 5, `track` 10). A change of framing inside a take is a key with a `move` and `dur ≥ 0.3 s`. If it has to be instant, make it a new take (a real cut). `smooth: 0` is for whips only.
- **Poses:** switch actions with `seq(lf, [[frame, act, expr], …])` — it cross-fades over 6 frames. Never switch `act` with a bare `if` or ternary.
- **Positions:** move people and props with eased paths (`pathAt`, `lerp` + `ease`), never by jumping a coordinate. If someone must be somewhere else, move them on a cut or while they are off screen.
- **Appearing / vanishing:** on a cut, off screen, or as a deliberate cartoon pop (scale in with `pop()` + a `pop` SFX).
- **Surfaces:** props that rest on a surface sit ≥ 2 mm above it, and no two faces share a plane — that is what causes shimmering.
- **Kicks and flashes** only on hits (an impact, a reveal), so the shake means something.

## Checks (code, not eyes)
1. `gates.ts` before every render (render.command runs it). Stability gates are added to the existing ones:
   - **CAMJUMP** (hard): the camera position, direction or lens pops for 1–2 frames inside a take
   - **POP** (hard): a person in view moves > 0.3 m in one frame without a cut
   - **SNAP** (hard): a person in view changes pose with no cross-fade, without a cut
   - CAMSHAKE (warn): high-frequency wobble · APPEAR (warn): someone pops into or out of view without a cut
   Direct run: `npx tsx --tsconfig src/videos/<id>/tsconfig.json src/engine/check/check_stability.ts`
2. After every render:
   ```
   python3 src/engine/tools/final_check.py out/<render>.mp4 public/<id>/voice.wav [--flash 3.2,7.9] [--master out/<name>_master.mp4]
   ```
   FAILs: **SYNC** (voice offset > 20 ms), **LENGTH**, **FLICKER**, **SHIMMER** (≥ 6 blinks in one area), **STUTTER**, **BLACK**. Warning: LOUD. Pass the flash times from `takes.ts` with `--flash` so intentional flashes are not counted as flicker.
   **Render glitches:** a frame that comes out torn, tiled or garbled shows up as FLICKER. We saw this with software WebGL (cloud sandbox) at `--concurrency=2`; at `--concurrency=1` the same frames were clean and the render was no slower on a 2-core machine. So in the sandbox render with one worker:
   `VIDEO=<id> npx remotion render src/index.ts Preview|Video out/<name>.mp4 --codec h264 --concurrency=1 --gl=swangle [--browser-executable=/usr/bin/google-chrome]`
   If a local render shows FLICKER, look at that frame first. If it is broken, re-render with `--concurrency=1`.
3. Then the existing step: contact sheets of the WHOLE video (`sheet.py`, every ~0.5 s) plus its motion report (CUT / POP / FREEZE).

Nothing goes to the user with a FAIL. A waiver needs a written reason the user accepted (same rule as 06).
