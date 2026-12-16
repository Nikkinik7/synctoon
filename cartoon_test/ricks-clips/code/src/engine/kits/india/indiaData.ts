// Azamgarh (U.P., India) 1976-2003 set layout - pure data (no three/React): used by azamgarh.tsx (render), stage.ts and the checkers.
// World: facades face +z at z = 0 (buildings occupy z -6..0); the dirt road runs along x at z 3.5..10; camera usually on +z.
// x zones: field -40..-27 | Lal Bihari's house -20..-13 | town row -13..24 (tehsil office -4..4) | office interior 26..34 | award hall 43..51
export type V3 = [number, number, number];
export type Box = [number, number, number, number, number, number, string];   // x0,x1,y0,y1,z0,z1,name
export type Shop = {x0: number; x1: number; h: number; wall: string; trim: string; sign?: string; signBg?: string; signFg?: string; door?: number; awn?: string; win?: number};
export const SHOPS: Shop[] = [
  {x0: -26, x1: -20, h: 4.2, wall: '#9ec3d6', trim: '#f4ead6', door: -22.6, win: 2},
  {x0: -20, x1: -13, h: 4.6, wall: '#e9c27a', trim: '#f6eedc', door: -16.6, win: 2},   // Lal Bihari's house (nameplate beside the door)
  {x0: -13, x1: -9, h: 3.8, wall: '#a9cfae', trim: '#f4ead6', sign: 'CHAI', signBg: '#b2391f', signFg: '#fbf3e0', door: -10.2, awn: '#c8432a'},
  {x0: -9, x1: -4, h: 4.4, wall: '#e8b0a0', trim: '#f8efe0', sign: 'KIRANA STORE', signBg: '#2a5f9a', signFg: '#f6e7b4', door: -6.5, awn: '#2a5f9a'},
  {x0: -4, x1: 4, h: 7.6, wall: '#efe0c0', trim: '#b2391f', sign: 'TEHSIL KARYALAY  AZAMGARH', signBg: '#7a2f1c', signFg: '#fbf3e0', door: 0, win: 3},
  {x0: 4, x1: 9, h: 4.0, wall: '#f2d27a', trim: '#7a3b22', sign: 'PAN BHANDAR', signBg: '#3f6a4a', signFg: '#fbf3e0', door: 7.6, awn: '#3f8a86'},
  {x0: 9, x1: 13, h: 4.8, wall: '#a8d0c8', trim: '#f8efe0', sign: 'SHARMA TAILORS', signBg: '#8a3a5a', signFg: '#fbf3e0', door: 11.0, awn: '#8a3a5a'},
  {x0: 13, x1: 21, h: 2.6, wall: '#f4efe2', trim: '#c8432a'},   // whitewashed compound wall: election posters
  {x0: 21, x1: 25, h: 4.2, wall: '#e8b8c8', trim: '#f4ead6', door: 23, win: 1},
];
export const DEPTH = 6;
// story spots
export const NOTICE: V3 = [5.3, 0, 0.9];          // notice board (two posts) in front of the pan shop
export const MILESTONE: V3 = [-7.6, 0, 3.0];      // yellow-capped U.P. milestone "AZAMGARH 0"
export const CAL_TOWN: V3 = [-11.6, 2.3, 0.03];   // big wall calendar on the chai stall
export const NAMEPLATE: V3 = [-15.55, 1.75, 0.03];
export const BIER: V3 = [-18.0, 0, 3.0];          // funeral bier (arthi)
export const PTABLE: V3 = [-14.4, 0, 2.7];        // pension-form table
export const BALLOT: V3 = [17.6, 0, 2.2];         // ballot box on a stool
export const BANNER: [number, number, number] = [-2.6, 2.6, 2.2];   // Mritak Sangh banner poles x0, x1, z
// office interior (back wall z = 0, left wall x = 26)
export const OFF = {x0: 26, x1: 34.5, z1: 7.5, h: 4.2};
export const DESK: V3 = [30.2, 0, 2.5];           // centre of the desk (1.9 x 0.85, 0.78 high)
export const DESK_W = 1.9, DESK_D = 0.85, DESK_H = 0.78;
export const CAL_OFF: V3 = [32.6, 2.2, 0.03];
export const FAN: V3 = [30.2, 3.55, 2.4];
// field
export const FIELD = {x0: -41, x1: -27, z0: -4, z1: 9};
export const STONE: V3 = [-31.6, 0, 3.2];         // boundary stone "ZAMEEN"
export const HUT: V3 = [-36.5, 0, -1.2];
// award hall
export const HALL = {x0: 41.5, x1: 54};
export const PODIUM: V3 = [48.4, 0, 2.0];
export const TREES: V3[] = [[-25.2, 0, 1.6], [-29, 0, -2.2], [-39.5, 0, 2.8], [25.6, 0, 1.4], [-13, 0, -7], [6, 0, -8], [18, 0, -7.5]];

export function indiaSolids(): Box[] {
  const o: Box[] = [];
  for (const s of SHOPS) o.push([s.x0, s.x1, 0, s.h, -DEPTH, 0.05, 'bldg ' + (s.sign ?? 'house')]);
  o.push([NOTICE[0] - 0.75, NOTICE[0] + 0.75, 0, 2.3, NOTICE[2] - 0.1, NOTICE[2] + 0.1, 'notice board']);
  o.push([MILESTONE[0] - 0.3, MILESTONE[0] + 0.3, 0, 0.95, MILESTONE[2] - 0.18, MILESTONE[2] + 0.18, 'milestone']);
  o.push([OFF.x0 - 0.2, OFF.x1, 0, OFF.h, -0.4, 0, 'office back wall'], [OFF.x0 - 0.2, OFF.x0, 0, OFF.h, -0.4, OFF.z1, 'office left wall']);
  o.push([DESK[0] - DESK_W / 2, DESK[0] + DESK_W / 2, 0, DESK_H, DESK[2] - DESK_D / 2, DESK[2] + DESK_D / 2, 'desk']);
  o.push([OFF.x0, OFF.x0 + 1.6, 0, 2.2, 0, 0.6, 'almirah']);
  o.push([BALLOT[0] - 0.35, BALLOT[0] + 0.35, 0, 1.1, BALLOT[2] - 0.3, BALLOT[2] + 0.3, 'ballot box']);
  o.push([PTABLE[0] - 0.5, PTABLE[0] + 0.5, 0, 0.75, PTABLE[2] - 0.35, PTABLE[2] + 0.35, 'pension table']);
  o.push([PODIUM[0] - 0.4, PODIUM[0] + 0.4, 0, 1.15, PODIUM[2] - 0.3, PODIUM[2] + 0.3, 'podium']);
  o.push([HUT[0] - 1.8, HUT[0] + 1.8, 0, 3.2, HUT[2] - 1.6, HUT[2] + 1.6, 'hut']);
  o.push([STONE[0] - 0.25, STONE[0] + 0.25, 0, 0.7, STONE[2] - 0.15, STONE[2] + 0.15, 'stone']);
  for (const t of TREES) o.push([t[0] - 0.3, t[0] + 0.3, 0, 6, t[2] - 0.3, t[2] + 0.3, 'tree']);
  o.push([HALL.x0, HALL.x1, 0, 9, -0.4, 0, 'hall backdrop'], [HALL.x0 - 0.2, HALL.x0 + 0.2, 0, 9, 0, 7.2, 'hall wall L'], [HALL.x1 - 0.2, HALL.x1 + 0.2, 0, 9, 0, 7.2, 'hall wall R']);
  return o;
}
