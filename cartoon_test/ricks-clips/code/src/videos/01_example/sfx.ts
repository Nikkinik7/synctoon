// EXAMPLE sound effects: 2 cues in 5 s - each one belongs to something you SEE. Volume 0.20-0.30 (voice = 1.0).
import {type Sfx, cue, cameraSfx, WHOOSH_LEAD} from '../../engine/audio/sfx_api';
import {SHOT_REAL as R} from './timeline';
export const SFX: Sfx[] = [
  ...cameraSfx(),                                                              // whips / flashes / kicks in takes.ts (none here)
  cue(R.intro + 20 / 30, 'pop_soft', 'he snaps into the "present" pose (stage.ts: frame 20 of intro)', 0.22),
  cue(R.wave - WHOOSH_LEAD, 'swish', 'cut to the close-up: his arm swings up into the wave', 0.25),
];
