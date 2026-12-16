// Azamgarh, U.P. (India) 1976-2003 kit (engine v3): a small-town bazaar row with the tehsil office, Lal Bihari's house,
// a field, a tehsil record room interior and an award hall. Same language as the downtown kit: flat toon solids with
// vertex colours, painted canvas textures, dark ink (the ink pass outlines everything). Layout = indiaData.ts.
import React, {useMemo} from 'react';
import * as THREE from 'three';
import {mergeGeometries} from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import {LOOK_SKY, lookColor, lookToon, type Tod} from '../../look/look';
import {SHOPS, DEPTH, NOTICE, MILESTONE, CAL_TOWN, NAMEPLATE, BIER, PTABLE, BALLOT, BANNER, OFF, DESK, DESK_W, DESK_D, DESK_H, CAL_OFF, FAN, FIELD, STONE, HUT, HALL, PODIUM, TREES, type V3} from './indiaData';

const INK = '#241726', FONT = '"Archivo Black", Impact, sans-serif';
const cv = (w: number, h: number) => { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; };
const tex = (c: HTMLCanvasElement, rep = false) => { const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; if (rep) t.wrapS = t.wrapT = THREE.RepeatWrapping; return t; };
const R = (s: number) => () => ((s = (s * 16807 + 11) % 2147483647) / 2147483647);
const cl = (x: number, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const pop = (t: number) => { t = cl(t); return t < 1 ? 1 + 2.2 * Math.pow(t - 1, 3) + 1.2 * Math.pow(t - 1, 2) : 1; };

// ---------------- painted textures ----------------
function speck(g: CanvasRenderingContext2D, w: number, h: number, n: number, a: number, rnd: () => number, r = 2, rgb = '0,0,0') {
  for (let i = 0; i < n; i++) { g.fillStyle = `rgba(${rgb},${a * rnd()})`; g.beginPath(); g.arc(rnd() * w, rnd() * h, r * (0.4 + rnd()), 0, 7); g.fill(); } }
function paintPlaster() {   // 2 m tile: lime-wash unevenness, damp stains at the base, hairline cracks (multiplied by the vertex colour)
  const c = cv(256, 256), g = c.getContext('2d')!, rnd = R(3); g.fillStyle = '#ffffff'; g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 40; i++) { g.fillStyle = `rgba(120,90,60,${0.03 + rnd() * 0.05})`; g.beginPath(); g.ellipse(rnd() * 256, rnd() * 256, 20 + rnd() * 50, 10 + rnd() * 30, rnd() * 3, 0, 7); g.fill(); }
  speck(g, 256, 256, 500, 0.08, rnd, 1.5);
  g.strokeStyle = 'rgba(60,40,30,.25)'; g.lineWidth = 1.2; for (let i = 0; i < 5; i++) { let x = rnd() * 256, y = rnd() * 256; g.beginPath(); g.moveTo(x, y); for (let k = 0; k < 5; k++) { x += (rnd() - 0.5) * 30; y += rnd() * 18; g.lineTo(x, y); } g.stroke(); }
  return tex(c, true);
}
function paintDirt() {   // 4 m tile: packed earth with pebbles, tyre ruts and dry patches
  const c = cv(512, 512), g = c.getContext('2d')!, rnd = R(9); g.fillStyle = '#ffffff'; g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 60; i++) { g.fillStyle = `rgba(${rnd() < 0.5 ? '150,110,70' : '255,245,225'},${0.06 + rnd() * 0.08})`; g.beginPath(); g.ellipse(rnd() * 512, rnd() * 512, 30 + rnd() * 70, 14 + rnd() * 30, rnd() * 3, 0, 7); g.fill(); }
  speck(g, 512, 512, 1400, 0.2, rnd, 2, '90,60,40'); speck(g, 512, 512, 500, 0.3, rnd, 2.5, '255,250,235');
  return tex(c, true);
}
function paintCrops() {   // 2 m tile: rows of young wheat / mustard
  const c = cv(256, 256), g = c.getContext('2d')!, rnd = R(17); g.fillStyle = '#ffffff'; g.fillRect(0, 0, 256, 256);
  for (let y = 0; y < 256; y += 32) { g.fillStyle = 'rgba(90,60,30,.35)'; g.fillRect(0, y + 22, 256, 10);
    for (let x = 0; x < 256; x += 6) { g.strokeStyle = `rgba(${rnd() < 0.15 ? '240,200,40' : '40,90,30'},${0.5 + rnd() * 0.4})`; g.lineWidth = 2; g.beginPath(); g.moveTo(x, y + 22); g.lineTo(x + (rnd() - 0.5) * 6, y + 4 + rnd() * 8); g.stroke(); } }
  return tex(c, true);
}
function paintTiles() {   // 1 m: grey-green stone floor tiles of a government office
  const c = cv(256, 256), g = c.getContext('2d')!, rnd = R(23); for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { const v = 0.88 + rnd() * 0.12; g.fillStyle = `rgb(${255 * v | 0},${255 * v | 0},${250 * v | 0})`; g.fillRect(i * 64, j * 64, 64, 64); }
  g.strokeStyle = 'rgba(40,30,40,.35)'; g.lineWidth = 3; for (let k = 0; k <= 4; k++) { g.beginPath(); g.moveTo(k * 64, 0); g.lineTo(k * 64, 256); g.stroke(); g.beginPath(); g.moveTo(0, k * 64); g.lineTo(256, k * 64); g.stroke(); }
  speck(g, 256, 256, 300, 0.12, rnd, 1.5); return tex(c, true);
}
function paintThatch() { const c = cv(128, 128), g = c.getContext('2d')!, rnd = R(31); g.fillStyle = '#ffffff'; g.fillRect(0, 0, 128, 128);
  for (let i = 0; i < 400; i++) { g.strokeStyle = `rgba(120,80,30,${0.2 + rnd() * 0.3})`; g.lineWidth = 1.5; const x = rnd() * 128, y = rnd() * 128; g.beginPath(); g.moveTo(x, y); g.lineTo(x + (rnd() - 0.5) * 6, y + 10 + rnd() * 10); g.stroke(); }
  return tex(c, true); }
function paintSky() {
  const SK = LOOK_SKY.day, c = cv(2048, 512), g = c.getContext('2d')!, rnd = R(5), gr = g.createLinearGradient(0, 0, 0, 512);
  SK.stops.forEach(([k, col]) => gr.addColorStop(k, col)); g.fillStyle = gr; g.fillRect(0, 0, 2048, 512);
  for (let i = 0; i < 20; i++) { const x = rnd() * 2048, y = 40 + rnd() * 200, s = 0.6 + rnd() * 1.2; g.fillStyle = SK.cloud;
    for (let k = 0; k < 6; k++) { g.beginPath(); g.ellipse(x + k * 34 * s, y - Math.sin(k / 5 * Math.PI) * 18 * s, 44 * s, 26 * s, 0, 0, 7); g.fill(); } g.fillStyle = SK.cloudShade; g.fillRect(x - 40 * s, y + 8 * s, 240 * s, 10 * s); }
  // distant tree line + a temple shikhara and a water tank (small-town U.P. skyline)
  for (const [top, col] of [[392, 'rgba(118,150,120,.75)'], [420, 'rgba(92,128,100,.85)']] as [number, string][]) { g.fillStyle = col; let x = 0;
    while (x < 2048) { const r = 18 + rnd() * 34; g.beginPath(); g.arc(x, top + 40 - rnd() * 30, r, 0, 7); g.fill(); g.fillRect(x - r, top + 40, 2 * r, 200); x += r * 1.1; } }
  for (const x of [380, 1400]) { g.fillStyle = 'rgba(200,170,140,.85)'; g.beginPath(); g.moveTo(x - 30, 430); g.quadraticCurveTo(x - 18, 340, x, 300); g.quadraticCurveTo(x + 18, 340, x + 30, 430); g.fill(); g.fillStyle = 'rgba(200,80,40,.9)'; g.fillRect(x - 2, 270, 4, 30); g.beginPath(); g.moveTo(x + 2, 272); g.lineTo(x + 26, 280); g.lineTo(x + 2, 288); g.fill(); }
  g.fillStyle = 'rgba(170,175,185,.85)'; g.fillRect(980, 330, 90, 40); g.fillRect(990, 370, 8, 70); g.fillRect(1052, 370, 8, 70);
  return tex(c, true);
}
/** a text card (sign, poster, paper) - cached by key */
const CARDS = new Map<string, THREE.CanvasTexture>();
function card(key: string, w: number, h: number, draw: (g: CanvasRenderingContext2D, w: number, h: number) => void) {
  let t = CARDS.get(key); if (t) return t;
  const c = cv(w, h), g = c.getContext('2d')!; g.lineJoin = 'round'; g.textAlign = 'center'; g.textBaseline = 'middle'; draw(g, w, h); t = tex(c); CARDS.set(key, t); return t;
}
const fit = (g: CanvasRenderingContext2D, t: string, maxW: number, size: number) => { let s = size; g.font = `900 ${s}px ${FONT}`; while (g.measureText(t).width > maxW && s > 8) { s -= 2; g.font = `900 ${s}px ${FONT}`; } return s; };
const signTex = (t: string, bg: string, fg: string) => card(`sign:${t}:${bg}`, 1024, 192, (g, w, h) => {
  g.fillStyle = bg; g.fillRect(0, 0, w, h); g.lineWidth = 12; g.strokeStyle = fg; g.strokeRect(14, 14, w - 28, h - 28); g.lineWidth = 6; g.strokeStyle = INK; g.strokeRect(3, 3, w - 6, h - 6);
  g.fillStyle = fg; fit(g, t, w - 90, 104); g.fillText(t, w / 2, h / 2 + 6); });
/** paper / document with ruled lines and an optional big stamp */
function paperTex(key: string, title: string, lines: string[], o: {stamp?: string; stampCol?: string; sign?: string; signK?: number; bg?: string; w?: number; h?: number} = {}) {
  return card('paper:' + key, o.w ?? 512, o.h ?? 640, (g, w, h) => {
    g.fillStyle = o.bg ?? '#ece2c8'; g.fillRect(0, 0, w, h); g.lineWidth = 6; g.strokeStyle = INK; g.strokeRect(3, 3, w - 6, h - 6);
    g.fillStyle = INK; fit(g, title, w - 60, 46); g.fillText(title, w / 2, 62); g.fillRect(40, 96, w - 80, 5);
    g.textAlign = 'left'; lines.forEach((l, i) => { fit(g, l, w - 90, 34); g.fillText(l, 46, 150 + i * 58); });
    g.fillStyle = 'rgba(36,23,38,.18)'; for (let y = 150 + lines.length * 58; y < h - 60; y += 34) g.fillRect(46, y, w - 92, 3);
    if (o.sign !== undefined) { const k = o.signK ?? 1; g.save(); g.beginPath(); g.rect(40, h - 170, (w - 80) * k, 120); g.clip(); g.fillStyle = '#1f3b8a'; g.font = `italic 900 ${fit(g, o.sign, w - 100, 52)}px ${FONT}`; g.textAlign = 'center'; g.fillText(o.sign, w / 2, h - 112); g.restore(); g.fillStyle = INK; g.fillRect(60, h - 70, w - 120, 3); }
    if (o.stamp) { g.save(); g.translate(w / 2, h * 0.6); g.rotate(-0.22); g.textAlign = 'center'; g.textBaseline = 'middle'; const sc = o.stampCol ?? '#9a0010'; g.strokeStyle = sc; g.fillStyle = sc; g.lineWidth = 14; g.globalAlpha = 0.95;
      const s = fit(g, o.stamp, w * 0.6, 120), tw = Math.min(w * 0.76, g.measureText(o.stamp).width + 50); g.strokeRect(-tw / 2, -s * 0.75, tw, s * 1.5); g.fillText(o.stamp, 0, 6); g.restore(); }
  });
}

// ---------------- geometry builder (merged by material, vertex colours) ----------------
const BOX = new THREE.BoxGeometry(1, 1, 1), PLANE = new THREE.PlaneGeometry(1, 1), CYL = new THREE.CylinderGeometry(1, 1, 1, 16), SPH = new THREE.SphereGeometry(1, 14, 10), CONE = new THREE.ConeGeometry(1, 1, 16);
const _m = new THREE.Matrix4(), _q = new THREE.Quaternion(), _e = new THREE.Euler(), _c = new THREE.Color();
class Build {
  B: Record<string, THREE.BufferGeometry[]> = {};
  add(k: string, geo: THREE.BufferGeometry, col: string, p: V3, s: V3, r: V3 = [0, 0, 0], uvs?: [number, number]) {
    _m.compose(new THREE.Vector3(...p), _q.setFromEuler(_e.set(...r)), new THREE.Vector3(...s));
    const c = (geo.index ? geo.toNonIndexed() : geo.clone()); c.applyMatrix4(_m); const n = c.attributes.position.count, A = new Float32Array(n * 3); _c.copy(lookColor(col));
    for (let i = 0; i < n; i++) A.set([_c.r, _c.g, _c.b], i * 3); c.setAttribute('color', new THREE.BufferAttribute(A, 3));
    if (uvs) { const P = c.attributes.position, N = c.attributes.normal, uv = c.attributes.uv as THREE.BufferAttribute;
      for (let i = 0; i < n; i++) { const nx = Math.abs(N.getX(i)), ny = Math.abs(N.getY(i)), x = P.getX(i), y = P.getY(i), z = P.getZ(i);
        if (ny > 0.7) uv.setXY(i, x / uvs[0], z / uvs[1]); else if (nx > 0.7) uv.setXY(i, z / uvs[0], y / uvs[1]); else uv.setXY(i, x / uvs[0], y / uvs[1]); } }
    (this.B[k] ??= []).push(c);
  }
  box(k: string, col: string, p: V3, s: V3, r?: V3, uvs?: [number, number]) { this.add(k, BOX, col, p, s, r, uvs); }
}
const dark = (c: string, k = 0.7) => '#' + new THREE.Color(c).multiplyScalar(k).getHexString();

function shop(b: Build, s: (typeof SHOPS)[number]) {
  const w = s.x1 - s.x0, cx = (s.x0 + s.x1) / 2, rnd = R(Math.round(cx * 17 + 500));
  b.box('plaster', s.wall, [cx, s.h / 2, -DEPTH / 2], [w, s.h, DEPTH], undefined, [2, 2]);
  b.box('col', s.trim, [cx, s.h - 0.12, 0.08], [w + 0.1, 0.24, 0.3]); b.box('col', dark(s.trim, 0.85), [cx, s.h + 0.12, -0.2], [w + 0.1, 0.24, 0.6]);   // parapet
  b.box('col', dark(s.wall, 0.75), [cx, 0.25, 0.04], [w, 0.5, 0.1]);   // plinth
  if (s.h < 3) { for (let x = s.x0 + 0.6; x < s.x1; x += 1.6) b.box('col', s.trim, [x, s.h + 0.12, 0.0], [0.34, 0.5, 0.34]); return; }   // compound wall piers
  if (s.door !== undefined) { const dx = s.door; b.box('col', '#5a3a2a', [dx, 1.1, 0.03], [1.1, 2.2, 0.06]); b.box('col', '#7a4a2a', [dx - 0.27, 1.1, 0.115], [0.5, 2.05, 0.04]); b.box('col', '#7a4a2a', [dx + 0.27, 1.1, 0.115], [0.5, 2.05, 0.04]);   // leaves stand proud of the plinth (no z-fighting)
    b.box('col', s.trim, [dx, 2.28, 0.08], [1.4, 0.16, 0.16]); for (const e of [-1, 1]) b.box('col', s.trim, [dx + e * 0.62, 1.1, 0.08], [0.12, 2.2, 0.14]);
    b.box('col', '#c8b890', [dx, 0.06, 0.4], [1.4, 0.12, 0.8]); }   // step
  const nw = s.win ?? (w > 4.5 ? 1 : 0); const wins: number[] = [];
  for (let i = 0; i < nw; i++) { const x = s.x0 + (w * (i + 0.5)) / nw; if (s.door !== undefined && Math.abs(x - s.door) < 1.3) continue; wins.push(x); }
  for (const x of wins) { b.box('col', '#2c3a4a', [x, 1.55, 0.02], [0.9, 1.1, 0.04]); for (let k = -2; k <= 2; k++) b.box('col', '#3a3a40', [x + k * 0.18, 1.55, 0.06], [0.04, 1.1, 0.04]);
    b.box('col', s.trim, [x, 2.18, 0.08], [1.15, 0.14, 0.16]); b.box('col', s.trim, [x, 0.95, 0.1], [1.15, 0.1, 0.2]);
    if (rnd() < 0.6) b.box('col', ['#c8432a', '#2f6f73', '#f2b234'][Math.floor(rnd() * 3)], [x - 0.3, 1.6, 0.09], [0.3, 1.0, 0.02]); }   // half-drawn curtain
  if (s.h > 5) { for (let i = 0; i < 3; i++) { const x = s.x0 + w * (i + 0.5) / 3; b.box('col', '#2c3a4a', [x, s.h - 2.0, 0.02], [1.0, 1.4, 0.04]); b.box('col', s.trim, [x, s.h - 1.22, 0.08], [1.25, 0.14, 0.16]); b.box('col', s.trim, [x, s.h - 2.75, 0.1], [1.25, 0.12, 0.2]);
      for (let k = -2; k <= 2; k++) b.box('col', '#3a3a40', [x + k * 0.2, s.h - 2.0, 0.06], [0.04, 1.4, 0.04]); }
    b.box('col', s.trim, [cx, 3.3, 0.08], [w, 0.16, 0.2]); }
  if (s.awn) { b.box('col', s.awn, [cx, 2.6, 0.55], [w - 0.4, 0.06, 1.1], [0.32, 0, 0]); for (const e of [-1, 1]) b.box('col', '#6a4a2a', [cx + e * (w / 2 - 0.35), 1.25, 1.02], [0.07, 2.5, 0.07]); }
  // wall electric meter box + a bicycle-sized smear of posters (life on the walls)
  if (rnd() < 0.7) b.box('col', '#3a4a5a', [s.x1 - 0.5, 2.0, 0.05], [0.35, 0.45, 0.1]);
}
function tree(b: Build, p: V3, k = 1) {
  b.add('col', CYL, '#6a4a32', [p[0], 1.6 * k, p[2]], [0.22 * k, 3.2 * k, 0.22 * k]);
  const rnd = R(Math.round(p[0] * 31 + p[2] * 7 + 999)); for (let i = 0; i < 7; i++) { const a = rnd() * 6.28, r = rnd() * 1.1 * k;
    b.add('col', SPH, ['#4f8a3e', '#5f9a44', '#3f7a38'][i % 3], [p[0] + Math.cos(a) * r, (3.4 + rnd() * 1.6) * k, p[2] + Math.sin(a) * r * 0.7], [1.3 * k, 1.0 * k, 1.2 * k]); }
}

const SKY_T = () => (typeof document === 'undefined' ? null : paintSky());
export type IndiaFx = {
  cal?: string; offCal?: string;            // wall calendar texts (town / office)
  stamp?: number; stampAlive?: number;      // notice board: DEAD stamp pop 0..1 / green ZINDA stamp
  file?: number; fileAlive?: number;        // desk file: DEAD stamp 0..1 / ZINDA stamp 0..1
  money?: number; moneyX?: number;          // bribe notes on the desk (0 hidden .. 1) and slide offset (m)
  register?: number;                        // big record register open on the desk
  book?: [number, number, number, number];  // rulebook flying: x, y, z, spin
  plate?: number;                           // 'MRITAK' added to the nameplate
  letter?: number; form?: number;           // signature reveal / widow pension form on the table
  bier?: number; poster?: number; ballot?: number; banner?: number; count?: number; trophy?: number; endPaper?: number; fan?: number;
};

export const Azamgarh: React.FC<{tod?: Tod}> = () => {
  const out = useMemo(() => {
    const b = new Build();
    for (const s of SHOPS) shop(b, s);
    // tehsil office extras: porch columns, steps, flag pole
    for (const x of [-3.2, -1.4, 1.4, 3.2]) { b.add('col', CYL, '#f6eedc', [x, 1.6, 0.9], [0.17, 3.2, 0.17]); b.box('col', '#e8d8b0', [x, 0.11, 0.9], [0.5, 0.22, 0.5]); }
    b.box('col', '#efe0c0', [0, 3.3, 0.95], [8.2, 0.3, 1.9]); b.box('col', '#b2391f', [0, 3.5, 1.85], [8.2, 0.14, 0.1]);
    b.box('col', '#d8c8a0', [0, 0.08, 1.3], [5.2, 0.16, 1.2]); b.box('col', '#cfbf98', [0, 0.2, 0.75], [5.0, 0.16, 0.5]);
    b.add('col', CYL, '#e8e8e8', [3.7, 9.0, -1], [0.05, 3.0, 0.05]);
    // notice board on two posts
    { const [x, , z] = NOTICE; for (const e of [-0.65, 0.65]) b.box('col', '#5a3a2a', [x + e, 1.15, z], [0.1, 2.3, 0.1]); b.box('col', '#7a4a2a', [x, 1.55, z + 0.02], [1.5, 1.2, 0.08]); b.box('col', '#3a5a3a', [x, 1.55, z + 0.07], [1.36, 1.06, 0.02]); b.box('col', '#5a3a2a', [x, 2.22, z + 0.05], [1.62, 0.1, 0.24]); }
    // milestone
    { const [x, , z] = MILESTONE; b.box('col', '#f4f0e4', [x, 0.3, z], [0.5, 0.6, 0.26]); b.add('col', CYL, '#f2b234', [x, 0.6, z], [0.25, 0.26, 0.13], [Math.PI / 2, 0, 0]); b.box('col', '#f2b234', [x, 0.62, z], [0.5, 0.06, 0.26]); }
    // hand pump + charpai by the chai stall
    b.add('col', CYL, '#3f6a4a', [-8.8, 0.5, 2.0], [0.08, 1.0, 0.08]); b.box('col', '#3f6a4a', [-8.65, 1.0, 2.0], [0.5, 0.06, 0.06], [0, 0, 0.4]); b.box('col', '#b8b0a0', [-8.8, 0.05, 2.0], [0.7, 0.1, 0.7]);
    b.box('col', '#8a5a32', [-12.2, 0.42, 1.6], [1.9, 0.08, 0.9]); for (const [dx, dz] of [[-0.85, -0.38], [0.85, -0.38], [-0.85, 0.38], [0.85, 0.38]]) b.box('col', '#6a4a2a', [-12.2 + dx, 0.2, 1.6 + dz], [0.08, 0.42, 0.08]);
    b.box('col', '#e8d8a8', [-12.2, 0.47, 1.6], [1.75, 0.03, 0.78]);
    // trees, electric poles (no wires), bicycle-height clutter
    TREES.forEach((t, i) => tree(b, t, i > 3 ? 1.3 : 1));
    for (const x of [-21.8, -8.2, 12.4, 22.2]) { b.box('col', '#9a9a9a', [x, 3.4, 0.5], [0.14, 6.8, 0.14]); b.box('col', '#7a7a7a', [x, 6.5, 0.5], [1.2, 0.08, 0.08]); }
    // ground: dusty earth everywhere, a darker road strip, field rows
    b.box('dirt', '#d8b88a', [0, -0.05, 10], [200, 0.1, 120], undefined, [4, 4]);
    b.box('dirt', '#c4a176', [-2, -0.04, 7.2], [70, 0.1, 5.4], undefined, [4, 4]);
    b.box('crops', '#7fae4a', [(FIELD.x0 + FIELD.x1) / 2, -0.035, (FIELD.z0 + FIELD.z1) / 2], [FIELD.x1 - FIELD.x0, 0.1, FIELD.z1 - FIELD.z0], undefined, [2, 2]);
    for (let x = FIELD.x0; x <= FIELD.x1; x += 0.5) b.box('col', '#a07a4a', [x, 0.08, FIELD.z1], [0.08, 0.16, 0.08]);   // field edge stakes
    // field: boundary stone, hut with thatch
    { const [x, , z] = STONE; b.box('col', '#d8d0c0', [x, 0.32, z], [0.42, 0.64, 0.2]); b.add('col', SPH, '#d8d0c0', [x, 0.64, z], [0.21, 0.1, 0.1]); }
    { const [x, , z] = HUT; b.box('plaster', '#d8a878', [x, 1.1, z], [3.2, 2.2, 2.8], undefined, [2, 2]); b.add('thatch', CONE, '#e0b860', [x, 2.9, z], [2.6, 1.6, 2.4], [0, Math.PI / 4, 0]); b.box('col', '#5a3a2a', [x + 0.4, 0.85, z + 1.41], [0.8, 1.7, 0.04]); }
    // office interior: back wall (green oil paint over cream), left wall, stone floor, almirah, window, desk, chairs, files
    { const {x0, x1, z1, h} = OFF, cx = (x0 + x1) / 2;
      b.box('plaster', '#cfe0c4', [cx, h / 2 + 1.2, -0.2], [x1 - x0, h - 2.4 + 2.4, 0.4], undefined, [2, 2]); b.box('plaster', '#5f8a6a', [cx, 0.6, -0.15], [x1 - x0, 1.2, 0.32], undefined, [2, 2]); b.box('col', '#3f6a4a', [cx, 1.22, -0.0], [x1 - x0, 0.06, 0.06]);
      b.box('plaster', '#cfe0c4', [x0 - 0.1, h / 2, z1 / 2], [0.2, h, z1], undefined, [2, 2]); b.box('plaster', '#5f8a6a', [x0 + 0.02, 0.6, z1 / 2], [0.1, 1.2, z1], undefined, [2, 2]);
      b.box('tiles', '#c8cfc0', [cx, 0.005, z1 / 2], [x1 - x0, 0.02, z1], undefined, [1, 1]);
      b.box('col', '#6a7a8a', [x0 + 0.8, 1.1, 0.3], [1.5, 2.2, 0.55]); b.box('col', '#4a5a6a', [x0 + 0.8, 1.1, 0.58], [0.02, 2.1, 0.02]);   // steel almirah
      for (let k = 0; k < 4; k++) for (let j = 0; j < 3; j++) b.box('col', ['#e8d8b0', '#d8c090', '#f0e4c8'][(k + j) % 3], [27.2 + k * 0.55, 2.45 + j * 0.16, 0.25], [0.46, 0.14, 0.4]);   // file bundles on top
      for (let k = 0; k < 4; k++) b.box('col', '#c8202a', [27.2 + k * 0.55, 2.62, 0.25], [0.04, 0.5, 0.42]);
      b.box('col', '#2c3a4a', [28.6, 2.2, 0.03], [1.3, 1.3, 0.04]); for (let k = -3; k <= 3; k++) b.box('col', '#3a3a40', [28.6 + k * 0.17, 2.2, 0.07], [0.035, 1.3, 0.035]); b.box('col', '#f4ead6', [28.6, 1.5, 0.1], [1.5, 0.1, 0.2]);
      const [dx, , dz] = DESK; b.box('col', '#3a2a24', [dx, DESK_H - 0.03, dz], [DESK_W, 0.06, DESK_D]); b.box('col', '#33251f', [dx, DESK_H / 2 - 0.05, dz + DESK_D / 2 - 0.03], [DESK_W - 0.05, DESK_H - 0.1, 0.04]);
      for (const e of [-1, 1]) b.box('col', '#33251f', [dx + e * (DESK_W / 2 - 0.05), DESK_H / 2 - 0.05, dz], [0.08, DESK_H - 0.1, DESK_D - 0.04]);
      b.box('col', '#2f5a3a', [dx, DESK_H + 0.005, dz], [DESK_W - 0.2, 0.012, DESK_D - 0.2]);   // green desk baize
      for (let k = 0; k < 5; k++) b.box('col', ['#e8d8b0', '#d8c090', '#f0e4c8'][k % 3], [dx - 0.65, DESK_H + 0.04 + k * 0.075, dz - 0.15 + (k % 2) * 0.03], [0.42, 0.07, 0.3], [0, (k % 3 - 1) * 0.1, 0]);
      b.box('col', '#c8202a', [dx - 0.65, DESK_H + 0.2, dz - 0.15], [0.03, 0.4, 0.32]);
      b.box('col', '#8a5a32', [dx, 0.48, dz - 0.75], [0.55, 0.06, 0.5]); b.box('col', '#8a5a32', [dx, 0.85, dz - 1.0], [0.55, 0.7, 0.06]); for (const [a, c] of [[-0.24, -0.97], [0.24, -0.97], [-0.24, -0.53], [0.24, -0.53]]) b.box('col', '#5a3420', [dx + a, 0.24, dz + c], [0.05, 0.48, 0.05]);   // officer chair
      b.box('col', '#f2e3c0', [dx + 0.7, DESK_H + 0.03, dz + 0.2], [0.28, 0.04, 0.08]);   // nameplate block (texture below)
      b.add('col', CYL, '#3a3a40', [dx + 0.45, DESK_H + 0.06, dz - 0.2], [0.07, 0.1, 0.07]); b.add('col', CYL, '#c8202a', [dx + 0.45, DESK_H + 0.13, dz - 0.2], [0.04, 0.05, 0.04]);   // stamp pad + stamp
      b.add('col', CYL, '#3a3a40', [FAN[0], (FAN[1] + OFF.h) / 2 + 0.1, FAN[2]], [0.025, OFF.h - FAN[1] + 0.2, 0.025]); b.add('col', CYL, '#e8e4dc', [FAN[0], FAN[1], FAN[2]], [0.16, 0.14, 0.16]);
      b.box('col', '#3a3a40', [cx, h + 0.1, FAN[2]], [x1 - x0, 0.1, 0.1]);   // ceiling beam that carries the fan
      for (let k = 0; k < 3; k++) b.box('col', '#7a5a3a', [x1 - 1.2, 0.4 + k * 0.6, 0.35], [1.4, 0.05, 0.5]); for (let k = 0; k < 6; k++) b.box('col', ['#e8d8b0', '#d8c090'][k % 2], [x1 - 1.6 + (k % 3) * 0.4, 0.52 + Math.floor(k / 3) * 0.6, 0.35], [0.36, 0.18, 0.42]);   // open rack with files
    }
    // award hall: deep red curtain wall, wooden floor carpet, podium
    { const {x0, x1} = HALL, cx = (x0 + x1) / 2; b.box('col', '#8a1f2a', [cx, 4.5, -0.2], [x1 - x0, 9, 0.4]); for (let x = x0 + 0.3; x < x1; x += 0.6) b.box('col', '#6a1620', [x, 4.5, 0.02], [0.18, 9, 0.08]);
      for (const e of [x0, x1]) b.box('col', '#5a1018', [e, 4.5, 3.5], [0.4, 9, 7.4]); b.box('col', '#f2b234', [cx, 8.2, 0.1], [x1 - x0, 0.5, 0.3]);
      b.box('col', '#b2391f', [cx, 0.012, 3.0], [x1 - x0 - 1, 0.02, 4.5]); b.box('col', '#f2b234', [cx, 0.016, 0.85], [x1 - x0 - 1, 0.02, 0.1]);
      const [px, , pz] = PODIUM; b.box('col', '#3a2a24', [px, 0.55, pz], [0.7, 1.1, 0.5]); b.box('col', '#3e2418', [px, 1.12, pz], [0.8, 0.06, 0.6]); b.box('col', '#f2b234', [px, 0.7, pz + 0.26], [0.5, 0.3, 0.02]); }
    const MATS: Record<string, THREE.Material> = {
      col: lookToon({vertexColors: true}), plaster: lookToon({map: paintPlaster(), vertexColors: true}), dirt: lookToon({map: paintDirt(), vertexColors: true}),
      crops: lookToon({map: paintCrops(), vertexColors: true}), tiles: lookToon({map: paintTiles(), vertexColors: true}), thatch: lookToon({map: paintThatch(), vertexColors: true}),
    };
    const meshes: THREE.Object3D[] = [];
    for (const [k, list] of Object.entries(b.B)) { const geo = mergeGeometries(list.map((g) => { if (g.attributes.uv1) g.deleteAttribute('uv1'); return g; }))!; const m = new THREE.Mesh(geo, MATS[k]);
      m.castShadow = !['dirt', 'crops', 'tiles'].includes(k); m.receiveShadow = true; m.frustumCulled = false; meshes.push(m); }
    // painted signs / static cards
    const q = (t: THREE.Texture, p: V3, s: [number, number], r: V3 = [0, 0, 0]) => { const m = new THREE.Mesh(PLANE, lookToon({map: t, transparent: false})); m.position.set(...p); m.scale.set(s[0], s[1], 1); m.rotation.set(...r); m.receiveShadow = true; meshes.push(m); };
    for (const s of SHOPS) if (s.sign) { const w = s.x1 - s.x0, big = s.h > 5; q(signTex(s.sign, s.signBg!, s.signFg!), [(s.x0 + s.x1) / 2, big ? 4.15 : 3.15, big ? 1.92 : 0.12], [big ? 6.6 : w - 0.6, big ? 0.9 : 0.62]); }
    q(card('milestone', 256, 256, (g, w, h) => { g.fillStyle = '#f4f0e4'; g.fillRect(0, 0, w, h); g.fillStyle = '#f2b234'; g.fillRect(0, 0, w, 70); g.fillStyle = INK; fit(g, 'AZAMGARH', w - 20, 52); g.fillText('AZAMGARH', w / 2, 120); g.font = `900 64px ${FONT}`; g.fillText('0', w / 2, 190); g.lineWidth = 8; g.strokeRect(4, 4, w - 8, h - 8); }),
      [MILESTONE[0], 0.36, MILESTONE[2] + 0.135], [0.48, 0.5]);
    q(card('zameen', 256, 192, (g, w, h) => { g.fillStyle = '#d8d0c0'; g.fillRect(0, 0, w, h); g.fillStyle = '#7a2f1c'; fit(g, 'ZAMEEN', w - 24, 60); g.fillText('ZAMEEN', w / 2, h / 2 - 18); g.font = `900 34px ${FONT}`; g.fillStyle = INK; g.fillText('KHASRA 108', w / 2, h / 2 + 40); }), [STONE[0], 0.36, STONE[2] + 0.105], [0.4, 0.3]);
    q(signTex('LEKHPAL', '#f2e3c0', INK), [DESK[0] + 0.7, DESK_H + 0.05, DESK[2] + 0.245], [0.27, 0.06]);
    q(card('office-sign', 768, 192, (g, w, h) => { g.fillStyle = '#f4ead6'; g.fillRect(0, 0, w, h); g.lineWidth = 8; g.strokeStyle = '#7a2f1c'; g.strokeRect(6, 6, w - 12, h - 12); g.fillStyle = '#7a2f1c'; fit(g, 'TEHSIL RECORD ROOM', w - 60, 70); g.fillText('TEHSIL RECORD ROOM', w / 2, h / 2 + 4); }),
      [30.6, 3.35, 0.03], [2.6, 0.65]);
    q(card('hall-banner', 1024, 256, (g, w, h) => { g.fillStyle = '#f4ead6'; g.fillRect(0, 0, w, h); g.lineWidth = 12; g.strokeStyle = '#f2b234'; g.strokeRect(10, 10, w - 20, h - 20); g.fillStyle = '#7a1620'; fit(g, 'IG NOBEL PEACE PRIZE', w - 80, 92); g.fillText('IG NOBEL PEACE PRIZE', w / 2, 100); g.fillStyle = INK; g.font = `900 70px ${FONT}`; g.fillText('2003', w / 2, 192); }),
      [(HALL.x0 + HALL.x1) / 2, 3.7, 0.08], [5.6, 1.4]);
    q(card('poster-wall', 1024, 512, (g, w, h) => { g.fillStyle = '#f4efe2'; g.fillRect(0, 0, w, h); g.fillStyle = '#2f6f73'; fit(g, 'CHUNAV 1989', w - 100, 120); g.fillText('CHUNAV 1989', w / 2, 120); g.fillStyle = '#c8432a'; fit(g, 'AMETHI', w - 100, 140); g.fillText('AMETHI', w / 2, 290); g.fillStyle = INK; g.font = `900 60px ${FONT}`; g.fillText('VOTE DEIN', w / 2, 430); }),
      [14.9, 1.45, 0.08], [3.2, 1.6]);
    const sky = new THREE.Mesh(new THREE.CylinderGeometry(190, 190, 150, 48, 1, true), new THREE.MeshBasicMaterial({map: SKY_T(), side: THREE.BackSide, fog: false})); sky.position.set(0, 55, 10); meshes.push(sky);
    (sky.material as THREE.MeshBasicMaterial).map!.repeat.set(2, 1);
    const cap = new THREE.Mesh(new THREE.CircleGeometry(190, 32), new THREE.MeshBasicMaterial({color: LOOK_SKY.day.cap, side: THREE.DoubleSide, fog: false})); cap.rotation.x = Math.PI / 2; cap.position.set(0, 130, 10); meshes.push(cap);
    return meshes;
  }, []);
  return <group>{out.map((o, i) => <primitive key={i} object={o} />)}</group>;
};

// ---------------- dynamic props (driven by the story's stage fx) ----------------
const MAT = new Map<string, THREE.Material>();
const tm = (t: THREE.Texture, key: string, alpha = false) => { let m = MAT.get(key); if (!m) { m = lookToon({map: t, transparent: alpha, alphaTest: alpha ? 0.4 : 0, side: THREE.DoubleSide}); MAT.set(key, m); } return m; };
const cm = (c: string) => { let m = MAT.get('c' + c); if (!m) { m = lookToon({color: c}); MAT.set('c' + c, m); } return m; };
const calTex = (t: string) => card('cal:' + t, 384, 512, (g, w, h) => { g.fillStyle = '#fbf3e0'; g.fillRect(0, 0, w, h); g.fillStyle = '#c8432a'; g.fillRect(0, 0, w, 120); g.fillStyle = '#fbf3e0'; fit(g, 'CALENDAR', w - 40, 60); g.fillText('CALENDAR', w / 2, 64);
  const parts = t.split('|'); g.fillStyle = INK; if (parts.length > 1) { fit(g, parts[0], w - 40, 110); g.fillText(parts[0], w / 2, 230); fit(g, parts[1], w - 40, 130); g.fillText(parts[1], w / 2, 390); } else { fit(g, t, w - 30, 150); g.fillText(t, w / 2, 320); }
  g.lineWidth = 8; g.strokeStyle = INK; g.strokeRect(4, 4, w - 8, h - 8); g.fillStyle = '#3a3a40'; for (const x of [90, 290]) { g.beginPath(); g.arc(x, 18, 10, 0, 7); g.fill(); } });
const Q: React.FC<{m: THREE.Material; p: V3; s: [number, number]; r?: V3; sc?: number}> = ({m, p, s, r = [0, 0, 0], sc = 1}) => sc <= 0.001 ? null : <mesh geometry={PLANE} material={m} position={p} rotation={r} scale={[s[0] * sc, s[1] * sc, 1]} />;
const Bx: React.FC<{c: string; p: V3; s: V3; r?: V3}> = ({c, p, s, r = [0, 0, 0]}) => <mesh geometry={BOX} material={cm(c)} position={p} scale={s} rotation={r} castShadow receiveShadow />;

export const IndiaProps: React.FC<{fx: IndiaFx; f: number}> = ({fx, f}) => {
  const T = (k: keyof IndiaFx) => (fx[k] as number | undefined) ?? 0;
  const [dx, , dz] = DESK;
  const flat: V3 = [-Math.PI / 2, 0, 0];
  return (<>
    {/* calendars */}
    <Q m={tm(calTex(fx.cal ?? '1976'), 'calT:' + (fx.cal ?? '1976'))} p={CAL_TOWN} s={[1.3, 1.73]} />
    <Q m={tm(calTex(fx.offCal ?? '1976'), 'calO:' + (fx.offCal ?? '1976'))} p={CAL_OFF} s={[1.05, 1.4]} />
    {/* notice board: Lal Bihari's record with the DEAD stamp popping on */}
    <Q m={tm(paperTex('nb', 'NAAM: LAL BIHARI', ['GAON: KHALILABAD', 'ZILA: AZAMGARH', 'STATUS:']), 'nb')} p={[NOTICE[0] - 0.3, 1.55, NOTICE[2] + 0.09]} s={[0.62, 0.78]} r={[0, 0, 0.03]} />
    <Q m={tm(paperTex('nb2', 'SUCHNA', ['BIJLI BILL', 'KHASRA KHATAUNI', '1976']), 'nb2')} p={[NOTICE[0] + 0.36, 1.6, NOTICE[2] + 0.085]} s={[0.5, 0.62]} r={[0, 0, -0.05]} />
    {T('stamp') > 0 && <Q m={tm(card('stampDead', 512, 256, (g, w, h) => { g.strokeStyle = '#c8202a'; g.fillStyle = '#c8202a'; g.lineWidth = 18; g.strokeRect(14, 14, w - 28, h - 28); fit(g, 'MRIT / DEAD', w - 70, 110); g.fillText('MRIT / DEAD', w / 2, h / 2 + 6); }), 'stampDead', true)}
      p={[NOTICE[0] - 0.3, 1.38, NOTICE[2] + 0.1]} s={[0.66, 0.33]} r={[0, 0, -0.2]} sc={pop(T('stamp'))} />}
    {/* office desk: register, file with stamps, bribe money */}
    {T('register') > 0 && <group position={[dx + 0.1, DESK_H + 0.025, dz + 0.05]} rotation={[0, 0, 0]}>
      <Bx c={'#7a2f1c'} p={[0, 0, 0]} s={[0.75, 0.03, 0.5]} />
      <Q m={tm(paperTex('reg', 'KHATAUNI REGISTER', ['LAL BIHARI ....... MRIT', 'RAM LAL ........... JIVIT', 'SHYAM ............ JIVIT', 'CHAUTHI ........... MRIT'], {w: 768, h: 512}), 'reg')} p={[0, 0.02, 0]} s={[0.7, 0.46]} r={flat} />
    </group>}
    {(T('file') > 0 || T('fileAlive') > 0 || T('endPaper') > 0) && (() => {
      const end = T('endPaper') > 0, alive = T('fileAlive') > 0, k = end ? T('endPaper') : alive ? T('fileAlive') : T('file');
      const key = end ? 'endp' : alive ? 'filealive' : 'filedead';
      const t = end ? paperTex('end' + (k > 0.5 ? 1 : 0), 'SARKARI RECORD', ['NAAM: AAP', 'PITA: ...........', 'GAON: ...........', 'STATUS:'], {stamp: k > 0.5 ? 'MRIT / DEAD' : undefined})
        : alive ? paperTex('alive', 'SARKARI RECORD', ['NAAM: LAL BIHARI', 'GAON: KHALILABAD', 'ZILA: AZAMGARH', 'STATUS:'], {stamp: 'ZINDA / ALIVE', stampCol: '#0a5a22'})
        : paperTex('dead' + (k > 0.5 ? 1 : 0), 'SARKARI RECORD', ['NAAM: LAL BIHARI', 'GAON: KHALILABAD', 'ZILA: AZAMGARH', 'STATUS:'], {stamp: k > 0.5 ? 'MRIT / DEAD' : undefined});
      return <group position={[dx + 0.12, DESK_H + 0.03, dz + 0.1]} rotation={[0, -0.12, 0]}>
        <Bx c={'#d8c090'} p={[0, 0, 0]} s={[0.56, 0.02, 0.7]} />
        <Q m={tm(t, key + (k > 0.5 ? 1 : 0))} p={[0, 0.012, 0]} s={[0.5, 0.62]} r={flat} />
      </group>; })()}
    {T('money') > 0 && <group position={[dx + 0.55 - T('moneyX'), DESK_H + 0.02, dz + 0.25]} scale={pop(T('money'))}>
      {[0, 1, 2].map((i) => <group key={i} position={[i * 0.04, 0.008 * i, -i * 0.03]} rotation={[0, 0.2 - i * 0.15, 0]}>
        <Q m={tm(card('note100', 512, 256, (g, w, h) => { g.fillStyle = '#9ec8a0'; g.fillRect(0, 0, w, h); g.lineWidth = 10; g.strokeStyle = '#3f6a4a'; g.strokeRect(10, 10, w - 20, h - 20); g.fillStyle = '#2e5a3a'; g.font = `900 120px ${FONT}`; g.fillText('100', w * 0.62, h / 2 + 8); g.beginPath(); g.arc(120, h / 2, 60, 0, 7); g.lineWidth = 8; g.stroke(); g.font = `900 40px ${FONT}`; g.fillText('RS', 120, h / 2 + 4); }), 'note100')}
          p={[0, 0, 0]} s={[0.34, 0.17]} r={flat} />
      </group>)}
    </group>}
    {/* flying rulebook */}
    {fx.book && <group position={[fx.book[0], fx.book[1], fx.book[2]]} rotation={[fx.book[3] * 0.6, fx.book[3], fx.book[3] * 0.3]}>
      <Bx c={'#2a5f9a'} p={[0, 0, 0]} s={[0.32, 0.42, 0.07]} />
      <Q m={tm(card('rulebook', 256, 320, (g, w, h) => { g.fillStyle = '#2a5f9a'; g.fillRect(0, 0, w, h); g.strokeStyle = '#f2b234'; g.lineWidth = 10; g.strokeRect(14, 14, w - 28, h - 28); g.fillStyle = '#fbf3e0'; fit(g, 'RULE', w - 40, 70); g.fillText('RULE', w / 2, 120); fit(g, 'BOOK', w - 40, 70); g.fillText('BOOK', w / 2, 200); }), 'rulebook')} p={[0, 0, 0.037]} s={[0.31, 0.41]} />
    </group>}
    {/* nameplate: LAL BIHARI + MRITAK popping in */}
    <Q m={tm(card('plate', 512, 256, (g, w, h) => { g.fillStyle = '#2f4f3a'; g.fillRect(0, 0, w, h); g.lineWidth = 10; g.strokeStyle = '#f2e3c0'; g.strokeRect(10, 10, w - 20, h - 20); g.fillStyle = '#f2e3c0'; fit(g, 'LAL BIHARI', w - 80, 80); g.fillText('LAL BIHARI', w / 2, 92); }), 'plate')} p={NAMEPLATE} s={[0.9, 0.45]} />
    {T('plate') > 0 && <Q m={tm(card('mritak', 512, 160, (g, w, h) => { g.fillStyle = '#c8202a'; g.fillRect(0, 0, w, h); g.lineWidth = 8; g.strokeStyle = '#fbf3e0'; g.strokeRect(8, 8, w - 16, h - 16); g.fillStyle = '#fbf3e0'; fit(g, '"MRITAK"', w - 60, 100); g.fillText('"MRITAK"', w / 2, h / 2 + 6); }), 'mritak')}
      p={[NAMEPLATE[0], NAMEPLATE[1] - 0.2, NAMEPLATE[2] + 0.01]} s={[0.82, 0.26]} r={[0, 0, -0.06]} sc={pop(T('plate'))} />}
    {/* pension table with the letter / form */}
    {(T('letter') > 0 || T('form') > 0) && <group position={[PTABLE[0], 0, PTABLE[2]]}>
      <Bx c={'#8a5a32'} p={[0, 0.72, 0]} s={[1.0, 0.05, 0.7]} />{[[-0.44, -0.3], [0.44, -0.3], [-0.44, 0.3], [0.44, 0.3]].map(([a, c], i) => <Bx key={i} c={'#5a3420'} p={[a, 0.35, c]} s={[0.05, 0.7, 0.05]} />)}
      {T('letter') > 0 && <Q m={tm(paperTex('letter' + Math.round(T('letter') * 10), 'SEVA MEIN,', ['SHRIMAN ZILADHIKARI JI', 'MAIN ZINDA HOON.', 'KRIPYA RECORD SAHI KAREIN.'], {sign: 'Swargiya Lal Bihari', signK: T('letter')}), 'letter' + Math.round(T('letter') * 10))}
        p={[0.02, 0.752, 0.04]} s={[0.5, 0.62]} r={[-Math.PI / 2, 0, 0.08]} />}
      {T('form') > 0 && <Q m={tm(paperTex('form' + Math.round(T('form') * 10), 'VIDHWA PENSION FORM', ['WIDOW PENSION', 'PATI KA NAAM:', 'LAL BIHARI (MRIT)', 'HASTAKSHAR:'], {bg: '#fde8c8', sign: 'Patni', signK: T('form')}), 'form' + Math.round(T('form') * 10))}
        p={[-0.05, 0.754, 0.05]} s={[0.5, 0.62]} r={[-Math.PI / 2, 0, -0.1]} />}
    </group>}
    {/* funeral bier: bamboo frame, white cloth, marigold garlands */}
    {T('bier') > 0 && <group position={BIER}>
      {[-0.42, 0.42].map((z) => <Bx key={z} c={'#c8a060'} p={[0, 0.42, z]} s={[2.4, 0.07, 0.07]} />)}
      {[-0.95, -0.3, 0.3, 0.95].map((x) => <Bx key={x} c={'#c8a060'} p={[x, 0.42, 0]} s={[0.06, 0.06, 0.9]} />)}
      {[[-1.0, -0.4], [1.0, -0.4], [-1.0, 0.4], [1.0, 0.4]].map(([x, z], i) => <Bx key={i} c={'#a07a40'} p={[x, 0.2, z]} s={[0.07, 0.4, 0.07]} />)}
      <Bx c={'#f6f2ea'} p={[0, 0.47, 0]} s={[2.2, 0.04, 0.84]} />
      {Array.from({length: 26}, (_, i) => <mesh key={i} geometry={SPH} material={cm(i % 3 ? '#f2992a' : '#f2b234')} position={[-1.05 + i * 0.084, 0.5, 0.44]} scale={0.042} />)}
      {Array.from({length: 26}, (_, i) => <mesh key={'b' + i} geometry={SPH} material={cm(i % 3 ? '#f2b234' : '#f2992a')} position={[-1.05 + i * 0.084, 0.5, -0.44]} scale={0.042} />)}
      {Array.from({length: 7}, (_, i) => <mesh key={'f' + i} geometry={SPH} material={cm(['#f2992a', '#c8202a', '#f2b234'][i % 3])} position={[-0.6 + i * 0.2, 0.53, (i % 2 ? 0.12 : -0.1)]} scale={[0.07, 0.04, 0.07]} />)}
    </group>}
    {/* election: poster pop + ballot box */}
    {T('poster') > 0 && <Q m={tm(card('poster', 640, 900, (g, w, h) => { g.fillStyle = '#f2b234'; g.fillRect(0, 0, w, h); g.fillStyle = '#c8432a'; g.fillRect(0, 0, w, 170); g.fillStyle = '#fbf3e0'; fit(g, 'VOTE FOR', w - 60, 100); g.fillText('VOTE FOR', w / 2, 90);
      g.fillStyle = '#fdf9f6'; g.beginPath(); g.arc(w / 2, 370, 130, 0, 7); g.fill(); g.lineWidth = 10; g.strokeStyle = INK; g.stroke(); g.fillStyle = INK; g.beginPath(); g.ellipse(w / 2 - 45, 350, 12, 18, 0, 0, 7); g.fill(); g.beginPath(); g.ellipse(w / 2 + 45, 350, 12, 18, 0, 0, 7); g.fill(); g.beginPath(); g.arc(w / 2, 400, 40, 0.2, Math.PI - 0.2); g.lineWidth = 10; g.stroke();
      fit(g, 'LAL BIHARI', w - 60, 100); g.fillText('LAL BIHARI', w / 2, 600); g.fillStyle = '#c8202a'; fit(g, '"MRITAK"', w - 60, 110); g.fillText('"MRITAK"', w / 2, 730); g.lineWidth = 12; g.strokeStyle = INK; g.strokeRect(6, 6, w - 12, h - 12); }), 'poster')}
      p={[18.6, 1.45, 0.08]} s={[1.5, 2.1]} sc={pop(T('poster'))} />}
    {T('ballot') > 0 && <group position={BALLOT}>
      <Bx c={'#6a4a2a'} p={[0, 0.3, 0]} s={[0.6, 0.6, 0.5]} /><Bx c={'#c8c8c0'} p={[0, 0.82, 0]} s={[0.55, 0.45, 0.45]} /><Bx c={INK} p={[0, 1.05, 0]} s={[0.25, 0.01, 0.04]} />
      <Q m={tm(signTex('BALLOT', '#c8c8c0', INK), 'ballotT')} p={[0, 0.82, 0.226]} s={[0.5, 0.12]} />
    </group>}
    {/* Mritak Sangh banner between bamboo poles + a counter board */}
    {T('banner') > 0 && <group>
      {[BANNER[0], BANNER[1]].map((x) => <Bx key={x} c={'#c8a060'} p={[x, 1.6, BANNER[2]]} s={[0.07, 3.2, 0.07]} />)}
      <Q m={tm(card('sangh', 1024, 320, (g, w, h) => { g.fillStyle = '#f6efdc'; g.fillRect(0, 0, w, h); g.lineWidth = 14; g.strokeStyle = '#c8202a'; g.strokeRect(12, 12, w - 24, h - 24); g.fillStyle = '#c8202a'; fit(g, 'MRITAK SANGH', w - 80, 150); g.fillText('MRITAK SANGH', w / 2, 130); g.fillStyle = INK; fit(g, 'MARE HUE LOGON KI ASSOCIATION', w - 100, 52); g.fillText('MARE HUE LOGON KI ASSOCIATION', w / 2, 250); }), 'sangh')}
        p={[(BANNER[0] + BANNER[1]) / 2, 2.6, BANNER[2] + 0.04]} s={[(BANNER[1] - BANNER[0]) * 0.98, 1.55]} sc={pop(T('banner'))} />
    </group>}
    {T('count') > 0 && <Q m={tm(card('count' + Math.round(T('count')), 384, 256, (g, w, h) => { g.fillStyle = '#2f4f3a'; g.fillRect(0, 0, w, h); g.lineWidth = 10; g.strokeStyle = '#f2e3c0'; g.strokeRect(8, 8, w - 16, h - 16); g.fillStyle = '#f2e3c0'; g.font = `900 120px ${FONT}`; g.fillText(String(Math.round(T('count'))) + (T('count') >= 100 ? '+' : ''), w / 2, 112); g.font = `900 40px ${FONT}`; g.fillText('ZINDA MURDE', w / 2, 205); }), 'count' + Math.round(T('count')))}
      p={[NOTICE[0], 1.55, NOTICE[2] + 0.1]} s={[1.2, 0.8]} />}
    {/* trophy on the podium */}
    {T('trophy') > 0 && <group position={[PODIUM[0], 1.15, PODIUM[2]]} scale={pop(T('trophy'))}>
      <Bx c={'#5a3420'} p={[0, 0.05, 0]} s={[0.2, 0.1, 0.2]} /><mesh geometry={CYL} material={cm('#e9b64a')} position={[0, 0.17, 0]} scale={[0.03, 0.15, 0.03]} />
      <mesh geometry={CONE} material={cm('#f2c23a')} position={[0, 0.34, 0]} scale={[0.13, 0.22, 0.13]} rotation={[Math.PI, 0, 0]} />
      {[-1, 1].map((e) => <mesh key={e} geometry={new THREE.TorusGeometry(0.05, 0.012, 6, 12)} material={cm('#e9b64a')} position={[e * 0.14, 0.36, 0]} rotation={[0, 0, 0]} />)}
    </group>}
    {/* ceiling fan blades */}
    <group position={[FAN[0], FAN[1] - 0.06, FAN[2]]} rotation={[0, (fx.fan ?? 1) * f * 0.35, 0]}>
      {[0, 1, 2].map((i) => <mesh key={i} geometry={BOX} material={cm('#e8e4dc')} position={[Math.cos(i * 2.094) * 0.42, 0, Math.sin(i * 2.094) * 0.42]} rotation={[0, -i * 2.094, 0.06]} scale={[0.72, 0.015, 0.13]} />)}
    </group>
  </>);
};
