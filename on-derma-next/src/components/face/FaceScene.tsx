'use client';
// ON.Derma 메인 캐릭터: 클레이 느낌의 3D 얼굴 (기본 도형만으로 만든 원본 캐릭터).
// 장면이 직접 타임라인(약 14초)을 돌리며 메이크업을 "실제로" 한다:
//   바르기(스포이트 → 한 방울 → 광이 쓸고 지나감) → 두드리기(퍼프 톡톡, 붉은 기가 고르게)
//   → 커버(컨실러로 코 옆 잡티 콕콕) → 마무리(브러시로 쓸며 파우더, 블러셔) → 완성(^^ + 반짝이)
// 커서를 따라 고개·눈동자가 움직이고, 얼굴을 누르면 웃으며 통통 튄다.
import { Canvas, useFrame } from '@react-three/fiber';
import { ContactShadows, Environment, Lightformer } from '@react-three/drei';
import { useEffect, useMemo, useRef } from 'react';
import * as THREE from 'three';
import { mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

/** -1 = 맨얼굴, 0 바르기, 1 두드리기, 2 커버, 3 마무리, 4 완성 */
export type FacePhase = -1 | 0 | 1 | 2 | 3 | 4;
export type FaceSceneProps = { onPhase?: (phase: FacePhase) => void; paused?: boolean; reduced?: boolean };

// ---------- 타임라인 (초) ----------
const CYCLE = 14.4;
const PHASES: [number, FacePhase][] = [[0.8, 0], [3.9, 1], [7.1, 2], [9.9, 3], [12.7, 4]];
const RESET_AT = 13.8;
const DROP = { enter: 0.8, leave: 3.9, squeeze: 1.35, land: 1.9, sweepFrom: 2.0, sweepTo: 3.4 };
const PUFF_HITS = [
  { t: 4.3, az: -0.52, el: -0.18 }, { t: 4.68, az: -0.6, el: -0.26 }, { t: 5.06, az: -0.46, el: -0.28 },
  { t: 5.7, az: 0.52, el: -0.18 }, { t: 6.08, az: 0.6, el: -0.26 }, { t: 6.46, az: 0.46, el: -0.28 },
];
const SPOT = { az: 0.24, el: -0.14 };
const DABS = [7.6, 7.95, 8.3, 8.65].map((t, i) => ({ t, az: SPOT.az + (i % 2 ? 0.025 : -0.02), el: SPOT.el + (i % 2 ? -0.015 : 0.015) }));
const SWEEPS = [{ t: 10.25, d: 0.85, el: 0.34, from: -0.8, to: 0.8 }, { t: 11.35, d: 0.85, el: -0.22, from: 0.8, to: -0.8 }];

const SKIN_DULL = new THREE.Color('#ecc0a8');
const SKIN_FRESH = new THREE.Color('#fddac8');
const HAIR = '#5b3a2b';
const Y = new THREE.Vector3(0, 1, 0);
const Z = new THREE.Vector3(0, 0, 1);
const damp = THREE.MathUtils.damp;
const lerp = THREE.MathUtils.lerp;
const ease = (x: number) => (x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x));
const span = (T: number, a: number, b: number) => ease((T - a) / (b - a));
/** a~b 동안 1, 앞뒤 fade 초 동안 들어오고 나감 */
const presence = (T: number, a: number, b: number, fade = 0.45) => ease((T - a) / fade) * (1 - ease((T - (b - fade)) / fade));

// ---------- 얼굴형: 구를 깎아 볼은 통통, 턱은 살짝 좁게(찹쌀떡) ----------
const dirOf = (az: number, el: number) => new THREE.Vector3(Math.cos(el) * Math.sin(az), Math.sin(el), Math.cos(el) * Math.cos(az));
function shape(d: THREE.Vector3) {
  let x = d.x * 1.05;
  let y = d.y * 0.9;
  let z = d.z * 0.84;
  // 볼: 눈 아래~입 옆이 통통하게 부푼다
  const cheek = Math.exp(-(((d.y + 0.22) / 0.32) ** 2));
  x *= 1 + 0.16 * cheek;
  z *= 1 + 0.07 * cheek * Math.max(0, d.z);
  // 턱: 아래로 갈수록 좁아지고 살짝 동그랗게 모인다
  if (d.y < -0.2) { const k = (-d.y - 0.2) / 0.8; x *= 1 - 0.34 * k * k; z *= 1 - 0.12 * k * k; }
  // 정수리: 살짝 납작하게
  if (d.y > 0.45) y -= (d.y - 0.45) * 0.22;
  // 얼굴 앞면을 살짝 평평하게
  if (d.z > 0) z *= 1 - 0.06 * d.z;
  return new THREE.Vector3(x, y, z);
}
/** 얼굴 표면의 점·바깥 방향·그 방향으로 돌리는 회전 */
function surf(az: number, el: number, lift = 0) {
  const p = shape(dirOf(az, el));
  const e = 0.002;
  const ta = shape(dirOf(az + e, el)).sub(p);
  const te = shape(dirOf(az, el + e)).sub(p);
  const n = new THREE.Vector3().crossVectors(ta, te).normalize();
  if (n.dot(p) < 0) n.negate();
  p.addScaledVector(n, lift);
  return { p, n, q: new THREE.Quaternion().setFromUnitVectors(Z, n) };
}

function useGeometries() {
  return useMemo(() => {
    let head: THREE.BufferGeometry = new THREE.SphereGeometry(1, 96, 72);
    head.deleteAttribute('normal');
    head.deleteAttribute('uv');
    head = mergeVertices(head);
    const pos = head.attributes.position as THREE.BufferAttribute;
    const v = new THREE.Vector3();
    for (let i = 0; i < pos.count; i++) {
      const s = shape(v.fromBufferAttribute(pos, i).normalize());
      pos.setXYZ(i, s.x, s.y, s.z);
    }
    head.computeVertexNormals();

    const dropPts: THREE.Vector2[] = [];
    for (let i = 0; i <= 18; i++) { const a = -Math.PI / 2 + (i / 18) * (Math.PI * 0.75); dropPts.push(new THREE.Vector2(Math.cos(a) * 0.5, Math.sin(a) * 0.5)); }
    dropPts.push(new THREE.Vector2(0.0001, 1.05));
    const droplet = new THREE.LatheGeometry(dropPts, 32);

    const s = new THREE.Shape();
    s.moveTo(0, 1); s.quadraticCurveTo(0.12, 0.12, 1, 0); s.quadraticCurveTo(0.12, -0.12, 0, -1); s.quadraticCurveTo(-0.12, -0.12, -1, 0); s.quadraticCurveTo(-0.12, 0.12, 0, 1);
    const sparkle = new THREE.ExtrudeGeometry(s, { depth: 0.25, bevelEnabled: true, bevelThickness: 0.12, bevelSize: 0.1, bevelSegments: 3, curveSegments: 12 });
    sparkle.center();

    const w = 0.19;
    const m = new THREE.Shape();
    m.moveTo(-w, 0); m.lineTo(w, 0); m.absarc(0, 0, w, 0, Math.PI, true);
    const mouth = new THREE.ExtrudeGeometry(m, { depth: 0.04, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.03, bevelSegments: 4, curveSegments: 24 });
    mouth.center();
    mouth.scale(1, 0.72, 1);

    const ball = new THREE.SphereGeometry(1, 24, 16);
    return { head, droplet, sparkle, mouth, ball };
  }, []);
}

// ---------- 튀는 알갱이(물방울·가루) ----------
const MAXP = 70;
type Particle = { life: number; max: number; p: THREE.Vector3; v: THREE.Vector3; s: number; c: THREE.Color };

function Character({ onPhase, reduced }: Omit<FaceSceneProps, 'paused'>) {
  const G = useGeometries();
  useEffect(() => () => { Object.values(G).forEach(g => g.dispose()); }, [G]);

  const root = useRef<THREE.Group>(null!);
  const head = useRef<THREE.Group>(null!);
  const skinMat = useRef<THREE.MeshPhysicalMaterial>(null!);
  const eyes = useRef<THREE.Group>(null!);
  const happyEyes = useRef<THREE.Group>(null!);
  const pupils = useRef<THREE.Group[]>([]);
  const blush = useRef<THREE.MeshStandardMaterial[]>([]);
  const redCheek = useRef<THREE.MeshStandardMaterial[]>([]);
  const redSpot = useRef<THREE.MeshStandardMaterial>(null!);
  const sheen = useRef<THREE.PointLight>(null!);
  const dropper = useRef<THREE.Group>(null!);
  const bulb = useRef<THREE.Mesh>(null!);
  const fallDrop = useRef<THREE.Mesh>(null!);
  const splash = useRef<THREE.Mesh>(null!);
  const splashMat = useRef<THREE.MeshBasicMaterial>(null!);
  const puff = useRef<THREE.Group>(null!);
  const puffBody = useRef<THREE.Group>(null!);
  const wand = useRef<THREE.Group>(null!);
  const ring = useRef<THREE.Mesh>(null!);
  const ringMat = useRef<THREE.MeshBasicMaterial>(null!);
  const brush = useRef<THREE.Group>(null!);
  const bristles = useRef<THREE.Mesh>(null!);
  const sparkles = useRef<THREE.Group>(null!);
  const dust = useRef<THREE.InstancedMesh>(null!);

  const pointer = useRef({ x: 0, y: 0 });
  const clock = useRef(0);
  const lastT = useRef(0);
  const phase = useRef<FacePhase | null>(null);
  const nextBlink = useRef(2.5);
  const blinkEnd = useRef(-1);
  const happyUntil = useRef(-1);
  const squintUntil = useRef(-1);
  const bounce = useRef({ at: -10, amp: 0 });
  const hitDone = useRef({ drop: false, puff: -1, dab: -1 });
  const emitAcc = useRef(0);
  const parts = useRef<Particle[]>(Array.from({ length: MAXP }, () => ({ life: 0, max: 1, p: new THREE.Vector3(), v: new THREE.Vector3(), s: 0.03, c: new THREE.Color() })));
  const tmp = useMemo(() => ({ o: new THREE.Object3D(), v: new THREE.Vector3(), w: new THREE.Vector3() }), []);

  useEffect(() => {
    const move = (e: PointerEvent) => {
      pointer.current.x = (e.clientX / window.innerWidth) * 2 - 1;
      pointer.current.y = -((e.clientY / window.innerHeight) * 2 - 1);
    };
    window.addEventListener('pointermove', move, { passive: true });
    return () => window.removeEventListener('pointermove', move);
  }, []);

  const F = useMemo(() => ({
    eyeL: surf(-0.3, 0.05, -0.01), eyeR: surf(0.3, 0.05, -0.01),
    nose: surf(0, -0.1, -0.01),
    mouth: surf(0, -0.33, -0.005),
    cheekL: surf(-0.58, -0.22, -0.03), cheekR: surf(0.58, -0.22, -0.03),
    earL: surf(-1.5, -0.08, -0.04), earR: surf(1.5, -0.08, -0.04),
    reds: [[-0.5, -0.1], [-0.63, -0.17], [-0.52, -0.25], [0.5, -0.1], [0.63, -0.17], [0.54, -0.25]].map(([a, e]) => surf(a, e, -0.008)),
    spot: surf(SPOT.az, SPOT.el, -0.01),
    ringPos: surf(SPOT.az, SPOT.el, 0.08),
    dropTarget: surf(0.5, -0.12, 0),
    splashPos: surf(0.5, -0.12, 0.02),
    clip: surf(0.74, 0.56, 0.1),
    bangs: [-0.8, -0.4, 0, 0.4, 0.8].map((az, i) => surf(az, i === 2 ? 0.55 : 0.51 - Math.abs(az) * 0.1, 0)),
  }), []);
  const sparkleSeeds = useMemo(() => [[-1.35, 0.95, 0.3], [1.4, 0.6, 0.2], [-1.2, -0.5, 0.5], [1.25, -0.7, 0.4], [0.25, 1.35, 0.1], [-0.6, 1.3, 0.6]].map(([x, y, z], i) => ({ x, y, z, ph: i * 1.3, s: 0.15 + (i % 3) * 0.04 })), []);

  function burst(at: THREE.Vector3, n: THREE.Vector3, count: number, color: string, speed: number, size: number) {
    let made = 0;
    for (const pt of parts.current) {
      if (made >= count) break;
      if (pt.life > 0) continue;
      const t = new THREE.Vector3(Math.random() - 0.5, Math.random() - 0.5, Math.random() - 0.5);
      t.addScaledVector(n, -t.dot(n)).normalize();
      pt.p.copy(at).addScaledVector(n, 0.03);
      pt.v.copy(t).multiplyScalar(speed * (0.5 + Math.random())).addScaledVector(n, speed * (0.4 + Math.random() * 0.5));
      pt.max = pt.life = 0.45 + Math.random() * 0.4;
      pt.s = size * (0.6 + Math.random() * 0.8);
      pt.c.set(color);
      made++;
    }
  }
  /** 도구 자세: 접점 p 에서 바깥 방향 n 으로 dist 만큼 떨어지고, 도구는 axis 방향으로 뻗는다. k = 등장 정도(0이면 화면 밖) */
  function pose(g: THREE.Group, p: THREE.Vector3, n: THREE.Vector3, axis: THREE.Vector3, dist: number, k: number) {
    g.visible = k > 0.01;
    if (!g.visible) return;
    g.position.copy(p).addScaledVector(n, dist + (1 - k) * 2.2).addScaledVector(Y, (1 - k) * 1.2);
    g.quaternion.setFromUnitVectors(Y, axis);
    g.scale.setScalar(0.85 * (0.4 + 0.6 * k));
  }
  function tapPose(T: number, hits: { t: number; az: number; el: number }[], dur: number) {
    for (let i = 0; i < hits.length; i++) {
      const h = hits[i];
      if (T >= h.t && T < h.t + dur) return { az: h.az, el: h.el, u: (T - h.t) / dur, idx: i };
      const nx = hits[i + 1];
      if (nx && T >= h.t + dur && T < nx.t) { const k = ease((T - h.t - dur) / (nx.t - h.t - dur)); return { az: lerp(h.az, nx.az, k), el: lerp(h.el, nx.el, k), u: -1, idx: i }; }
    }
    const f = hits[0];
    const l = hits[hits.length - 1];
    return T < f.t ? { az: f.az, el: f.el, u: -1, idx: -1 } : { az: l.az, el: l.el, u: -1, idx: hits.length };
  }

  const onTap = () => {
    happyUntil.current = clock.current + 1.4;
    bounce.current = { at: clock.current, amp: 0.12 };
  };

  useFrame((_, delta) => {
    const dt = Math.min(delta, 0.05);
    clock.current += dt;
    const t = clock.current;
    const T = reduced ? 13.2 : t % CYCLE;
    if (T < lastT.current) hitDone.current = { drop: false, puff: -1, dab: -1 };
    lastT.current = T;

    let ph: FacePhase = -1;
    for (const [at, p] of PHASES) if (T >= at) ph = p;
    if (ph !== phase.current) { phase.current = ph; onPhase?.(ph); }
    const reset = 1 - span(T, RESET_AT, CYCLE - 0.05);

    // 고개: 커서 방향 + 둥실둥실
    const { x: px, y: py } = pointer.current;
    const motion = reduced ? 0 : 1;
    head.current.rotation.y = damp(head.current.rotation.y, px * 0.42, 4, dt);
    head.current.rotation.x = damp(head.current.rotation.x, -py * 0.28, 4, dt);
    head.current.rotation.z = damp(head.current.rotation.z, -px * 0.07 + Math.sin(t * 0.8) * 0.03 * motion, 4, dt);
    const since = t - bounce.current.at;
    const squash = since < 1.2 ? Math.sin(since * 16) * Math.exp(-since * 4) * bounce.current.amp : 0;
    root.current.position.y = Math.sin(t * 1.3) * 0.05 * motion;
    root.current.position.z = -Math.max(0, squash) * 0.6;
    root.current.scale.set(1 + squash * 0.6, 1 - squash, 1 + squash * 0.6);
    pupils.current.forEach(p => { if (p) { p.position.x = damp(p.position.x, px * 0.03, 6, dt); p.position.y = damp(p.position.y, py * 0.025, 6, dt); } });

    // ---------- 피부 상태 ----------
    const glow = span(T, DROP.sweepFrom, DROP.sweepTo) * reset;
    const even = span(T, 4.2, 6.7) * reset;
    const dabbed = span(T, 7.55, 8.9) * reset;
    const matte = span(T, 10.2, 12.3) * reset;
    skinMat.current.color.lerpColors(SKIN_DULL, SKIN_FRESH, Math.min(1, glow * 0.5 + even * 0.6));
    skinMat.current.clearcoat = 0.05 + glow * 0.85 * (1 - matte * 0.75);
    skinMat.current.roughness = 0.62 - glow * 0.3 + matte * 0.22;
    redCheek.current.forEach(m => { if (m) m.opacity = 0.55 * (1 - even * 0.92); });
    redSpot.current.opacity = 0.85 * (1 - dabbed);
    blush.current.forEach(m => { if (m) m.opacity = damp(m.opacity, t < happyUntil.current ? 0.95 : 0.15 + 0.6 * matte, 6, dt); });

    // ---------- 1. 바르기: 스포이트 → 한 방울 → 광 ----------
    const dk = reduced ? 0 : presence(T, DROP.enter, DROP.leave);
    const dTarget = F.dropTarget;
    tmp.w.set(0.25, 1, 0.1).normalize();
    pose(dropper.current, dTarget.p, dTarget.n, tmp.w, 0.62, dk);
    if (dropper.current.visible) dropper.current.position.addScaledVector(Y, 0.15);
    const sq = Math.max(0, 1 - Math.abs(T - DROP.squeeze) / 0.18);
    bulb.current.scale.set(0.11 * (1 + sq * 0.25), 0.14 * (1 - sq * 0.35), 0.11 * (1 + sq * 0.25));
    const fall = (T - DROP.squeeze - 0.1) / (DROP.land - DROP.squeeze - 0.1);
    fallDrop.current.visible = !reduced && fall > 0 && fall < 1;
    if (fallDrop.current.visible) {
      fallDrop.current.position.lerpVectors(dropper.current.position, dTarget.p, fall * fall);
      fallDrop.current.scale.setScalar(0.09);
    }
    if (!reduced && T >= DROP.land && !hitDone.current.drop) {
      hitDone.current.drop = true;
      burst(dTarget.p, dTarget.n, 12, '#93c5fd', 1.3, 0.035);
      squintUntil.current = t + 0.3;
      bounce.current = { at: t, amp: 0.04 };
    }
    const sp = (T - DROP.land) / 0.6;
    splash.current.visible = !reduced && sp > 0 && sp < 1;
    if (splash.current.visible) { splash.current.scale.setScalar(0.4 + sp * 1.4); splashMat.current.opacity = (1 - sp) * 0.9; }
    const sw = (T - DROP.sweepFrom) / (DROP.sweepTo - DROP.sweepFrom);
    sheen.current.intensity = !reduced && sw > 0 && sw < 1 ? Math.sin(sw * Math.PI) * 2.2 : 0;
    sheen.current.position.set(lerp(-1.6, 1.6, sw), lerp(0.6, -0.1, sw), 1.5);

    // ---------- 2. 두드리기: 퍼프 ----------
    const pk = reduced ? 0 : presence(T, 3.9, 7.0);
    const pp = tapPose(T, PUFF_HITS, 0.34);
    const ps = surf(pp.az, pp.el);
    const pd = pp.u >= 0 ? 0.02 + 0.34 * Math.abs(Math.cos(pp.u * Math.PI)) : 0.36;
    pose(puff.current, ps.p, ps.n, ps.n, pd, pk);
    const press = pp.u >= 0 ? Math.max(0, 1 - Math.abs(pp.u - 0.5) / 0.16) : 0;
    puffBody.current.scale.set(1 + press * 0.18, 1 - press * 0.45, 1 + press * 0.18);
    if (pp.u >= 0.5 && hitDone.current.puff < pp.idx && pk > 0.5) {
      hitDone.current.puff = pp.idx;
      burst(ps.p, ps.n, 9, '#f6d3bd', 1.1, 0.03);
      squintUntil.current = t + 0.22;
      bounce.current = { at: t, amp: 0.05 };
    }

    // ---------- 3. 커버: 컨실러 콕콕 ----------
    const wk = reduced ? 0 : presence(T, 7.1, 9.9);
    const wp = tapPose(T, DABS, 0.3);
    const ws = surf(wp.az, wp.el);
    const wd = wp.u >= 0 ? 0.01 + 0.22 * Math.abs(Math.cos(wp.u * Math.PI)) : 0.24;
    tmp.w.copy(ws.n).add(tmp.v.set(0.55, 0.75, 0)).normalize();
    pose(wand.current, ws.p, ws.n, tmp.w, wd, wk);
    if (wp.u >= 0.5 && hitDone.current.dab < wp.idx && wk > 0.5) {
      hitDone.current.dab = wp.idx;
      burst(ws.p, ws.n, 5, '#ffe4d6', 0.7, 0.022);
    }
    ring.current.visible = wk > 0.05 && dabbed < 0.98;
    if (ring.current.visible) {
      const pulse = (t * 1.3) % 1;
      ring.current.scale.setScalar(0.7 + pulse * 0.8);
      ringMat.current.opacity = (1 - pulse) * wk;
    }

    // ---------- 4. 마무리: 브러시로 쓸기 ----------
    const bk = reduced ? 0 : presence(T, 9.9, 12.8);
    const [s1, s2] = SWEEPS;
    let baz = s1.from;
    let bel = s1.el;
    let bd = 0.32;
    let sweeping = false;
    if (T >= s1.t && T < s1.t + s1.d) { baz = lerp(s1.from, s1.to, ease((T - s1.t) / s1.d)); bd = 0.03; sweeping = true; }
    else if (T >= s1.t + s1.d && T < s2.t) { const k = ease((T - s1.t - s1.d) / (s2.t - s1.t - s1.d)); baz = lerp(s1.to, s2.from, k); bel = lerp(s1.el, s2.el, k); bd = 0.03 + Math.sin(k * Math.PI) * 0.3; }
    else if (T >= s2.t && T < s2.t + s2.d) { baz = lerp(s2.from, s2.to, ease((T - s2.t) / s2.d)); bel = s2.el; bd = 0.03; sweeping = true; }
    else if (T >= s2.t + s2.d) { baz = s2.to; bel = s2.el; }
    const bs = surf(baz, bel);
    tmp.w.copy(bs.n).add(tmp.v.set(-0.35, 0.9, 0.15)).normalize();
    pose(brush.current, bs.p, bs.n, tmp.w, bd, bk);
    bristles.current.scale.set(0.22, sweeping ? 0.26 : 0.3, 0.22);
    if (sweeping && bk > 0.5) {
      emitAcc.current += dt * 40;
      while (emitAcc.current >= 1) { emitAcc.current -= 1; burst(bs.p, bs.n, 1, Math.random() > 0.5 ? '#ffffff' : '#e9d5ff', 0.6, 0.028); }
    }

    // ---------- 완성 ----------
    const done = reduced ? 1 : presence(T, 12.7, CYCLE - 0.1, 0.3);
    sparkles.current.visible = done > 0.02;
    if (sparkles.current.visible) {
      sparkles.current.children.forEach((c, i) => {
        const sd = sparkleSeeds[i];
        c.scale.setScalar(sd.s * (0.6 + 0.4 * Math.sin(t * 4 + sd.ph)) * done);
        c.rotation.z = t * 0.8 + sd.ph;
      });
    }

    // ---------- 눈: 깜빡임 / 웃음(^^) ----------
    if (t > nextBlink.current) { blinkEnd.current = t + 0.14; nextBlink.current = t + 2.5 + Math.random() * 3; }
    const happy = t < happyUntil.current || t < squintUntil.current || (sweeping && bk > 0.5) || done > 0.5;
    eyes.current.visible = !happy;
    happyEyes.current.visible = happy;
    eyes.current.scale.y = damp(eyes.current.scale.y, !reduced && t < blinkEnd.current ? 0.1 : 1, 30, dt);

    // ---------- 알갱이 ----------
    parts.current.forEach((pt, i) => {
      if (pt.life > 0) {
        pt.life -= dt;
        pt.v.y -= 2.2 * dt;
        pt.p.addScaledVector(pt.v, dt);
      }
      tmp.o.position.copy(pt.p);
      tmp.o.scale.setScalar(pt.s * Math.max(0, pt.life / pt.max));
      tmp.o.updateMatrix();
      dust.current.setMatrixAt(i, tmp.o.matrix);
      dust.current.setColorAt(i, pt.c);
    });
    dust.current.instanceMatrix.needsUpdate = true;
    if (dust.current.instanceColor) dust.current.instanceColor.needsUpdate = true;
  });

  return (
    <group ref={root}>
      <group ref={head} position={[0, 0.1, 0]}>
        <pointLight ref={sheen} color="#ffffff" intensity={0} distance={2.4} decay={2} />
        {/* 얼굴 */}
        <mesh geometry={G.head} onPointerDown={onTap} onPointerOver={() => { document.body.style.cursor = 'pointer'; }} onPointerOut={() => { document.body.style.cursor = ''; }}>
          <meshPhysicalMaterial ref={skinMat} color={SKIN_DULL} roughness={0.62} sheen={0.4} sheenColor="#ffe4e6" />
        </mesh>
        {[F.earL, F.earR].map((e, i) => (
          <mesh key={i} geometry={G.ball} position={e.p} quaternion={e.q} scale={[0.16, 0.2, 0.12]}>
            <meshStandardMaterial color="#f8cdb6" roughness={0.6} />
          </mesh>
        ))}

        {/* 머리카락: 뒤(단발) + 정수리 + 앞머리 + 물방울 핀 */}
        <mesh geometry={G.ball} position={[0, 0.03, -0.2]} scale={[1.13, 0.9, 0.84]}>
          <meshStandardMaterial color={HAIR} roughness={0.7} />
        </mesh>
        <mesh position={[0, 0.05, -0.02]} rotation-x={-0.42} scale={[1.1, 0.98, 0.95]}>
          <sphereGeometry args={[1, 64, 32, 0, Math.PI * 2, 0, Math.PI * 0.42]} />
          <meshStandardMaterial color={HAIR} roughness={0.7} side={THREE.DoubleSide} />
        </mesh>
        {F.bangs.map((b, i) => (
          <mesh key={i} geometry={G.ball} position={b.p} quaternion={b.q} scale={[0.3, 0.21, 0.15]}>
            <meshStandardMaterial color={HAIR} roughness={0.7} />
          </mesh>
        ))}
        <mesh geometry={G.droplet} position={F.clip.p} quaternion={F.clip.q} scale={0.2}>
          <meshPhysicalMaterial color="#3b82f6" roughness={0.15} clearcoat={1} />
        </mesh>

        {/* 눈 */}
        <group ref={eyes}>
          {[F.eyeL, F.eyeR].map((e, i) => (
            <group key={i} position={e.p} quaternion={e.q}>
              <group ref={g => { if (g) pupils.current[i] = g; }}>
                <mesh geometry={G.ball} scale={[0.072, 0.092, 0.05]}>
                  <meshStandardMaterial color="#2a2530" roughness={0.3} />
                </mesh>
                <mesh geometry={G.ball} position={[0.024, 0.034, 0.045]} scale={0.021}>
                  <meshBasicMaterial color="#ffffff" />
                </mesh>
              </group>
            </group>
          ))}
        </group>
        <group ref={happyEyes} visible={false}>
          {[F.eyeL, F.eyeR].map((e, i) => (
            <group key={i} position={e.p} quaternion={e.q}>
              <mesh position={[0, -0.03, 0.01]}>
                <torusGeometry args={[0.068, 0.02, 12, 24, Math.PI]} />
                <meshStandardMaterial color="#2a2530" roughness={0.3} />
              </mesh>
            </group>
          ))}
        </group>

        {/* 코, 입, 볼(블러셔), 붉은 기, 잡티 */}
        <mesh geometry={G.ball} position={F.nose.p} quaternion={F.nose.q} scale={[0.065, 0.052, 0.05]}>
          <meshPhysicalMaterial color="#f2ad97" roughness={0.5} />
        </mesh>
        <group position={F.mouth.p} quaternion={F.mouth.q}>
          <mesh geometry={G.mouth}><meshPhysicalMaterial color="#e85d6a" roughness={0.4} clearcoat={0.4} /></mesh>
          <mesh geometry={G.ball} position={[0, -0.048, 0.035]} scale={[0.095, 0.042, 0.03]}><meshStandardMaterial color="#f8a5ab" roughness={0.5} /></mesh>
        </group>
        {[F.cheekL, F.cheekR].map((c, i) => (
          <mesh key={i} geometry={G.ball} position={c.p} quaternion={c.q} scale={[0.19, 0.14, 0.05]}>
            <meshStandardMaterial ref={m => { if (m) blush.current[i] = m; }} color="#f7a1a6" roughness={0.7} transparent opacity={0.15} />
          </mesh>
        ))}
        {F.reds.map((r, i) => (
          <mesh key={i} geometry={G.ball} position={r.p} quaternion={r.q} scale={[0.05 + (i % 3) * 0.012, 0.04 + (i % 2) * 0.01, 0.03]}>
            <meshStandardMaterial ref={m => { if (m) redCheek.current[i] = m; }} color="#dc6b66" roughness={0.7} transparent opacity={0.55} depthWrite={false} />
          </mesh>
        ))}
        <mesh geometry={G.ball} position={F.spot.p} quaternion={F.spot.q} scale={[0.055, 0.048, 0.03]}>
          <meshStandardMaterial ref={redSpot} color="#c9504f" roughness={0.6} transparent opacity={0.85} depthWrite={false} />
        </mesh>
        <mesh ref={ring} position={F.ringPos.p} quaternion={F.spot.q} visible={false} renderOrder={10}>
          <ringGeometry args={[0.14, 0.165, 48]} />
          <meshBasicMaterial ref={ringMat} color="#f59e0b" transparent opacity={0} depthWrite={false} depthTest={false} side={THREE.DoubleSide} />
        </mesh>

        {/* 1. 스포이트 + 떨어지는 방울 + 튀는 고리 */}
        <group ref={dropper} visible={false}>
          <mesh position={[0, 0.09, 0]} rotation-x={Math.PI}>
            <coneGeometry args={[0.04, 0.18, 20]} />
            <meshPhysicalMaterial color="#e0f2fe" transparent opacity={0.7} roughness={0.05} clearcoat={1} />
          </mesh>
          <mesh position={[0, 0.36, 0]}>
            <cylinderGeometry args={[0.12, 0.12, 0.36, 32]} />
            <meshPhysicalMaterial color="#e0f2fe" transparent opacity={0.45} roughness={0.05} clearcoat={1} depthWrite={false} />
          </mesh>
          <mesh position={[0, 0.31, 0]}>
            <cylinderGeometry args={[0.1, 0.1, 0.22, 32]} />
            <meshPhysicalMaterial color="#60a5fa" transparent opacity={0.85} roughness={0.1} />
          </mesh>
          <mesh position={[0, 0.57, 0]}>
            <cylinderGeometry args={[0.13, 0.13, 0.07, 32]} />
            <meshStandardMaterial color="#1d4ed8" roughness={0.4} />
          </mesh>
          <mesh ref={bulb} geometry={G.ball} position={[0, 0.7, 0]} scale={[0.11, 0.14, 0.11]}>
            <meshStandardMaterial color="#2563eb" roughness={0.5} />
          </mesh>
        </group>
        <mesh ref={fallDrop} geometry={G.droplet} visible={false}>
          <meshPhysicalMaterial color="#93c5fd" roughness={0.05} clearcoat={1} transparent opacity={0.9} emissive="#3b82f6" emissiveIntensity={0.15} />
        </mesh>
        <mesh ref={splash} position={F.splashPos.p} quaternion={F.dropTarget.q} visible={false}>
          <ringGeometry args={[0.08, 0.11, 40]} />
          <meshBasicMaterial ref={splashMat} color="#60a5fa" transparent opacity={0} depthWrite={false} side={THREE.DoubleSide} />
        </mesh>

        {/* 2. 퍼프 (손잡이 끈 포함) */}
        <group ref={puff} visible={false}>
          <group ref={puffBody}>
            <mesh geometry={G.ball} position={[0, 0.09, 0]} scale={[0.3, 0.09, 0.3]}>
              <meshStandardMaterial color="#fbcfe8" roughness={0.95} />
            </mesh>
            <mesh position={[0, 0.16, 0]}>
              <torusGeometry args={[0.15, 0.026, 10, 28, Math.PI]} />
              <meshStandardMaterial color="#f472b6" roughness={0.6} />
            </mesh>
          </group>
        </group>

        {/* 3. 컨실러 */}
        <group ref={wand} visible={false}>
          <mesh position={[0, 0.06, 0]}>
            <capsuleGeometry args={[0.035, 0.07, 6, 16]} />
            <meshStandardMaterial color="#f3cfb8" roughness={0.6} />
          </mesh>
          <mesh position={[0, 0.22, 0]}>
            <cylinderGeometry args={[0.012, 0.012, 0.22, 12]} />
            <meshStandardMaterial color="#cbd5e1" metalness={0.6} roughness={0.3} />
          </mesh>
          <mesh position={[0, 0.5, 0]}>
            <cylinderGeometry args={[0.055, 0.05, 0.36, 24]} />
            <meshPhysicalMaterial color="#1f2937" roughness={0.25} clearcoat={0.8} />
          </mesh>
          <mesh position={[0, 0.33, 0]}>
            <cylinderGeometry args={[0.058, 0.058, 0.03, 24]} />
            <meshStandardMaterial color="#d6b56d" metalness={0.7} roughness={0.3} />
          </mesh>
        </group>

        {/* 4. 파우더 브러시 */}
        <group ref={brush} visible={false}>
          <mesh ref={bristles} geometry={G.ball} position={[0, 0.27, 0]} scale={[0.22, 0.3, 0.22]}>
            <meshStandardMaterial color="#f8e4d6" roughness={1} />
          </mesh>
          <mesh position={[0, 0.6, 0]}>
            <cylinderGeometry args={[0.08, 0.115, 0.16, 28]} />
            <meshStandardMaterial color="#d6b56d" metalness={0.65} roughness={0.3} />
          </mesh>
          <mesh position={[0, 0.98, 0]}>
            <cylinderGeometry args={[0.045, 0.075, 0.62, 24]} />
            <meshPhysicalMaterial color="#b97a52" roughness={0.35} clearcoat={0.6} />
          </mesh>
        </group>

        {/* 튀는 알갱이 (물방울·가루) */}
        <instancedMesh ref={dust} args={[G.ball, undefined, MAXP]} frustumCulled={false}>
          <meshStandardMaterial roughness={0.5} />
        </instancedMesh>
      </group>

      {/* 완성 반짝이 */}
      <group ref={sparkles} visible={false}>
        {sparkleSeeds.map((sd, i) => (
          <mesh key={i} geometry={G.sparkle} position={[sd.x, sd.y, sd.z]}>
            <meshPhysicalMaterial color={i % 2 ? '#c4b5fd' : '#fde68a'} roughness={0.2} clearcoat={1} emissive={i % 2 ? '#8b5cf6' : '#f59e0b'} emissiveIntensity={0.25} />
          </mesh>
        ))}
      </group>
    </group>
  );
}

export default function FaceScene({ paused, ...rest }: FaceSceneProps) {
  return (
    <Canvas
      className="face-canvas"
      flat
      dpr={[1, 1.75]}
      frameloop={paused ? 'demand' : 'always'}
      camera={{ position: [0, 0.15, 8.4], fov: 30 }}
      gl={{ antialias: true, alpha: true, powerPreference: 'high-performance' }}
    >
      <hemisphereLight args={['#ffffff', '#f6d7c8', 1.6]} />
      <directionalLight position={[-3, 4, 5]} intensity={1.25} />
      <directionalLight position={[4, 1, -3]} intensity={0.45} color="#bfdbfe" />
      {/* 인터넷 없이도 되도록 HDR 파일 대신 빛판(Lightformer)으로 반사 환경을 만든다 */}
      <Environment resolution={128} frames={1} environmentIntensity={0.35}>
        <Lightformer form="rect" intensity={2} position={[0, 5, -3]} scale={[10, 4, 1]} />
        <Lightformer form="circle" intensity={1.4} position={[-4, 2, 4]} scale={2.5} />
        <Lightformer form="rect" intensity={0.8} color="#dbeafe" position={[4, 1, 3]} scale={[3, 3, 1]} />
      </Environment>
      <Character {...rest} />
      <ContactShadows position={[0, -1.5, 0]} opacity={0.28} scale={6} blur={2.8} far={2} />
    </Canvas>
  );
}
