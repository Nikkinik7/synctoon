// ENGINE audio/SfxTrack: plays the story's SFX cues (@story/sfx) frame-exactly under the voice.
// Each cue is a <Sequence> starting on the frame of its real-time `t`, so it stays locked to the voice clock.
import React from 'react';
import {Audio, Sequence, staticFile} from 'remotion';
import {SFX} from '@story/sfx';
import {SFX_MIN, SFX_MAX, SFX_DEFAULT, sfxPath} from './sfx_api';

const FPS = 30;
/** volume is clamped to 0.20-0.30 at render time as a safety net (the audio gate already fails out-of-range cues) */
const vol = (v?: number) => Math.min(SFX_MAX, Math.max(SFX_MIN, v ?? SFX_DEFAULT));

export const SfxTrack: React.FC = () => (<>
  {SFX.map((c, i) => (
    <Sequence key={i} from={Math.max(0, Math.round(c.t * FPS))} layout="none" name={`sfx ${c.s}`}>
      <Audio src={staticFile(sfxPath(c.s))} volume={vol(c.v)} />
    </Sequence>
  ))}
</>);
