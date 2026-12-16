// engine v3: write the story's SFX list as JSON for mix_sfx.py
//   npx tsx --tsconfig src/videos/<id>/tsconfig.json src/engine/tools/sfx_dump.ts out/<id>_sfx.json
import {SFX} from '@story/sfx';
import {writeFileSync} from 'fs';
writeFileSync(process.argv[2] ?? 'sfx.json', JSON.stringify([...SFX].sort((a, b) => a.t - b.t)));
console.log(SFX.length, 'cues');
