// LOOK - "Mritak": daylight in Azamgarh; the record room / award hall are practical-lit interiors.
import type {Tod} from '../../engine/look/look';
import {DESK} from '../../engine/kits/india/indiaData';
export const TOD: [number, Tod][] = [[0, 'day']];
const [dx, , dz] = DESK;
export const INTERIOR = {shots: ['officer', 'noloan', 'chacha', 'kaagaz', 'sawaal', 'saamne', 'alive', 'end'], centre: [dx, dz] as [number, number], pool: [dx, 0, dz + 0.5] as [number, number, number],
  lamp: [dx + 1.4, 3.7, dz + 2.4] as [number, number, number], lampPt: [dx, 3.2, dz + 0.6] as [number, number, number], cool: [27.2, 2.4, 1.2] as [number, number, number], warm: [dx, 2.9, dz + 1.0] as [number, number, number]};
/** night mood 0..1 (0 = none) */
export const MOOD = (_f: number) => 0;
/** engine v3: not the grocery store - no store lamp glows / light shafts */
export const STORE_FX = false;
