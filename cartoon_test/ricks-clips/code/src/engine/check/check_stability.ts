// STABILITY CHECKER (animation quality): finds glitches a viewer feels as a "jump" before anything is rendered.
//   npx tsx --tsconfig src/videos/<id>/tsconfig.json src/engine/check/check_stability.ts      (gates.ts runs it too)
// Every real frame is compared with its neighbours. Hard cuts (take starts), whip edits and impact kicks are exempt -
// those are intentional. Everything else must move smoothly.
//   CAMJUMP  (hard) the camera position / direction / lens pops for one or two frames inside a continuous take
//   POP      (hard) a person in view teleports (> 0.3 m in one frame) without a cut
//   SNAP     (hard) a person in view switches pose with no cross-fade (use seq(..) or set from + k) without a cut
//   CAMSHAKE (warn) the camera reverses direction again and again (high-frequency wobble) inside a take
//   APPEAR   (warn) a person pops into / out of view without a cut (fine if it is a deliberate magic pop with a SFX)
import * as THREE from 'three';
import {TOTAL} from '../core/clock';
import {stage, velocities} from '../core/staging';
import {camAt, applyCam, oldF, charPts, ASPECT, CUTS, WHIP_EDITS, inWhip, KICKS} from '../camera/camera';

export type StabIssue = {kind: string; f: number; key: string; msg: string};
const near = (fr: number, ts: number[], pad: number) => ts.some((t) => Math.abs(fr - t * 30) <= pad);
const median = (a: number[]) => { const b = [...a].sort((x, y) => x - y); return b.length ? b[b.length >> 1] : 0; };

export function stability(): StabIssue[] {
  const out: StabIssue[] = [];
  const cam = new THREE.PerspectiveCamera(40, ASPECT, 0.05, 80);
  // ---- sample every real frame ----
  type Fr = {p: THREE.Vector3; q: THREE.Quaternion; fov: number; key: string; people: Map<string, {p: THREE.Vector3; act?: string; k: number; inView: boolean; inCar: boolean}>};
  const F: Fr[] = [];
  for (let fr = 0; fr < TOTAL; fr++) {
    const rt = fr / 30, f = oldF(rt), c = camAt(rt); applyCam(cam, c);
    const st = stage(f), vel = velocities(f, st), seen = new Map<string, number>(), people = new Map<string, any>();
    st.people.forEach((p, i) => {
      const n = (seen.get(p.who) ?? 0) + 1; seen.set(p.who, n);
      if (p.bg && Math.abs(p.p[0] - c.p.x) > 32) return;
      const h = charPts(p, f, c.p, vel[i]).head.clone().project(cam);
      people.set(`${p.who}#${n}`, {p: new THREE.Vector3(...p.p), act: p.act, k: p.k ?? 1, inView: h.z < 1 && Math.abs(h.x) < 1.05 && Math.abs(h.y) < 1.05, inCar: !!p.inCar});
    });
    F.push({p: c.p.clone(), q: cam.quaternion.clone(), fov: c.fov, key: c.key, people});
  }
  // frames that may change abruptly on purpose
  const cutF = (fr: number) => near(fr, CUTS, 1.01);
  const exempt = (fr: number) => cutF(fr) || inWhip(fr / 30) || inWhip((fr - 1) / 30) || near(fr, WHIP_EDITS, 7) || KICKS.some((k) => fr >= k.t * 30 - 1 && fr <= k.t * 30 + 11);

  // ---- camera: per-frame deltas ----
  const dP = F.map((x, i) => (i ? x.p.distanceTo(F[i - 1].p) : 0));
  const dA = F.map((x, i) => (i ? x.q.angleTo(F[i - 1].q) * 180 / Math.PI : 0));
  const dF = F.map((x, i) => (i ? Math.abs(x.fov - F[i - 1].fov) : 0));
  const spike = (d: number[], i: number, abs: number) => {
    if (d[i] < abs) return false;
    const nb: number[] = []; for (let j = i - 3; j <= i + 3; j++) if (j !== i && j > 0 && j < d.length && !exempt(j)) nb.push(d[j]);
    return d[i] > 3.5 * median(nb) + abs * 0.5;   // much bigger than the motion around it = a pop
  };
  for (let i = 1; i < F.length; i++) {
    if (exempt(i)) continue;
    const why: string[] = [];
    if (spike(dP, i, 0.04)) why.push(`position ${dP[i].toFixed(3)} m in 1 frame`);
    if (spike(dA, i, 0.6)) why.push(`direction ${dA[i].toFixed(2)} deg in 1 frame`);
    if (spike(dF, i, 0.4)) why.push(`fov ${dF[i].toFixed(2)} deg in 1 frame`);
    if (why.length) out.push({kind: 'CAMJUMP', f: i, key: F[i].key, msg: why.join(', ')});
  }
  // high-frequency wobble: the frame-to-frame motion flips direction >= 4 times within 12 frames (with visible amplitude)
  for (let i = 12; i < F.length; i++) {
    if (exempt(i)) continue;
    let flips = 0, amp = 0;
    for (let j = i - 10; j <= i; j++) {
      if (exempt(j) || exempt(j - 1)) { flips = 0; break; }
      const a = F[j].p.clone().sub(F[j - 1].p), b = F[j - 1].p.clone().sub(F[j - 2].p);
      if (a.length() > 0.004 && b.length() > 0.004 && a.dot(b) < 0) { flips++; amp = Math.max(amp, a.length()); }
    }
    if (flips >= 4) out.push({kind: 'CAMSHAKE', f: i, key: F[i].key, msg: `${flips} direction reversals in 10 frames (max ${amp.toFixed(3)} m/frame)`});
  }

  // ---- people ----
  for (let i = 1; i < F.length; i++) {
    if (cutF(i)) continue;
    const A = F[i - 1].people, B = F[i].people;
    for (const [id, b] of B) {
      const a = A.get(id);
      if (!a) { if (b.inView && !b.inCar) out.push({kind: 'APPEAR', f: i, key: F[i].key, msg: `${id} appears in view without a cut`}); continue; }
      if (!(a.inView || b.inView) || b.inCar || a.inCar) continue;
      const d = a.p.distanceTo(b.p);
      if (d > 0.3) out.push({kind: 'POP', f: i, key: F[i].key, msg: `${id} jumps ${d.toFixed(2)} m in one frame`});
      if (a.act !== b.act && b.k >= 0.99) out.push({kind: 'SNAP', f: i, key: F[i].key, msg: `${id} snaps ${a.act} -> ${b.act} with no cross-fade (use seq())`});
    }
    for (const [id, a] of A) if (!B.has(id) && a.inView && !a.inCar) out.push({kind: 'APPEAR', f: i, key: F[i].key, msg: `${id} vanishes in view without a cut`});
  }
  return out;
}

// direct run
if (process.argv[1]?.includes('check_stability')) {
  const l = stability(); for (const i of l) console.log(i.kind.padEnd(9), `f${i.f}`.padEnd(6), i.key.padEnd(12), i.msg);
  console.log(`\n${l.length} stability issues`);
}
