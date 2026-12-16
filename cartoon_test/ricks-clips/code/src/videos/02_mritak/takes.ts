// CAMERA - "Mritak": one continuous take per location; inside a take the camera travels subject to subject on the word
// (push-in default, pull-back as reveal, arcs between people). Cuts only on location / time changes.
import {K, type Take, type Kick, type Whip, type Flash, type Props} from '../../engine/camera/takes_api';
import {T} from '../../engine/core/clock';
import {SHOT_REAL as R} from './timeline';
import {NOTICE, CAL_TOWN, MILESTONE, DESK, DESK_H, CAL_OFF, STONE, NAMEPLATE, PTABLE, BIER, PODIUM} from '../../engine/kits/india/indiaData';
const [dx, , dz] = DESK;
export const PROPS: Props = {
  notice: [[NOTICE[0] - 0.05, 1.55, NOTICE[2] + 0.1], [0.72, 0.62, 0.08]],
  stamp: [[NOTICE[0] - 0.3, 1.45, NOTICE[2] + 0.1], [0.42, 0.42, 0.05]],
  calTown: [[CAL_TOWN[0], CAL_TOWN[1], CAL_TOWN[2]], [0.66, 0.88, 0.05]],
  milestone: [[MILESTONE[0], 0.45, MILESTONE[2]], [0.32, 0.45, 0.16]],
  tehsil: [[0, 3.2, 0.6], [4.2, 3.2, 0.6]],
  register: [[dx + 0.1, DESK_H + 0.04, dz + 0.05], [0.4, 0.05, 0.28]],
  file: [[dx + 0.12, DESK_H + 0.04, dz + 0.1], [0.32, 0.05, 0.38]],
  money: [[dx + 0.3, DESK_H + 0.04, dz + 0.25], [0.28, 0.05, 0.16]],
  offCal: [[CAL_OFF[0], CAL_OFF[1], CAL_OFF[2]], [0.53, 0.71, 0.05]],
  stone: [[STONE[0], 0.4, STONE[2]], [0.3, 0.4, 0.2]],
  plate: [[NAMEPLATE[0], NAMEPLATE[1] - 0.08, NAMEPLATE[2]], [0.48, 0.38, 0.05]],
  table: [[PTABLE[0] + 0.02, 0.76, PTABLE[2] + 0.04], [0.3, 0.05, 0.36]],
  bier: [[BIER[0], 0.55, BIER[2]], [1.25, 0.35, 0.5]],
  poster: [[18.6, 1.45, 0.08], [0.78, 1.08, 0.05]],
  wall: [[14.9, 1.45, 0.08], [1.65, 0.85, 0.05]],
  banner: [[0, 2.6, 2.2], [2.65, 0.8, 0.05]],
  count: [[NOTICE[0], 1.55, NOTICE[2] + 0.1], [0.62, 0.42, 0.05]],
  trophy: [[PODIUM[0], 1.5, PODIUM[2]], [0.22, 0.36, 0.2]],
  hallBanner: [[47.75, 3.7, 0.08], [2.85, 0.72, 0.05]],
};
const t = T;
export const TAKES: Take[] = [
  {name: 'hook', why: 'MS on him waving (alive) -> arc onto the notice board as the stamp slams DEAD', keys: [
    K(R.hook, 'lalbihari', 'MS', 8, 4, 38, {push: 1.06}),
    K(t('hook', 'zinda'), 'lalbihari', 'MCU', 4, 3, 36, {move: 'dolly', lead: 0.25, dur: 0.7, push: 1.04}),
    K(t('hook', 'sarkaar'), ['lalbihari', 'prop:notice'], 'MS', 18, 6, 38, {move: 'arc', lead: 0.2, dur: 0.9, push: 1.03}),
    K(t('hook', 'mar'), 'prop:stamp', 'CU', 10, 4, 34, {move: 'dolly', lead: 0.12, dur: 0.45, push: 1.04})]},
  {name: 'year', why: 'cut: 1976 on the chai-stall calendar, pull back and travel to the AZAMGARH milestone', keys: [
    K(R.year, 'prop:calTown', 'MCU', 0, 2, 36, {push: 1.05}),
    K(t('year', 'Uttar') - 0.15, ['prop:calTown', 'gramin2', 'gramin3'], 'WS', 8, 8, 38, {move: 'pullpush', bump: 0.15, lead: 0.1, dur: 0.8, push: 1.03}),
    K(t('year', 'Azamgarh'), 'prop:milestone', 'MCU', 14, 10, 36, {move: 'arc', lead: 0.25, dur: 0.75, push: 1.05})]},
  {name: 'bank', why: 'he walks up the road; camera tracks, then settles at the tehsil door on "office"', keys: [
    K(R.bank, 'lalbihari', 'FS', -18, 6, 38, {push: 1.03, track: 8, settle: [0, 0.01]}),
    K(t('bank', 'bank'), 'lalbihari', 'MS', -10, 4, 36, {move: 'dolly', lead: 0.2, dur: 0.9, track: 14}),
    K(t('bank', 'office'), ['lalbihari', 'prop:tehsil'], 'WS', 10, 8, 40, {move: 'pullpush', bump: 0.2, lead: 0.2, dur: 1.0, push: 1.03})]},
  {name: 'officer', why: 'cut inside: the lekhpal over his register -> his verdict -> Lal Bihari shocked', keys: [
    K(R.officer, ['babu', 'prop:register'], 'MS', -22, 14, 38, {push: 1.05}),
    K(t('officer', 'kehta'), 'babu', 'MCU', -24, 6, 36, {move: 'dolly', lead: 0.2, dur: 0.6, push: 1.04}),
    K(t('noloan', 'aapko'), ['babu', 'lalbihari'], 'MS', -18, 6, 38, {move: 'arc', lead: 0.15, dur: 0.8}),
    K(t('noloan', 'mar'), 'lalbihari', 'MCU', 8, 3, 34, {move: 'dolly', lead: 0.12, dur: 0.45, push: 1.06})]},
  {name: 'chacha', why: 'cut (flashback): the uncle slides 300 rupees across the desk; the file is stamped DEAD; "maksad?" - his wink', keys: [
    K(R.chacha, ['chacha', 'babu'], 'MS', 16, 6, 38, {push: 1.04}),
    K(t('chacha', 'rishwat') - 0.1, 'prop:money', 'MCU', -8, 48, 36, {move: 'arc', lead: 0.25, dur: 0.75, push: 1.05}),
    K(t('chacha', 'Sirf'), ['chacha', 'babu'], 'MS', 20, 8, 38, {move: 'pullpush', bump: 0.15, lead: 0.15, dur: 0.7}),
    K(t('kaagaz', 'Lal'), 'prop:file', 'MCU', 0, 52, 36, {move: 'arc', lead: 0.25, dur: 0.8, push: 1.04}),
    K(t('kaagaz', 'Maksad') - 0.05, 'chacha', 'MS', -8, 4, 36, {sy: -0.07, move: 'whip', lead: 0.12, dur: 0.3})]},
  {name: 'zameen', why: 'cut: the field - the uncle proud on the ancestral land', keys: [
    K(R.zameen, ['chacha', 'prop:stone'], 'FS', 14, 8, 38, {push: 1.06}),
    K(t('zameen', 'zameen'), 'chacha', 'MS', 6, 5, 36, {move: 'dolly', lead: 0.2, dur: 0.5, push: 1.04})]},
  {name: 'sawaal', why: 'cut back to the office: the question; he stands there, breathing; push to the DEAD file', keys: [
    K(R.sawaal, ['lalbihari', 'babu'], 'MS', -18, 7, 38, {push: 1.05}),
    K(t('sawaal', 'zinda', 1), 'lalbihari', 'MCU', 12, 3, 36, {move: 'arc', lead: 0.2, dur: 0.8, push: 1.04}),
    K(t('saamne', 'saans') - 0.1, 'lalbihari', 'MCU', 6, 2, 34, {move: 'dolly', lead: 0.15, dur: 0.6, push: 1.03}),
    K(t('saamne', 'file'), 'prop:file', 'MCU', -28, 50, 36, {move: 'arc', lead: 0.25, dur: 0.85, push: 1.05})]},
  {name: 'saalon', why: 'cut: years of running between offices (the calendar flips), "kuch nahi hua", he throws the rulebook away', keys: [
    K(R.saalon, ['lalbihari', 'prop:calTown'], 'WS', 10, 6, 40, {push: 1.03, track: 16}),
    K(t('saalon', 'Kuch'), 'lalbihari', 'MS', 4, 4, 36, {move: 'dolly', lead: 0.2, dur: 0.7, push: 1.04}),
    K(t('tamasha', 'rulebook') - 0.1, 'arms:lalbihari', 'MS', -10, 4, 38, {move: 'arc', lead: 0.15, dur: 0.6}),
    K(t('tamasha', 'shuru'), 'lalbihari', 'MCU', -4, 3, 34, {move: 'dolly', lead: 0.15, dur: 0.6, push: 1.05})]},
  {name: 'mritak', why: 'cut: his front door - the nameplate gets MRITAK; he goes to sign letters', keys: [
    K(R.mritak, ['lalbihari', 'prop:plate'], 'MS', -14, 6, 38, {push: 1.04}),
    K(t('mritak', 'Mritak') - 0.05, 'prop:plate', 'MCU', -6, 4, 34, {move: 'dolly', lead: 0.2, dur: 0.5, push: 1.05}),
    K(t('mritak', 'Letters'), ['lalbihari', 'prop:table'], 'MS', 16, 14, 38, {move: 'pullpush', bump: 0.25, lead: 0.15, dur: 0.9, track: 14})]},
  {name: 'swargiya', why: 'top-down push on the letter as "Swargiya Lal Bihari" writes itself; pull out to the wife filling the widow pension form', keys: [
    K(R.swargiya, 'prop:table', 'MCU', 6, 58, 36, {push: 1.06}),
    K(t('pension', 'Apni'), ['lalbihari', 'patni', 'prop:table'], 'MS', 14, 14, 38, {move: 'pullpush', bump: 0.15, lead: 0.15, dur: 0.9, track: 14}),
    K(t('pension', 'form'), 'prop:table', 'MCU', 4, 56, 36, {move: 'arc', lead: 0.2, dur: 0.6, push: 1.03})]},
  {name: 'funeral', why: 'cut: his own fake funeral - mourners, then he sits up and waves', keys: [
    K(R.funeral, ['prop:bier', 'gramin1', 'patni', 'gramin2', 'gramin3'], 'FS', 6, 12, 40, {push: 1.03}),
    K(t('funeral', 'nakli') - 0.1, 'lalbihari', 'MS', -16, 6, 36, {move: 'dolly', lead: 0.2, dur: 0.6, push: 1.04}),
    K(t('funeral', 'phir'), ['lalbihari', 'gramin1'], 'MS', -6, 8, 38, {move: 'arc', lead: 0.15, dur: 0.7})]},
  {name: 'election', why: 'cut: election 1989 - poster pops, a dead man vs the Prime Minister, the AMETHI wall', keys: [
    K(R.election, ['lalbihari', 'prop:poster'], 'MS', 10, 6, 38, {push: 1.04}),
    K(t('election', 'election') + 0.05, 'prop:poster', 'MCU', 4, 4, 34, {move: 'dolly', lead: 0.15, dur: 0.5, push: 1.04}),
    K(t('election', 'Ek'), 'lalbihari', 'MCU', -6, 3, 36, {move: 'arc', lead: 0.2, dur: 0.75, push: 1.04}),
    K(t('election', 'Prime'), ['prop:wall', 'lalbihari'], 'WS', -14, 6, 40, {move: 'pullpush', bump: 0.2, lead: 0.15, dur: 0.85, push: 1.03})]},
  {name: 'sangh', why: 'cut: in front of the tehsil; the living dead walk in by threes, the counter runs to 100+, the banner MRITAK SANGH', keys: [
    K(R.sangh, 'lalbihari', 'MS', 0, 4, 38, {push: 1.04}),
    K(t('sangh', 'uske') - 0.1, ['lalbihari', 'gramin1', 'gramin3'], 'FS', 0, 6, 40, {move: 'dolly', lead: 0.15, dur: 0.8, push: 1.02}),
    K(t('sangh', '100'), 'prop:count', 'MCU', 10, 3, 34, {move: 'arc', lead: 0.25, dur: 0.6, push: 1.04}),
    K(t('sangh', 'murde') - 0.3, ['lalbihari', 'gramin6', 'gramin4', 'prop:banner'], 'WS', 0, 8, 42, {move: 'pullpush', bump: 0.15, lead: 0.15, dur: 0.9, push: 1.03}),
    K(t('banadiya', 'Mritak') + 0.05, 'prop:banner', 'MS', 0, 4, 38, {move: 'dolly', lead: 0.2, dur: 0.6, push: 1.03}),
    K(t('banadiya', 'mare') + 0.1, ['lalbihari', 'prop:banner'], 'FS', 6, 6, 40, {move: 'dolly', lead: 0.15, dur: 0.8, push: 1.03})]},
  {name: 'alive', why: 'cut: office, calendar 30 JUNE 1994; the green ZINDA stamp; he cheers', keys: [
    K(R.alive, 'prop:offCal', 'MCU', -6, 2, 36, {push: 1.04}),
    K(t('alive', 'sarkaar'), ['babu', 'lalbihari'], 'MS', 18, 8, 38, {move: 'arc', lead: 0.2, dur: 0.8}),
    K(t('alive', 'maan') + 0.05, 'prop:file', 'MCU', -28, 50, 36, {move: 'arc', lead: 0.15, dur: 0.6, push: 1.03}),
    K(t('alive', 'Lal') + 0.1, 'lalbihari', 'MCU', 10, 3, 34, {move: 'arc', lead: 0.2, dur: 0.7, push: 1.05})]},
  {name: 'ignobel', why: 'cut: 2003, the award hall - banner, trophy pops, he cheers; "sochiye!" to camera', keys: [
    K(R.ignobel, ['prop:hallBanner', 'lalbihari', 'prop:trophy'], 'FS', 0, 4, 40, {push: 1.04}),
    K(t('ignobel', 'mila'), ['lalbihari', 'prop:trophy'], 'MS', 10, 4, 38, {move: 'dolly', lead: 0.2, dur: 0.8, push: 1.04}),
    K(t('ignobel', 'kaanooni'), 'lalbihari', 'MCU', 4, 3, 36, {move: 'arc', lead: 0.2, dur: 0.8, push: 1.04}),
    K(t('ignobel', 'active'), ['lalbihari', 'prop:trophy'], 'MS', -10, 5, 38, {move: 'arc', lead: 0.15, dur: 0.8}),
    K(t('ignobel', 'Sochiye') - 0.05, 'lalbihari', 'CU', 0, 2, 34, {move: 'dolly', lead: 0.15, dur: 0.45, push: 1.05})]},
  {name: 'end', why: 'cut: back in the record room - a paper with YOUR name; it gets the DEAD stamp; he asks you', keys: [
    K(R.end, ['lalbihari', 'prop:file'], 'MS', 14, 10, 38, {push: 1.04}),
    K(t('end', 'kaagaz') - 0.05, 'prop:file', 'MCU', 4, 52, 36, {move: 'arc', lead: 0.25, dur: 0.8, push: 1.06}),
    K(t('end', 'toh'), 'lalbihari', 'MCU', 8, 3, 34, {move: 'arc', lead: 0.2, dur: 0.6, push: 1.06})]},
];
export const KICKS: Kick[] = [{t: T('hook', 'mar'), a: 0.6, z: 0.012}, {t: T('kaagaz', 'mara'), a: 0.5, z: 0.01}, {t: T('alive', 'maan') + 0.05, a: 0.5, z: 0.01}];
export const WHIPS: Whip[] = [];
export const FLASHES: Flash[] = [];
