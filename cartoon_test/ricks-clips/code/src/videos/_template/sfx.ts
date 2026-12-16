// TEMPLATE sound effects: one cue per VISIBLE event, volume 0.20-0.30 (the voice is 1.0). See references/09_VOICEOVER_CAPTIONS_SFX.md.
// t = real seconds on the voice clock. Use at(shot, word, n, offset) to lock a cue to a spoken word,
// cameraSfx() for whooshes/shutters/thuds that match the camera's whips/flashes/kicks. Library: public/sfx/*.wav.
import {type Sfx} from '../../engine/audio/sfx_api';
export const SFX: Sfx[] = [];
