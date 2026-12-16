// STAGE - "Mritak" (Lal Bihari, Azamgarh): who / what is where per frame. Identity timeline: frame f = voice time f / 30.
// Scenes are grouped by LOCATION (a scene can span several staging beats) so poses cross-fade inside a continuous camera take.
import {TOTAL, shotAt, T, type V3} from '../../engine/core/clock';
import {autoGaze, pathAt, type Key} from '../../engine/core/staging';
import {PersonP, seq} from '../../engine/chars/rig';
import type {CarP, MeterP, Things} from '../../engine/kits/downtown/street';
import type {CartP} from '../../engine/kits/grocery/store';
import type {IndiaFx} from '../../engine/kits/india/azamgarh';
import {NOTICE, DESK, PTABLE, BIER, PODIUM} from '../../engine/kits/india/indiaData';
export {TOTAL, shotAt};
export type Stage = {people: PersonP[]; carts: CartP[]; extra: string[]; cars: CarP[]; meters: MeterP[]; things: Things; clock: number; nStoryCars: number; fx: IndiaFx};

const F = (s: number) => Math.round(s * 30);
/** frame at which word n of `word` in beat `shot` starts */
const w = (shot: string, word: string, n = 1) => F(T(shot, word, n));
const k01 = (f: number, a: number, b: number) => Math.min(1, Math.max(0, (f - a) / Math.max(1, b - a)));
const ease = (t: number) => t * t * (3 - 2 * t);
type Act = Parameters<typeof seq>[1];

// ---- scene clocks (real seconds) ----
const S = {hook: 0, year: 5.35, bank: 8.3, office1: 12.09, flash: 16.8, field: 25.29, office2: 26.78, street2: 35.73, house: 41.92, table: 45.9,
  funeral: 50.04, election: 53.1, sangh: 58.97, office3: 68.97, hall: 73.61, end: 81.97};
const BEAT_SCENE: Record<string, string> = {hook: 'hook', year: 'year', bank: 'bank', officer: 'office1', noloan: 'office1', chacha: 'flash', kaagaz: 'flash', zameen: 'field',
  sawaal: 'office2', saamne: 'office2', saalon: 'street2', tamasha: 'street2', mritak: 'house', swargiya: 'table', pension: 'table', funeral: 'funeral', election: 'election',
  sangh: 'sangh', banadiya: 'sangh', alive: 'office3', ignobel: 'hall', end: 'end'};
const sceneOf = (f: number) => BEAT_SCENE[shotAt(f).name];

// background life on the town road: two villagers crossing (looping paths, always walking)
function townWalkers(f: number, P: PersonP[]) {
  const a = ((f * 0.045) % 40) - 20, b = 18 - ((f * 0.04 + 13) % 40);
  P.push({who: 'gramin4', p: [a, 0, 8.6], act: 'walk', bg: true});
  P.push({who: 'gramin5', p: [b, 0, 9.6], act: 'walk', bg: true});
}

export function stage(f: number): Stage {
  const P: PersonP[] = [], fx: IndiaFx = {}, t = f / 30, sc = sceneOf(f), extra: string[] = [];
  const LB = (p: V3, list: Act, o: Partial<PersonP> = {}) => P.push({who: 'lalbihari', p, ...seq(f, list), ...o});
  const [dx, , dz] = DESK, OFF_LB: V3 = [dx + 0.62, 0, dz + 0.98], BABU: V3 = [dx, 0, dz - 0.74];
  switch (sc) {
    case 'hook': {   // in front of the pan shop, beside the notice board with his record
      LB([3.55, 0, 2.3], [[0, 'wave', 'happy'], [w('hook', 'zinda') - 4, 'cheer', 'grin'], [w('hook', 'sarkaar') - 2, 'present', 'smirk'], [w('hook', 'mar') - 2, 'shrug', 'worried']],
        {gaze: t < 2.9 ? 'cam' : [NOTICE[0], 1.4, NOTICE[2]]});
      fx.stamp = k01(f, w('hook', 'mar'), w('hook', 'mar') + 9);
      break;
    }
    case 'year': {   // the chai stall: calendar 1976, an old man on the charpai, a woman at the hand pump, then the milestone
      P.push({who: 'gramin2', p: [-12.2, 0, 1.75], sit: true, act: 'idle', expr: 'tired', gaze: [-8.4, 1, 2.6]});
      P.push({who: 'gramin3', p: [-8.35, 0, 2.75], ...seq(f, [[F(S.year), 'idle', 'neutral'], [F(6.9), 'talk', 'happy']]), gaze: [-12.2, 0.9, 1.75]});
      break;
    }
    case 'bank': {   // he walks up the road to the tehsil office door
      const keys: Key[] = [[F(8.3), -6.4, 5.4], [F(11.5), -0.5, 2.6]];
      const [x, z] = pathAt(keys, f), walking = f < F(11.5);
      LB([x, 0, z], [[F(8.3), 'walk', 'happy'], [F(11.5), 'idle', 'proud'], [w('bank', 'pahunchta') + 6, 'present', 'happy']], walking ? {} : {gaze: [0, 1.4, 0]});
      P.push({who: 'gramin2', p: [-12.2, 0, 1.75], sit: true, act: 'idle', expr: 'tired'});
      break;
    }
    case 'office1': {   // the record room: the lekhpal checks the register, then: "aap toh mar chuke ho"
      P.push({who: 'babu', p: BABU, sit: true, ...seq(f, [[F(S.office1), 'think', 'neutral'], [w('officer', 'kehta') - 3, 'talk', 'smirk'], [w('noloan', 'aapko') + 3, 'shrug', 'smug'], [w('noloan', 'aap') - 2, 'point', 'smug']]),
        gaze: t < 13.4 ? [dx + 0.1, 0.8, dz] : [OFF_LB[0], 1.5, OFF_LB[2]]});
      LB(OFF_LB, [[F(S.office1), 'present', 'happy'], [w('noloan', 'nahi'), 'idle', 'worried'], [w('noloan', 'mar') - 2, 'slump', 'shock']]);
      fx.register = 1; fx.offCal = '1976'; break;
    }
    case 'flash': {   // flashback: his uncle slips 300 rupees across the same desk, the file gets the DEAD stamp
      P.push({who: 'babu', p: BABU, sit: true, ...seq(f, [[F(S.flash), 'idle', 'neutral'], [w('chacha', 'rishwat'), 'lookSide', 'smirk'], [w('chacha', '300'), 'proud', 'smug'], [w('kaagaz', 'mara') - 6, 'point', 'smirk']]),
        gaze: [dx - 0.7, 1.5, dz + 0.95]});
      P.push({who: 'chacha', p: [dx - 0.7, 0, dz + 0.95], ...seq(f, [[F(S.flash), 'idle', 'smirk'], [w('chacha', 'rishwat') - 6, 'present', 'smirk'], [w('chacha', '300') + 8, 'proud', 'smug'], [w('kaagaz', 'Maksad') - 2, 'wink', 'wink']]),
        gaze: t > 24.5 ? 'cam' : [BABU[0], 1.1, BABU[2]]});
      fx.money = k01(f, w('chacha', 'rishwat') - 2, w('chacha', 'rishwat') + 8); fx.moneyX = 0.45 * ease(k01(f, w('chacha', 'di'), w('chacha', '300')));
      fx.file = k01(f, w('kaagaz', 'kaagzon'), w('kaagaz', 'kaagzon') + 6) * (f >= w('kaagaz', 'mara') ? 1 : 0.4); fx.offCal = '1975'; extra.push('sepia'); break;
    }
    case 'field': {   // the ancestral land
      P.push({who: 'chacha', p: [-30.6, 0, 3.7], ...seq(f, [[F(S.field), 'proud', 'smug'], [w('zameen', 'zameen') - 2, 'present', 'grin']]), gaze: 'cam'});
      break;
    }
    case 'office2': {   // how does a living man prove he is alive? he stands there, breathing; the file says DEAD
      P.push({who: 'babu', p: BABU, sit: true, ...seq(f, [[F(S.office2), 'cross', 'neutral'], [w('saamne', 'file') - 4, 'point', 'smug']]), gaze: [OFF_LB[0], 1.5, OFF_LB[2]]});
      LB(OFF_LB, [[F(S.office2), 'think', 'worried'], [w('saamne', 'Woh') - 2, 'present', 'neutral'], [w('saamne', 'saans') - 3, 'bounce', 'happy'], [w('saamne', 'dead') - 4, 'slump', 'sad']],
        {gaze: t > 31.2 && t < 34 ? 'cam' : undefined});
      fx.file = 1; fx.offCal = '1977'; break;
    }
    case 'street2': {   // years of running between offices (the chai calendar flips), then: he drops the rulebook and starts the show
      const keys: Key[] = [[F(35.73), -6.8, 3.6], [F(36.7), -8.9, 3.6], [F(37.6), -7.2, 3.7]];
      const [x, z] = pathAt(keys, f), still = f >= F(37.6);
      LB([x, 0, z], [[F(35.73), 'tiredWalk', 'tired'], [F(37.6), 'slump', 'sad'], [w('tamasha', 'rulebook') - 8, 'present', 'angry'], [w('tamasha', 'chhodi') + 4, 'shrug', 'smirk'], [w('tamasha', 'shuru') - 3, 'eureka', 'grin'], [w('tamasha', 'tamasha') - 2, 'cheer', 'grin']],
        still ? {gaze: 'cam'} : {});
      fx.cal = String(Math.min(1987, 1977 + Math.max(0, Math.floor((t - 35.73) / 0.2))));
      // the rulebook: held up, then thrown away on "chhodi"
      const tb = w('tamasha', 'chhodi'), u = k01(f, tb, tb + 16);
      if (f >= w('tamasha', 'rulebook') - 8) fx.book = f < tb ? [x + 0.55, 1.12, z + 0.12, 0] : [x + 0.55 + 2.4 * u, 1.12 + 1.4 * Math.sin(Math.PI * Math.min(1, u * 1.1)) - 1.09 * u, z + 0.12 + 1.2 * u, u < 1 ? 6 * u : 6];
      if (fx.book && fx.book[1] < 0.04) fx.book[1] = 0.04;
      P.push({who: 'gramin2', p: [-12.2, 0, 1.75], sit: true, ...seq(f, [[F(35.73), 'idle', 'tired'], [w('tamasha', 'shuru'), 'idle', 'surprised']]), gaze: [x, 1.4, z]});
      break;
    }
    case 'house': {   // his own nameplate gets "MRITAK"; then he goes to the table to sign letters
      const keys: Key[] = [[w('mritak', 'Letters') - 14, -15.25, 2.05], [w('mritak', 'sign') + 2, -14.45, 1.82]];
      const [x, z] = pathAt(keys, f), moving = f > keys[0][0] && f < keys[1][0];
      LB([x, 0, z], [[F(S.house), 'present', 'proud'], [w('mritak', 'Mritak') - 2, 'cheer', 'grin'], [keys[0][0], 'walk', 'happy'], [keys[1][0], 'idle', 'smug']], moving ? {} : {gaze: f < keys[0][0] ? [-15.55, 1.75, 0] : [PTABLE[0], 0.8, PTABLE[2]]});
      fx.plate = k01(f, w('mritak', 'Mritak'), w('mritak', 'Mritak') + 9);
      if (f >= w('mritak', 'Letters')) fx.letter = 0.001;
      break;
    }
    case 'table': {   // "Swargiya Lal Bihari" - then his wife fills the widow pension form
      const sw = F(S.table), pn = w('pension', 'Apni');
      const lbKeys: Key[] = [[pn - 6, -14.45, 1.82], [pn + 14, -13.35, 2.0]], [x, z] = pathAt(lbKeys, f);
      LB([x, 0, z], [[sw, 'idle', 'smug'], [w('swargiya', 'Bihari') - 2, 'proud', 'smirk'], [pn - 6, 'walk', 'happy'], [pn + 14, 'wink', 'wink']], f > pn - 6 && f < pn + 14 ? {} : {gaze: f < pn ? [PTABLE[0], 0.8, PTABLE[2]] : 'cam'});
      const wk: Key[] = [[pn - 14, -16.6, 1.6], [pn + 10, -14.55, 1.85]], [px, pz] = pathAt(wk, f);
      if (f >= pn - 14) P.push({who: 'patni', p: [px, 0, pz], ...seq(f, [[pn - 14, 'walk', 'neutral'], [pn + 10, 'idle', 'worried'], [w('pension', 'form'), 'think', 'fake']]), gaze: f > pn + 10 ? [PTABLE[0], 0.8, PTABLE[2]] : undefined});
      if (f < pn) fx.letter = Math.max(0.001, ease(k01(f, sw + 3, w('swargiya', 'Bihari') + 14)));
      else fx.form = Math.max(0.001, ease(k01(f, w('pension', 'pension'), w('pension', 'bharwaya') + 10)));
      break;
    }
    case 'funeral': {   // his own fake funeral: he sits up on the bier and waves; the mourners are not amused
      fx.bier = 1;
      LB([BIER[0] - 1.6, 0, BIER[2] + 0.15], [[F(S.funeral), 'idle', 'closed'], [w('funeral', 'nakli') - 3, 'wave', 'grin'], [w('funeral', 'karwaya'), 'cheer', 'happy'], [w('funeral', 'phir') - 2, 'think', 'smirk']], {gaze: 'cam'});
      P.push({who: 'patni', p: [BIER[0] + 1.7, 0, BIER[2] + 0.55], ...seq(f, [[F(S.funeral), 'idle', 'sad'], [w('funeral', 'nakli') + 4, 'cross', 'angry']]), gaze: [BIER[0], 0.9, BIER[2]]});
      P.push({who: 'gramin1', p: [BIER[0] - 0.35, 0, BIER[2] - 1.0], ...seq(f, [[F(S.funeral), 'idle', 'sad'], [w('funeral', 'nakli') + 2, 'shrug', 'shock']]), gaze: [BIER[0], 0.9, BIER[2]]});
      P.push({who: 'gramin2', p: [BIER[0] + 0.6, 0, BIER[2] - 1.05], ...seq(f, [[F(S.funeral), 'idle', 'sad'], [w('funeral', 'antim'), 'idle', 'surprised']]), gaze: [BIER[0], 0.9, BIER[2]]});
      P.push({who: 'gramin3', p: [BIER[0] + 1.4, 0, BIER[2] - 0.95], ...seq(f, [[F(S.funeral), 'idle', 'sad'], [w('funeral', 'antim') + 4, 'idle', 'shock']]), gaze: [BIER[0], 0.9, BIER[2]]});
      break;
    }
    case 'election': {   // a dead man against the Prime Minister: poster, ballot box, the AMETHI 1989 wall
      fx.ballot = 1; fx.poster = k01(f, w('election', 'election'), w('election', 'election') + 9);
      LB([17.05, 0, 3.15], [[F(S.election), 'present', 'proud'], [w('election', 'election') + 2, 'point', 'grin'], [w('election', 'Ek') - 3, 'proud', 'smug'], [w('election', 'Prime') - 3, 'flex', 'proud']], {gaze: t > 55.9 && t < 57.6 ? 'cam' : [18.6, 1.6, 0]});
      P.push({who: 'gramin1', p: [14.6, 0, 3.6], act: 'idle', expr: 'surprised', gaze: [17.05, 1.4, 3.15]});
      P.push({who: 'gramin6', p: [19.9, 0, 3.4], ...seq(f, [[F(S.election), 'cross', 'neutral'], [w('election', 'Prime'), 'idle', 'shock']]), gaze: [17.05, 1.4, 3.15]});
      break;
    }
    case 'sangh': case 'office3': case 'hall': case 'end': break;
  }
  if (sc === 'sangh') {   // in front of the tehsil: more "living dead" walk in, in threes; then the banner: MRITAK SANGH
    const mid = w('banadiya', 'bana');
    LB([0.1, 0, 3.4], [[F(S.sangh), 'think', 'neutral'], [w('sangh', 'uske') - 3, 'present', 'surprised'], [w('sangh', 'murde') - 2, 'proud', 'grin'], [mid - 2, 'cheer', 'grin'], [w('banadiya', 'association') - 3, 'point', 'happy']],
      {gaze: t < 64 ? 'cam' : [0, 2.6, 2.2]});
    const crowd: [string, number, number, number, number, number][] = [   // who, arrive frame, from x, to x, z, side
      ['gramin1', w('sangh', 'uske'), -9, -1.7, 4.2, 1], ['gramin3', w('sangh', 'uske') + 3, 9, 1.8, 4.1, -1], ['gramin6', w('sangh', 'jaise'), -9.5, -2.9, 3.6, 1],
      ['gramin4', w('sangh', '100'), 9.5, 2.9, 3.5, -1], ['gramin5', w('sangh', '100') + 3, -9, -1.1, 5.1, 1], ['gramin2', w('sangh', 'zyada'), 9, 1.2, 5.0, -1],
      ['chacha', w('sangh', 'zinda'), -10, -3.9, 4.6, 1], ['patni', w('sangh', 'zinda') + 3, 10, 3.9, 4.5, -1]];
    crowd.forEach(([who, fa, x0, x1, z], i) => {
      const x0n = Math.sign(x0) * 7.2, f0 = fa - 60, [x] = pathAt([[f0, x0n, z], [fa, x1, z]], f); void x0;
      if (f < f0) return;
      P.push({who: who as any, p: [x, 0, z], bg: true, ...seq(f, [[f0, 'walk', 'neutral'], [fa, 'idle', 'happy'], [mid + (i % 3) * 3, 'cheer', i % 2 ? 'grin' : 'happy']]), gaze: f > fa ? [0.1, 1.4, 3.4] : undefined});
    });
    fx.count = f < w('sangh', '100') ? 0 : Math.min(100, Math.round(1 + 99 * ease(k01(f, w('sangh', '100'), w('sangh', 'murde')))));
    fx.banner = k01(f, mid, mid + 10);
  }
  if (sc === 'office3') {   // 30 June 1994: the government admits Lal Bihari is alive
    P.push({who: 'babu', p: BABU, sit: true, ...seq(f, [[F(S.office3), 'cross', 'sad'], [w('alive', 'maan') - 4, 'shrug', 'tired']]), gaze: [OFF_LB[0], 1.5, OFF_LB[2]]});
    LB(OFF_LB, [[F(S.office3), 'idle', 'worried'], [w('alive', 'zinda') - 3, 'cheer', 'grin']], {gaze: t > 72.6 ? 'cam' : undefined});
    fx.fileAlive = k01(f, w('alive', 'maan'), w('alive', 'maan') + 8); fx.file = fx.fileAlive > 0 ? 0 : 1; fx.offCal = '30 JUNE|1994';
  }
  if (sc === 'hall') {   // 2003: the Ig Nobel Peace Prize
    const sk = w('ignobel', 'Sochiye');
    LB([PODIUM[0] - 0.95, 0, PODIUM[2] + 0.55], [[F(S.hall), 'present', 'proud'], [w('ignobel', 'mila') - 2, 'cheer', 'grin'], [w('ignobel', 'kaanooni') - 3, 'proud', 'smug'], [w('ignobel', 'active') - 3, 'bounce', 'happy'], [sk - 3, 'think', 'neutral']],
      {gaze: t > 77 ? 'cam' : [PODIUM[0], 1.5, PODIUM[2]]});
    fx.trophy = k01(f, w('ignobel', 'mila'), w('ignobel', 'mila') + 9);
  }
  if (sc === 'end') {   // what if tomorrow a paper says YOU are dead?
    LB([dx + 1.5, 0, dz + 0.95], [[F(S.end), 'idle', 'neutral'], [w('end', 'kaagaz') - 2, 'present', 'neutral'], [w('end', 'toh') - 2, 'shrug', 'worried']], {gaze: 'cam'});
    fx.endPaper = f >= w('end', 'nahi') ? 1 : 0.3; fx.offCal = 'KAL';
  }
  if (['office1', 'flash', 'office2', 'office3', 'end'].includes(sc)) fx.fan = 1;
  autoGaze(P, []);
  return {people: P, carts: [], extra, cars: [], meters: [], things: {}, clock: 0, nStoryCars: 0, fx};
}
