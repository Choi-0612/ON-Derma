'use client';
// 피부 단면 3D 장면 (three.js + React Three Fiber).
// 진피 · 표피 · 각질층 위에 메이크업 단계(보습 → 베이스 → 부분 보정 → 마무리)가 차례로 쌓입니다.
// 무거운 three 번들은 SkinView 가 next/dynamic(ssr:false) 으로 필요할 때만 불러옵니다.
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { ContactShadows, Environment, Lightformer, RoundedBox } from '@react-three/drei';
import { useEffect, useMemo, useRef, type RefObject } from 'react';
import * as THREE from 'three';
import { STAGES, type Stage } from './stages';

export type SkinSceneProps = {
  /** 지금까지 쌓인 층 */
  visible: Stage[];
  /** 지금 바르고 있는 층(움직이는 연출: 물방울, 퍼프, 표시 고리, 파우더) */
  active: Stage | null;
  /** 진피·표피·각질층 이름표 */
  labels?: boolean;
  /** 마우스·터치 위치에 따라 살짝 기울기 */
  interactive?: boolean;
  /** 천천히 좌우로 흔들기(메인 화면) */
  idle?: boolean;
  /** 화면 밖이면 그리기를 멈춤 */
  paused?: boolean;
  /** 움직임 줄이기 설정 */
  reduced?: boolean;
};

const W = 4;
const D = 2.4;
const SKIN = [
  { key: 'dermis', label: '진피', h: 0.95, color: '#efbcab' },
  { key: 'epidermis', label: '표피', h: 0.42, color: '#f6d5c2' },
  { key: 'corneum', label: '각질층', h: 0.12, color: '#fbe8dc' },
] as const;
const LAYOUT = (() => {
  let y = 0;
  return SKIN.map(l => {
    const mid = y + l.h / 2;
    y += l.h;
    return { ...l, mid };
  });
})();
const TOP = SKIN.reduce((sum, l) => sum + l.h, 0);
const MOIST_H = 0.03;
const BASE_H = 0.07;
const SET_H = 0.02;
const SPOT = { x: 0.95, z: 0.3 };
const DROPS = 26;
const POWDER = 260;
const damp = THREE.MathUtils.damp;
const FOV = 32;
// 얇은 각질층과 표피 이름표가 겹치지 않게 화면에서 살짝 벌린다(px, 진피·표피·각질층 순)
const LABEL_NUDGE = [0, 5, -7];
const VIEW_DIR = new THREE.Vector3(0, 2.85, 9.4).normalize();
const TARGET = new THREE.Vector3(0, 0.25, 0);

// 캔버스 비율에 맞춰 카메라 거리를 정한다(정사각형 히어로든 넓은 가이드 화면이든 블록이 꽉 차게)
function CameraRig({ span }: { span: number }) {
  const { camera, size } = useThree();
  useEffect(() => {
    const aspect = size.width / Math.max(size.height, 1);
    const tan = Math.tan(THREE.MathUtils.degToRad(FOV / 2));
    const dist = Math.max(span / (2 * tan * aspect), 4.4 / (2 * tan));
    camera.position.copy(VIEW_DIR).multiplyScalar(dist).add(TARGET);
    camera.lookAt(TARGET);
    camera.updateProjectionMatrix();
  }, [camera, size.width, size.height, span]);
  return null;
}

function seeded(seed: number) {
  let s = seed;
  return () => {
    s = (s * 16807) % 2147483647;
    return (s - 1) / 2147483646;
  };
}

function SectionDetails() {
  // 단면 앞면에 보이는 표피 세포와 진피의 콜라겐 섬유·모세혈관
  const cellGeo = useMemo(() => new THREE.SphereGeometry(1, 16, 12), []);
  const cells = useMemo(() => {
    const epi = LAYOUT[1];
    const out: [number, number][] = [];
    for (let r = 0; r < 2; r++) {
      for (let i = 0; i < 14; i++) {
        const x = -W / 2 + 0.24 + i * ((W - 0.48) / 13) + (r % 2 ? 0.13 : 0);
        if (x > W / 2 - 0.16) continue;
        out.push([x, epi.mid - 0.1 + r * 0.2]);
      }
    }
    return out;
  }, []);
  const fibers = useMemo(() => {
    const derm = LAYOUT[0];
    return [0.28, 0.52, 0.76].map((f, k) => {
      const pts: THREE.Vector3[] = [];
      for (let i = 0; i <= 24; i++) {
        const x = -W / 2 + 0.12 + ((W - 0.24) * i) / 24;
        pts.push(new THREE.Vector3(x, derm.mid - derm.h / 2 + derm.h * f + Math.sin(i * 0.9 + k * 2) * 0.06, D / 2 + 0.004));
      }
      return new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 96, k === 1 ? 0.022 : 0.016, 6, false);
    });
  }, []);
  useEffect(() => () => { cellGeo.dispose(); fibers.forEach(g => g.dispose()); }, [cellGeo, fibers]);
  return (
    <>
      {cells.map(([x, y], i) => (
        <mesh key={i} geometry={cellGeo} position={[x, y, D / 2 + 0.002]} scale={[0.1, 0.06, 0.025]}>
          <meshStandardMaterial color="#f0c4ae" roughness={0.75} />
        </mesh>
      ))}
      {fibers.map((g, i) => (
        <mesh key={i} geometry={g}>
          <meshStandardMaterial color={i === 1 ? '#dd6f66' : '#e6a291'} roughness={0.55} />
        </mesh>
      ))}
    </>
  );
}

type SkinProps = Omit<SkinSceneProps, 'paused' | 'labels'> & { labelEls: RefObject<(HTMLSpanElement | null)[]> };

function Skin({ visible, active, interactive, idle, reduced, labelEls }: SkinProps) {
  const group = useRef<THREE.Group>(null!);
  const corneumMat = useRef<THREE.MeshPhysicalMaterial>(null!);
  const moist = useRef<THREE.Mesh>(null!);
  const moistMat = useRef<THREE.MeshPhysicalMaterial>(null!);
  const drops = useRef<THREE.InstancedMesh>(null!);
  const baseGroup = useRef<THREE.Group>(null!);
  const baseMat = useRef<THREE.MeshStandardMaterial>(null!);
  const puff = useRef<THREE.Mesh>(null!);
  const spot = useRef<THREE.Group>(null!);
  const ring = useRef<THREE.Mesh>(null!);
  const ringMat = useRef<THREE.MeshBasicMaterial>(null!);
  const setFilm = useRef<THREE.Mesh>(null!);
  const setMat = useRef<THREE.MeshStandardMaterial>(null!);
  const powder = useRef<THREE.Points>(null!);
  const powderMat = useRef<THREE.PointsMaterial>(null!);

  const prog = useRef<Record<Stage, number>>({ prep: 0, base: 0, spot: 0, set: 0 });
  const act = useRef<Record<Stage, number>>({ prep: 0, base: 0, spot: 0, set: 0 });
  const time = useRef(0);
  const dummy = useMemo(() => new THREE.Object3D(), []);
  const v = useMemo(() => new THREE.Vector3(), []);

  const dropSeeds = useMemo(() => {
    const r = seeded(7);
    return Array.from({ length: DROPS }, () => ({ x: (r() - 0.5) * (W - 0.6), z: (r() - 0.5) * (D - 0.6), p: r(), s: 0.7 + r() * 0.6 }));
  }, []);
  const powderGeo = useMemo(() => {
    const r = seeded(11);
    const pos = new Float32Array(POWDER * 3);
    const seeds = new Float32Array(POWDER);
    for (let i = 0; i < POWDER; i++) {
      pos[i * 3] = (r() - 0.5) * (W - 0.3);
      pos[i * 3 + 1] = TOP;
      pos[i * 3 + 2] = (r() - 0.5) * (D - 0.3);
      seeds[i] = r();
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.userData.seeds = seeds;
    return g;
  }, []);
  useEffect(() => () => powderGeo.dispose(), [powderGeo]);

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05);
    if (!reduced) time.current += dt;
    const t = time.current;
    const P = prog.current;
    const A = act.current;
    for (const s of STAGES) {
      P[s] = damp(P[s], visible.includes(s) ? 1 : 0, reduced ? 50 : 3.2, dt);
      A[s] = damp(A[s], active === s && !reduced ? 1 : 0, 4, dt);
    }

    // 기울기: 마우스 위치 + 느린 흔들림
    const px = interactive ? state.pointer.x : 0;
    const py = interactive ? state.pointer.y : 0;
    const sway = idle && !reduced ? Math.sin(t * 0.35) * 0.12 : 0;
    group.current.rotation.y = damp(group.current.rotation.y, -0.5 + px * 0.35 + sway, 3, dt);
    group.current.rotation.x = damp(group.current.rotation.x, 0.04 - py * 0.08, 3, dt);

    // 이름표: 단면 왼쪽 앞 모서리의 3D 위치를 화면 좌표로 바꿔 DOM 이름표를 옮긴다
    const els = labelEls.current;
    if (els.length) {
      group.current.updateMatrixWorld();
      LAYOUT.forEach((l, i) => {
        const el = els[i];
        if (!el) return;
        v.set(-W / 2 - 0.06, l.mid, D / 2);
        group.current.localToWorld(v).project(state.camera);
        el.style.transform = `translate3d(${((v.x + 1) / 2) * state.size.width}px, ${((1 - v.y) / 2) * state.size.height + LABEL_NUDGE[i]}px, 0) translate(-100%, -50%)`;
      });
    }

    // 보습: 각질층이 촉촉하게 빛나고, 얇은 보습막이 생기고, 물방울이 떨어져 스며든다
    corneumMat.current.roughness = 0.62 - 0.32 * P.prep + 0.25 * P.set;
    corneumMat.current.clearcoat = 0.6 * P.prep;
    moistMat.current.opacity = 0.4 * P.prep;
    moist.current.visible = P.prep > 0.01;
    drops.current.visible = A.prep > 0.01;
    if (drops.current.visible) {
      dropSeeds.forEach((sd, i) => {
        const cyc = (t * 0.55 + sd.p) % 1;
        const sink = cyc > 0.85 ? 1 - (cyc - 0.85) / 0.15 : 1;
        const sc = 0.085 * sd.s * A.prep * sink;
        dummy.position.set(sd.x, TOP + 0.06 + (1 - cyc) * 1.7, sd.z);
        dummy.scale.set(sc, sc * 1.15, sc);
        dummy.updateMatrix();
        drops.current.setMatrixAt(i, dummy.matrix);
      });
      drops.current.instanceMatrix.needsUpdate = true;
    }

    // 베이스: 왼쪽에서 오른쪽으로 펴 발리고, 퍼프가 두드린다
    const baseY = TOP + MOIST_H * P.prep + BASE_H / 2;
    baseGroup.current.position.y = baseY;
    baseGroup.current.scale.x = Math.max(P.base, 0.0001);
    baseGroup.current.visible = P.base > 0.01;
    baseMat.current.opacity = 0.92 * Math.min(1, P.base * 1.5);
    baseMat.current.roughness = 0.45 + 0.4 * P.set;
    puff.current.visible = A.base > 0.02;
    if (puff.current.visible) {
      const sweep = (t * 0.32) % 1;
      puff.current.position.set(-W / 2 + 0.5 + sweep * (W - 1), baseY + 0.1 + Math.abs(Math.sin(t * 7)) * 0.22, 0.2 * Math.sin(t * 1.3));
      puff.current.scale.set(A.base, A.base * 0.42, A.base);
    }

    // 부분 보정: 한 부위에 얇게 덧바른 패치 + 퍼지는 표시 고리
    const surface = TOP + MOIST_H * P.prep + BASE_H * P.base;
    spot.current.position.y = surface + 0.018;
    spot.current.scale.setScalar(Math.max(P.spot, 0.0001));
    spot.current.visible = P.spot > 0.01;
    ring.current.visible = A.spot > 0.02;
    if (ring.current.visible) {
      const pulse = (t * 1.1) % 1;
      ring.current.scale.setScalar(1 + pulse * 0.9);
      ringMat.current.opacity = (1 - pulse) * 0.9 * A.spot;
    }

    // 마무리: 파우더가 내려앉아 표면이 보송(무광)해진다
    setFilm.current.position.y = surface + SET_H / 2 + 0.003;
    setMat.current.opacity = 0.55 * P.set;
    setFilm.current.visible = P.set > 0.01;
    powder.current.visible = A.set > 0.02;
    if (powder.current.visible) {
      const attr = powder.current.geometry.attributes.position as THREE.BufferAttribute;
      const seeds = powder.current.geometry.userData.seeds as Float32Array;
      for (let i = 0; i < POWDER; i++) attr.setY(i, surface + 0.04 + (1 - ((t * 0.4 + seeds[i]) % 1)) * 1.4);
      attr.needsUpdate = true;
      powderMat.current.opacity = 0.85 * A.set;
    }
  });

  return (
    <group ref={group} position={[0, -0.95, 0]}>
      {LAYOUT.map(l => (
        <RoundedBox key={l.key} args={[W, l.h, D]} radius={Math.min(0.05, l.h / 2 - 0.005)} smoothness={4} position={[0, l.mid, 0]}>
          {l.key === 'corneum'
            ? <meshPhysicalMaterial ref={corneumMat} color={l.color} roughness={0.62} />
            : <meshStandardMaterial color={l.color} roughness={0.75} />}
        </RoundedBox>
      ))}
      <SectionDetails />

      <mesh ref={moist} position={[0, TOP + MOIST_H / 2, 0]}>
        <boxGeometry args={[W - 0.02, MOIST_H, D - 0.02]} />
        <meshPhysicalMaterial ref={moistMat} color="#dbeafe" emissive="#93c5fd" emissiveIntensity={0.3} transparent opacity={0} roughness={0.1} depthWrite={false} />
      </mesh>
      <instancedMesh ref={drops} args={[undefined, undefined, DROPS]}>
        <sphereGeometry args={[1, 20, 16]} />
        <meshPhysicalMaterial color="#bfdbfe" emissive="#60a5fa" emissiveIntensity={0.35} transparent opacity={0.72} roughness={0.05} clearcoat={1} />
      </instancedMesh>

      <group ref={baseGroup} position={[-W / 2 + 0.02, TOP, 0]}>
        <mesh position={[(W - 0.04) / 2, 0, 0]}>
          <boxGeometry args={[W - 0.04, BASE_H, D - 0.04]} />
          <meshStandardMaterial ref={baseMat} color="#f0c4a2" transparent opacity={0} roughness={0.45} />
        </mesh>
      </group>
      <mesh ref={puff} visible={false}>
        <sphereGeometry args={[0.34, 32, 16]} />
        <meshStandardMaterial color="#fbcfe8" roughness={0.95} />
      </mesh>

      <group ref={spot} position={[SPOT.x, TOP, SPOT.z]}>
        <mesh>
          <cylinderGeometry args={[0.42, 0.46, 0.035, 48]} />
          <meshStandardMaterial color="#f3cfb6" roughness={0.5} />
        </mesh>
        <mesh ref={ring} rotation-x={-Math.PI / 2} position-y={0.03}>
          <ringGeometry args={[0.5, 0.56, 64]} />
          <meshBasicMaterial ref={ringMat} color="#f59e0b" transparent opacity={0} side={THREE.DoubleSide} depthWrite={false} />
        </mesh>
      </group>

      <mesh ref={setFilm} position={[0, TOP, 0]}>
        <boxGeometry args={[W - 0.06, SET_H, D - 0.06]} />
        <meshStandardMaterial ref={setMat} color="#fbf5f0" transparent opacity={0} roughness={1} depthWrite={false} />
      </mesh>
      <points ref={powder} geometry={powderGeo} visible={false}>
        <pointsMaterial ref={powderMat} color="#a78bfa" size={0.04} transparent opacity={0} depthWrite={false} />
      </points>
    </group>
  );
}

export default function SkinScene({ paused, labels, ...rest }: SkinSceneProps) {
  const labelEls = useRef<(HTMLSpanElement | null)[]>([]);
  return (
    <div className="skin-scene">
      <Canvas
        className="skin-canvas"
        flat
        dpr={[1, 1.75]}
        frameloop={paused ? 'demand' : 'always'}
        camera={{ position: [0, 2.85, 9.4], fov: FOV }}
        gl={{ antialias: true, alpha: true, powerPreference: 'high-performance' }}
      >
        {/* 이름표가 있으면 왼쪽에 자리를 더 둔다 */}
        <CameraRig span={labels ? 7.2 : 6.2} />
        <hemisphereLight args={['#ffffff', '#fde7dc', 1.1]} />
        <directionalLight position={[3, 6, 4]} intensity={1.1} />
        <directionalLight position={[-4, 2, -2]} intensity={0.3} color="#bfdbfe" />
        {/* 인터넷 없이도 되도록 HDR 파일 대신 빛판(Lightformer)으로 반사 환경을 만든다 */}
        <Environment resolution={128} frames={1} environmentIntensity={0.3}>
          <Lightformer form="rect" intensity={2} position={[0, 5, -3]} scale={[10, 4, 1]} />
          <Lightformer form="circle" intensity={1.2} position={[-4, 2, 3]} scale={2} />
          <Lightformer form="rect" intensity={0.8} color="#dbeafe" position={[4, 1, 3]} scale={[3, 3, 1]} />
        </Environment>
        <Skin {...rest} labelEls={labelEls} />
        <ContactShadows position={[0, -0.97, 0]} opacity={0.3} scale={10} blur={2.6} far={2.2} />
      </Canvas>
      {labels && (
        <div className="skin-labels" aria-hidden="true">
          {LAYOUT.map((l, i) => (
            <span key={l.key} ref={el => { labelEls.current[i] = el; }} className="skin-label">{l.label}</span>
          ))}
        </div>
      )}
    </div>
  );
}
