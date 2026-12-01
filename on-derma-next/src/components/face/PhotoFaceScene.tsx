'use client';
// 2D 인터랙티브 메이크업 스튜디오 캔버스
// - 픽셀 단위 정렬된 4단계 실사 스튜디오 사진(face-1.png ~ face-4.png) + 4단계에서 구운 보송 파우더·블러셔 완성본(step5)을 사용
// - 사용자가 마우스/터치로 직접 도구를 움직여 얼굴 위에 바르고·두드리고·찍고·쓸면 해당 부위가 실시간으로 다음 단계 피부로 바뀜:
//   0 바르기(스포이트): 클릭·드래그로 수분 세럼 도포 (face-1 → face-2)
//   1 두드리기(쿠션 퍼프): 양 볼 붉은기를 톡톡 두드려 커버 (face-2 → face-3)
//   2 커버(컨실러 팁): 코 옆 잡티 4곳을 직접 콕콕 찍어 커버 (face-3 → face-4)
//   3 마무리(파우더 브러시): 이마·코·볼을 쓱쓱 쓸어 유분광 정돈 + 은은한 블러셔 (face-4 → step5)
//   4 완성: 반짝이 연출 + 맨얼굴 전후 비교 가능
import { useEffect, useRef, useState } from 'react';
import type { FacePhase } from './FaceScene';

export type PhotoProgressInfo = {
  percent: number;
  spotsDone: number;
  spotsTotal: number;
};

export type PhotoFaceSceneProps = {
  step: FacePhase;
  stepKey: number;
  /** 부모에서 '바로 채우기' 버튼을 눌렀을 때 증가하는 트리거 */
  autoFillKey?: number;
  /** 완성 단계에서 맨얼굴(face-1.png)과 전후 비교 여부 */
  comparing?: boolean;
  onStepComplete?: (completedStep: number) => void;
  onProgress?: (info: PhotoProgressInfo) => void;
  paused?: boolean;
  reduced?: boolean;
};

const IMG = 1024;
const FACE_URLS = [
  '/assets/face-1.png',
  '/assets/face-2.png',
  '/assets/face-3.png',
  '/assets/face-4.png',
] as const;

const TOOL_URLS = [
  '/assets/tools/dropper.webp',
  '/assets/tools/puff.webp',
  '/assets/tools/concealer.webp',
  '/assets/tools/brush.webp',
] as const;

// face-3.png → face-4.png 실제 코 옆 잡티 4곳 중심 좌표(1024×1024 기준)
const SPOTS: readonly [number, number][] = [
  [570, 478],
  [604, 486],
  [581, 518],
  [613, 517],
];

const MOIST_HINTS: readonly [number, number][] = [
  [512, 265],
  [382, 502],
  [642, 502],
];

const CHEEK_ZONES: readonly [number, number, number][] = [
  [392, 506, 78],
  [642, 506, 78],
];

const POWDER_HINTS: readonly [number, number, number][] = [
  [508, 252, 74],
  [386, 512, 62],
  [642, 512, 62],
];

type Ripple = { x: number; y: number; r: number; maxR: number; life: number; maxLife: number; color: string };
type PuffParticle = { x: number; y: number; vx: number; vy: number; r: number; life: number; maxLife: number; color: string };

const clamp = (v: number, lo: number, hi: number) => (v < lo ? lo : v > hi ? hi : v);
const smoothstep = (e0: number, e1: number, x: number) => {
  const t = clamp((x - e0) / (e1 - e0), 0, 1);
  return t * t * (3 - 2 * t);
};

/** face-4.png 로부터 과한 유분 하이라이트를 보송하게 누르고 양 볼에 코랄 로즈 블러셔를 얹은 5단계 캔버스를 1회 생성 */
function buildMatteBlushCanvas(img4: HTMLImageElement): HTMLCanvasElement {
  const c = document.createElement('canvas');
  c.width = IMG;
  c.height = IMG;
  const ctx = c.getContext('2d', { willReadFrequently: true })!;
  ctx.drawImage(img4, 0, 0, IMG, IMG);

  const src = ctx.getImageData(0, 0, IMG, IMG);
  const px = src.data;
  const out = new Uint8ClampedArray(px);

  // 빠른 가로·세로 분리형 박스 블러(반경 7px)로 파우더 소프트포커스 결 생성
  const tmp = new Float32Array(IMG * IMG * 3);
  const blur = new Float32Array(IMG * IMG * 3);
  const rad = 7;
  const inv = 1 / (rad * 2 + 1);

  for (let y = 0; y < IMG; y++) {
    const row = y * IMG;
    let sr = 0, sg = 0, sb = 0;
    for (let k = -rad; k <= rad; k++) {
      const xk = clamp(k, 0, IMG - 1);
      const idx = (row + xk) * 4;
      sr += px[idx]; sg += px[idx + 1]; sb += px[idx + 2];
    }
    for (let x = 0; x < IMG; x++) {
      const ti = (row + x) * 3;
      tmp[ti] = sr * inv; tmp[ti + 1] = sg * inv; tmp[ti + 2] = sb * inv;
      const xOut = clamp(x - rad, 0, IMG - 1);
      const xIn = clamp(x + rad + 1, 0, IMG - 1);
      const iOut = (row + xOut) * 4;
      const iIn = (row + xIn) * 4;
      sr += px[iIn] - px[iOut];
      sg += px[iIn + 1] - px[iOut + 1];
      sb += px[iIn + 2] - px[iOut + 2];
    }
  }

  for (let x = 0; x < IMG; x++) {
    let sr = 0, sg = 0, sb = 0;
    for (let k = -rad; k <= rad; k++) {
      const yk = clamp(k, 0, IMG - 1);
      const ti = (yk * IMG + x) * 3;
      sr += tmp[ti]; sg += tmp[ti + 1]; sb += tmp[ti + 2];
    }
    for (let y = 0; y < IMG; y++) {
      const bi = (y * IMG + x) * 3;
      blur[bi] = sr * inv; blur[bi + 1] = sg * inv; blur[bi + 2] = sb * inv;
      const yOut = clamp(y - rad, 0, IMG - 1);
      const yIn = clamp(y + rad + 1, 0, IMG - 1);
      const tOut = (yOut * IMG + x) * 3;
      const tIn = (yIn * IMG + x) * 3;
      sr += tmp[tIn] - tmp[tOut];
      sg += tmp[tIn + 1] - tmp[tOut + 1];
      sb += tmp[tIn + 2] - tmp[tOut + 2];
    }
  }

  for (let y = 140; y < 715; y++) {
    const chinFade = 1 - smoothstep(675, 712, y);
    for (let x = 235; x < 790; x++) {
      const p4 = (y * IMG + x) * 4;
      const p3 = (y * IMG + x) * 3;
      const br = blur[p3], bg = blur[p3 + 1], bb = blur[p3 + 2];
      const bLum = 0.299 * br + 0.587 * bg + 0.114 * bb;

      // 배경(청회색 R < B)과 어두운 머리카락·눈썹을 제외한 순수 피부 마스크
      const warm = smoothstep(6, 26, br - bb) * smoothstep(98, 138, bLum);
      if (warm <= 0.001) continue;

      // 눈·눈썹·콧구멍·입술 정밀 보호
      const eL = ((x - 392) / 64) ** 2 + ((y - 382) / 35) ** 2;
      const eR = ((x - 604) / 64) ** 2 + ((y - 382) / 35) ** 2;
      const bL = ((x - 382) / 72) ** 2 + ((y - 318) / 22) ** 2;
      const bR = ((x - 612) / 72) ** 2 + ((y - 318) / 22) ** 2;
      const nos = ((x - 502) / 48) ** 2 + ((y - 526) / 18) ** 2;
      const lip = ((x - 502) / 86) ** 2 + ((y - 608) / 40) ** 2;
      const keep =
        smoothstep(0.72, 1.15, eL) *
        smoothstep(0.72, 1.15, eR) *
        smoothstep(0.72, 1.15, bL) *
        smoothstep(0.72, 1.15, bR) *
        smoothstep(0.72, 1.15, nos) *
        smoothstep(0.75, 1.18, lip);

      const skin = warm * keep * chinFade;
      if (skin <= 0.001) continue;

      const r = px[p4], g = px[p4 + 1], b = px[p4 + 2];
      const lum = 0.299 * r + 0.587 * g + 0.114 * b;

      // 이색 반사(dichromatic) 모델 + 하이라이트 소프트 니(knee) 압축으로 이마·콧등·턱 물광을 확실히 보송한 매트 결로 정돈
      const shineGate = smoothstep(132, 178, lum);
      const exG = Math.max(0, g - 0.79 * r) * shineGate;
      const exB = Math.max(0, b - 0.69 * r) * shineGate;
      const exR = Math.max(0, r - 205) * shineGate;

      const shineGateB = smoothstep(132, 178, bLum);
      const exGB = Math.max(0, bg - 0.79 * br) * shineGateB;
      const exBB = Math.max(0, bb - 0.69 * br) * shineGateB;
      const exRB = Math.max(0, br - 205) * shineGateB;

      const dr = r - exR * 0.62 - exB * 0.22;
      const dg = g - exG * 0.82 - exR * 0.45;
      const db = b - exB * 0.86 - exR * 0.42;

      const dbr = br - exRB * 0.62 - exBB * 0.22;
      const dbg = bg - exGB * 0.82 - exRB * 0.45;
      const dbb = bb - exBB * 0.86 - exRB * 0.42;

      let vr = dr * 0.52 + dbr * 0.48;
      let vg = dg * 0.52 + dbg * 0.48;
      let vb = db * 0.52 + dbb * 0.48;

      // 양 볼 은은한 코랄 로즈 블러셔
      const dCheekL = (x - 382) ** 2 + (y - 512) ** 2;
      const dCheekR = (x - 642) ** 2 + (y - 512) ** 2;
      const blush = Math.max(Math.exp(-dCheekL / (2 * 68 * 68)), Math.exp(-dCheekR / (2 * 68 * 68))) * 0.78;
      vr += 6.5 * blush;
      vg -= 10.0 * blush;
      vb -= 11.0 * blush;

      const w = skin * 0.96;
      out[p4] = clamp(Math.round(r + (vr - r) * w), 0, 255);
      out[p4 + 1] = clamp(Math.round(g + (vg - g) * w), 0, 255);
      out[p4 + 2] = clamp(Math.round(b + (vb - b) * w), 0, 255);
    }
  }

  ctx.putImageData(new ImageData(out, IMG, IMG), 0, 0);
  return c;
}

/** 현재 단계에 맞는 실사 메이크업 도구 이미지를 커서 끝점에 맞춰 자연스러운 그림자·누름 반응과 함께 그린다 */
function drawTool(
  ctx: CanvasRenderingContext2D,
  toolImg: HTMLImageElement | undefined,
  step: number,
  x: number,
  y: number,
  pressed: boolean,
  vx: number,
  time: number,
  idle: boolean,
) {
  if (!toolImg) return;
  ctx.save();
  const bob = idle ? Math.sin(time * 2.6) * 6 : 0;
  ctx.translate(x, y + bob);

  const aspect = toolImg.naturalWidth / Math.max(1, toolImg.naturalHeight);

  if (step === 0) {
    // 01 실사 세럼 스포이트 (하단 물방울 끝점이 커서 위치, 오른손 그립 각도)
    const h = 270;
    const w = h * aspect;
    if (pressed) ctx.translate(-2, 4);
    ctx.rotate(0.46);
    ctx.scale(1, pressed ? 0.97 : 1);
    ctx.shadowColor = 'rgba(15, 23, 42, 0.24)';
    ctx.shadowBlur = pressed ? 14 : 22;
    ctx.shadowOffsetX = pressed ? 5 : 10;
    ctx.shadowOffsetY = pressed ? 7 : 14;
    ctx.drawImage(toolImg, -w * 0.5, -(h - 5), w, h);
  } else if (step === 1) {
    // 02 실사 루비셀 쿠션 퍼프 (퍼프 중앙이 커서 위치, 누를 때 푹신하게 눌림)
    const size = 154;
    const scX = pressed ? 0.91 : 1;
    const scY = pressed ? 0.87 : 1;
    ctx.rotate(-0.12);
    ctx.scale(scX, scY);
    ctx.shadowColor = 'rgba(15, 23, 42, 0.22)';
    ctx.shadowBlur = pressed ? 10 : 24;
    ctx.shadowOffsetX = pressed ? 3 : 7;
    ctx.shadowOffsetY = pressed ? 5 : 14;
    ctx.drawImage(toolImg, -size * 0.5, -size * 0.5, size, size);
  } else if (step === 2) {
    // 03 실사 컨실러 도우풋 팁 (하단 크림 팁 끝점이 커서 위치)
    const h = 268;
    const w = h * aspect;
    if (pressed) ctx.translate(-2, 4);
    ctx.rotate(0.56);
    ctx.shadowColor = 'rgba(15, 23, 42, 0.24)';
    ctx.shadowBlur = pressed ? 12 : 20;
    ctx.shadowOffsetX = pressed ? 4 : 9;
    ctx.shadowOffsetY = pressed ? 6 : 12;
    ctx.drawImage(toolImg, -w * 0.48, -(h - 6), w, h);
  } else if (step === 3) {
    // 04 실사 파우더 브러시 (하단 풍성한 모 돔이 커서 위치, 쓸 때 모가 부드럽게 휨)
    const h = 310;
    const w = h * aspect;
    const sway = clamp(vx * 0.01, -0.22, 0.22);
    ctx.rotate(0.44 + sway);
    ctx.scale(pressed ? 1.05 : 1, pressed ? 0.95 : 1);
    ctx.shadowColor = 'rgba(15, 23, 42, 0.22)';
    ctx.shadowBlur = pressed ? 14 : 24;
    ctx.shadowOffsetX = pressed ? 5 : 10;
    ctx.shadowOffsetY = pressed ? 8 : 15;
    ctx.drawImage(toolImg, -w * 0.5, -(h - 34), w, h);
  }

  ctx.restore();
}

export default function PhotoFaceScene({
  step,
  stepKey,
  autoFillKey = 0,
  comparing = false,
  onStepComplete,
  onProgress,
  paused = false,
  reduced = false,
}: PhotoFaceSceneProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [loaded, setLoaded] = useState(false);

  const assetsRef = useRef<{
    imgs: HTMLImageElement[];
    tools: HTMLImageElement[];
    step5: HTMLCanvasElement;
    mask: HTMLCanvasElement;
    maskCtx: CanvasRenderingContext2D;
    layer: HTMLCanvasElement;
    layerCtx: CanvasRenderingContext2D;
  } | null>(null);

  const callbacksRef = useRef({ onStepComplete, onProgress });
  callbacksRef.current = { onStepComplete, onProgress };

  const stateRef = useRef({
    step,
    comparing,
    reduced,
    fillAlpha: 0,
    completing: false,
    completeTimer: 0,
    spotsHit: [false, false, false, false],
    spotAnim: [0, 0, 0, 0],
    pointer: { inside: false, down: false, x: 740, y: 460, lastPaintX: -999, lastPaintY: -999, vx: 0 },
    ripples: [] as Ripple[],
    particles: [] as PuffParticle[],
  });
  stateRef.current.comparing = comparing;
  stateRef.current.reduced = reduced;

  // 1. 4장 얼굴 이미지 + 4종 실사 도구 이미지 로드 + 5단계(보송+블러셔) 캔버스 1회 프리베이킹
  useEffect(() => {
    let cancelled = false;
    const loadImg = (url: string) =>
      new Promise<HTMLImageElement>((resolve, reject) => {
        const im = new Image();
        im.decoding = 'async';
        im.onload = () => resolve(im);
        im.onerror = reject;
        im.src = url;
      });

    Promise.all([
      Promise.all(FACE_URLS.map(loadImg)),
      Promise.all(TOOL_URLS.map(loadImg)),
    ]).then(([imgs, tools]) => {
      if (cancelled) return;
      const step5 = buildMatteBlushCanvas(imgs[3]);
      const mask = document.createElement('canvas');
      mask.width = IMG;
      mask.height = IMG;
      const maskCtx = mask.getContext('2d', { willReadFrequently: true })!;
      const layer = document.createElement('canvas');
      layer.width = IMG;
      layer.height = IMG;
      const layerCtx = layer.getContext('2d')!;
      assetsRef.current = { imgs, tools, step5, mask, maskCtx, layer, layerCtx };
      setLoaded(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // 2. 단계 변경 시 마스크·진행률 초기화
  useEffect(() => {
    const st = stateRef.current;
    st.step = step;
    st.fillAlpha = 0;
    st.completing = false;
    st.completeTimer = 0;
    st.spotsHit = [false, false, false, false];
    st.spotAnim = [0, 0, 0, 0];
    st.ripples = [];
    st.particles = [];
    if (assetsRef.current) {
      assetsRef.current.maskCtx.clearRect(0, 0, IMG, IMG);
    }
    const idlePos: Record<number, [number, number]> = {
      0: [815, 370],
      1: [825, 535],
      2: [795, 500],
      3: [815, 410],
    };
    if (!st.pointer.inside && idlePos[step]) {
      st.pointer.x = idlePos[step][0];
      st.pointer.y = idlePos[step][1];
    }
    callbacksRef.current.onProgress?.({
      percent: step >= 4 ? 100 : 0,
      spotsDone: step > 2 ? 4 : 0,
      spotsTotal: 4,
    });
  }, [step, stepKey]);

  // 3. 부모의 '바로 채우기' 버튼 동작
  const prevAutoFill = useRef(autoFillKey);
  useEffect(() => {
    if (autoFillKey === prevAutoFill.current) return;
    prevAutoFill.current = autoFillKey;
    const st = stateRef.current;
    const cur = st.step;
    if (cur < 0 || cur >= 4 || st.completing) return;
    st.completing = true;
    st.completeTimer = 0;
    if (cur === 2) {
      st.spotsHit = [true, true, true, true];
      st.spotAnim = [1, 1, 1, 1];
    }
    callbacksRef.current.onProgress?.({ percent: 100, spotsDone: 4, spotsTotal: 4 });
  }, [autoFillKey]);

  // 4. 페인팅 & 진행도 판정 도우미
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const toCanvasCoords = (e: PointerEvent): [number, number] => {
      const rect = canvas.getBoundingClientRect();
      return [
        ((e.clientX - rect.left) / rect.width) * IMG,
        ((e.clientY - rect.top) / rect.height) * IMG,
      ];
    };

    const stampBrush = (maskCtx: CanvasRenderingContext2D, x: number, y: number, radius: number, hardness = 0.35, alpha = 0.92) => {
      const g = maskCtx.createRadialGradient(x, y, radius * hardness, x, y, radius);
      g.addColorStop(0, `rgba(255,255,255,${alpha})`);
      g.addColorStop(0.65, `rgba(255,255,255,${alpha * 0.65})`);
      g.addColorStop(1, 'rgba(255,255,255,0)');
      maskCtx.fillStyle = g;
      maskCtx.beginPath();
      maskCtx.arc(x, y, radius, 0, Math.PI * 2);
      maskCtx.fill();
    };

    const spawnBurst = (x: number, y: number, count: number, color: string, speed: number, size: number) => {
      const st = stateRef.current;
      if (st.reduced) return;
      for (let i = 0; i < count; i++) {
        const a = Math.random() * Math.PI * 2;
        const sp = speed * (0.4 + Math.random() * 0.8);
        st.particles.push({
          x,
          y,
          vx: Math.cos(a) * sp,
          vy: Math.sin(a) * sp - speed * 0.25,
          r: size * (0.6 + Math.random() * 0.7),
          life: 0.45 + Math.random() * 0.35,
          maxLife: 0.7,
          color,
        });
      }
    };

    const measureProgress = () => {
      const assets = assetsRef.current;
      const st = stateRef.current;
      if (!assets || st.completing) return;
      const cur = st.step;

      if (cur === 2) {
        const done = st.spotsHit.filter(Boolean).length;
        const pct = Math.round((done / SPOTS.length) * 100);
        callbacksRef.current.onProgress?.({ percent: pct, spotsDone: done, spotsTotal: SPOTS.length });
        if (done >= SPOTS.length) {
          st.completing = true;
          st.completeTimer = 0;
        }
        return;
      }

      const data = assets.maskCtx.getImageData(0, 0, IMG, IMG).data;
      let hit = 0;
      let total = 0;

      if (cur === 0) {
        // 얼굴 타원 전체 샘플링
        for (let y = 200; y <= 685; y += 22) {
          for (let x = 310; x <= 715; x += 22) {
            if (((x - 512) / 195) ** 2 + ((y - 455) / 235) ** 2 <= 1) {
              total++;
              if (data[(y * IMG + x) * 4 + 3] > 110) hit++;
            }
          }
        }
        const pct = clamp(Math.round((hit / Math.max(1, total * 0.62)) * 100), 0, 100);
        callbacksRef.current.onProgress?.({ percent: pct, spotsDone: 0, spotsTotal: 4 });
        if (pct >= 100) {
          st.completing = true;
          st.completeTimer = 0;
        }
      } else if (cur === 1) {
        // 양 볼 붉은기 핵심 구간 샘플링
        for (const [cx, cy, cr] of CHEEK_ZONES) {
          for (let y = cy - cr; y <= cy + cr; y += 16) {
            for (let x = cx - cr; x <= cx + cr; x += 16) {
              if ((x - cx) ** 2 + (y - cy) ** 2 <= cr * cr) {
                total++;
                if (data[(Math.round(y) * IMG + Math.round(x)) * 4 + 3] > 110) hit++;
              }
            }
          }
        }
        const pct = clamp(Math.round((hit / Math.max(1, total * 0.68)) * 100), 0, 100);
        callbacksRef.current.onProgress?.({ percent: pct, spotsDone: 0, spotsTotal: 4 });
        if (pct >= 100) {
          st.completing = true;
          st.completeTimer = 0;
        }
      } else if (cur === 3) {
        // 이마 T존 + 양 볼·코 구간 샘플링
        for (const [cx, cy, cr] of POWDER_HINTS) {
          for (let y = cy - cr; y <= cy + cr; y += 16) {
            for (let x = cx - cr; x <= cx + cr; x += 16) {
              if ((x - cx) ** 2 + (y - cy) ** 2 <= cr * cr) {
                total++;
                if (data[(Math.round(y) * IMG + Math.round(x)) * 4 + 3] > 100) hit++;
              }
            }
          }
        }
        const pct = clamp(Math.round((hit / Math.max(1, total * 0.62)) * 100), 0, 100);
        callbacksRef.current.onProgress?.({ percent: pct, spotsDone: 4, spotsTotal: 4 });
        if (pct >= 100) {
          st.completing = true;
          st.completeTimer = 0;
        }
      }
    };

    const applyToolAt = (x: number, y: number, isClick: boolean) => {
      const assets = assetsRef.current;
      const st = stateRef.current;
      if (!assets || st.completing) return;
      const cur = st.step;
      if (cur < 0 || cur >= 4) return;

      if (cur === 0) {
        stampBrush(assets.maskCtx, x, y, isClick ? 142 : 108, 0.25, isClick ? 0.95 : 0.82);
        if (isClick || Math.random() < 0.32) {
          st.ripples.push({ x, y, r: 14, maxR: isClick ? 150 : 95, life: 0.55, maxLife: 0.55, color: 'rgba(96, 165, 250, 0.65)' });
          spawnBurst(x, y, isClick ? 10 : 4, 'rgba(147, 197, 253, 0.9)', isClick ? 180 : 110, 5.5);
        }
        measureProgress();
      } else if (cur === 1) {
        stampBrush(assets.maskCtx, x, y, 122, 0.38, 0.94);
        st.ripples.push({ x, y, r: 28, maxR: 118, life: 0.36, maxLife: 0.36, color: 'rgba(244, 114, 182, 0.55)' });
        spawnBurst(x, y, 8, 'rgba(245, 212, 193, 0.92)', 150, 5);
        measureProgress();
      } else if (cur === 2) {
        // 클릭 시 가장 가까운 미커버 잡티(반경 52px 이내)를 1개씩 정확히 커버, 드래그 시 24px 이내 커버
        const maxDist = isClick ? 52 : 24;
        let bestIdx = -1;
        let bestD = maxDist * maxDist;
        for (let i = 0; i < SPOTS.length; i++) {
          if (st.spotsHit[i]) continue;
          const [sx, sy] = SPOTS[i];
          const d2 = (x - sx) ** 2 + (y - sy) ** 2;
          if (d2 <= bestD) {
            bestD = d2;
            bestIdx = i;
          }
        }
        if (bestIdx !== -1) {
          const [sx, sy] = SPOTS[bestIdx];
          st.spotsHit[bestIdx] = true;
          st.spotAnim[bestIdx] = 0.01;
          stampBrush(assets.maskCtx, sx, sy, 28, 0.48, 1);
          st.ripples.push({ x: sx, y: sy, r: 6, maxR: 38, life: 0.4, maxLife: 0.4, color: 'rgba(251, 191, 36, 0.65)' });
          spawnBurst(sx, sy, 6, 'rgba(246, 220, 201, 0.95)', 95, 4);
          measureProgress();
        } else if (isClick) {
          // 빗나간 곳을 찍어도 컨실러 터치 피드백 표시
          st.ripples.push({ x, y, r: 5, maxR: 26, life: 0.3, maxLife: 0.3, color: 'rgba(214, 181, 109, 0.45)' });
        }
      } else if (cur === 3) {
        stampBrush(assets.maskCtx, x, y, isClick ? 155 : 138, 0.22, 0.85);
        spawnBurst(x, y, isClick ? 9 : 4, Math.random() > 0.45 ? 'rgba(255,255,255,0.88)' : 'rgba(252, 226, 236, 0.88)', 115, 5.5);
        measureProgress();
      }
    };

    const onPointerEnter = (e: PointerEvent) => {
      const [x, y] = toCanvasCoords(e);
      stateRef.current.pointer.inside = true;
      stateRef.current.pointer.x = x;
      stateRef.current.pointer.y = y;
    };

    const onPointerDown = (e: PointerEvent) => {
      const st = stateRef.current;
      if (st.step < 0 || st.step >= 4) return;
      try {
        canvas.setPointerCapture(e.pointerId);
      } catch {
        // 합성 이벤트 등에서는 포인터 캡처 생략
      }
      const [x, y] = toCanvasCoords(e);
      st.pointer.inside = true;
      st.pointer.down = true;
      st.pointer.x = x;
      st.pointer.y = y;
      st.pointer.lastPaintX = x;
      st.pointer.lastPaintY = y;
      applyToolAt(x, y, true);
    };

    const onPointerMove = (e: PointerEvent) => {
      const st = stateRef.current;
      const [x, y] = toCanvasCoords(e);
      st.pointer.vx = x - st.pointer.x;
      st.pointer.x = x;
      st.pointer.y = y;
      st.pointer.inside = true;

      if (!st.pointer.down || st.completing || st.step < 0 || st.step >= 4) return;
      const dist = Math.hypot(x - st.pointer.lastPaintX, y - st.pointer.lastPaintY);
      const spacing = st.step === 1 ? 54 : st.step === 2 ? 16 : 26;
      if (dist >= spacing) {
        st.pointer.lastPaintX = x;
        st.pointer.lastPaintY = y;
        applyToolAt(x, y, false);
      }
    };

    const onPointerUp = () => {
      stateRef.current.pointer.down = false;
    };

    const onPointerLeave = () => {
      stateRef.current.pointer.down = false;
      stateRef.current.pointer.inside = false;
    };

    canvas.addEventListener('pointerenter', onPointerEnter);
    canvas.addEventListener('pointerdown', onPointerDown);
    canvas.addEventListener('pointermove', onPointerMove);
    canvas.addEventListener('pointerup', onPointerUp);
    canvas.addEventListener('pointercancel', onPointerUp);
    canvas.addEventListener('pointerleave', onPointerLeave);
    return () => {
      canvas.removeEventListener('pointerenter', onPointerEnter);
      canvas.removeEventListener('pointerdown', onPointerDown);
      canvas.removeEventListener('pointermove', onPointerMove);
      canvas.removeEventListener('pointerup', onPointerUp);
      canvas.removeEventListener('pointercancel', onPointerUp);
      canvas.removeEventListener('pointerleave', onPointerLeave);
    };
  }, []);

  // 5. 메인 2D 렌더링 루프
  useEffect(() => {
    if (!loaded || paused) return;
    const canvas = canvasRef.current;
    const assets = assetsRef.current;
    if (!canvas || !assets) return;
    const ctx = canvas.getContext('2d')!;

    let raf = 0;
    let prev = performance.now();

    const render = (now: number) => {
      const dt = Math.min((now - prev) / 1000, 0.05);
      prev = now;
      const t = now / 1000;
      const st = stateRef.current;
      const cur = st.step;
      const { imgs, step5, mask, layer, layerCtx } = assets;

      // 단계 완료 애니메이션 (나머지 영역을 부드럽게 100%로 채운 뒤 다음 단계 알림)
      if (st.completing) {
        st.fillAlpha = Math.min(1, st.fillAlpha + dt * 2.6);
        if (st.fillAlpha >= 1) {
          st.completeTimer += dt;
          if (st.completeTimer >= 0.45) {
            st.completing = false;
            callbacksRef.current.onStepComplete?.(cur);
          }
        }
      }

      // 컨실러 크림 도트가 피부색으로 스며드는 애니메이션
      for (let i = 0; i < st.spotAnim.length; i++) {
        if (st.spotAnim[i] > 0 && st.spotAnim[i] < 1) {
          st.spotAnim[i] = Math.min(1, st.spotAnim[i] + dt * 3.4);
        }
      }

      st.pointer.vx *= 0.82;

      ctx.clearRect(0, 0, IMG, IMG);

      if (cur <= -1) {
        ctx.drawImage(imgs[0], 0, 0, IMG, IMG);
      } else if (cur >= 4) {
        // 완성 단계 (전후 비교 중이면 맨얼굴 face-1.png 표시)
        ctx.drawImage(st.comparing ? imgs[0] : step5, 0, 0, IMG, IMG);
      } else {
        const baseImg = imgs[cur];
        const nextImg: CanvasImageSource = cur === 3 ? step5 : imgs[cur + 1];
        ctx.drawImage(baseImg, 0, 0, IMG, IMG);

        // 사용자가 칠한 마스크 + 완료 페이드인 합쳐서 다음 단계 얼굴 합성
        layerCtx.globalCompositeOperation = 'source-over';
        layerCtx.clearRect(0, 0, IMG, IMG);
        layerCtx.drawImage(mask, 0, 0);
        if (st.fillAlpha > 0) {
          layerCtx.fillStyle = `rgba(255,255,255,${st.fillAlpha})`;
          layerCtx.fillRect(0, 0, IMG, IMG);
        }
        layerCtx.globalCompositeOperation = 'source-in';
        layerCtx.drawImage(nextImg, 0, 0, IMG, IMG);
        ctx.drawImage(layer, 0, 0);
      }

      // ---------- 단계별 가이드 표시 (아직 안 칠한 부위 안내) ----------
      if (!st.completing && cur >= 0 && cur < 4) {
        const pulse = 0.5 + 0.5 * Math.sin(t * 3.6);
        ctx.save();
        if (cur === 0 && st.fillAlpha === 0) {
          for (const [hx, hy] of MOIST_HINTS) {
            const a = assets.maskCtx.getImageData(hx, hy, 1, 1).data[3];
            if (a > 120) continue;
            ctx.strokeStyle = `rgba(59, 130, 246, ${0.28 + 0.25 * pulse})`;
            ctx.lineWidth = 2.5;
            ctx.setLineDash([7, 6]);
            ctx.beginPath();
            ctx.arc(hx, hy, 38 + pulse * 5, 0, Math.PI * 2);
            ctx.stroke();
          }
        } else if (cur === 1) {
          for (const [cx, cy, cr] of CHEEK_ZONES) {
            const a = assets.maskCtx.getImageData(cx, cy, 1, 1).data[3];
            if (a > 150) continue;
            ctx.strokeStyle = `rgba(236, 72, 153, ${0.30 + 0.25 * pulse})`;
            ctx.lineWidth = 2.5;
            ctx.setLineDash([8, 6]);
            ctx.beginPath();
            ctx.arc(cx, cy, cr * 0.72 + pulse * 4, 0, Math.PI * 2);
            ctx.stroke();
          }
        } else if (cur === 2) {
          for (let i = 0; i < SPOTS.length; i++) {
            const [sx, sy] = SPOTS[i];
            if (!st.spotsHit[i]) {
              ctx.strokeStyle = `rgba(245, 158, 11, ${0.55 + 0.35 * pulse})`;
              ctx.lineWidth = 2.5;
              ctx.beginPath();
              ctx.arc(sx, sy, 16 + pulse * 3.5, 0, Math.PI * 2);
              ctx.stroke();
            } else if (st.spotAnim[i] < 1) {
              // 방금 찍은 컨실러 크림 도트가 자연스럽게 녹아드는 연출
              const fade = 1 - st.spotAnim[i];
              ctx.fillStyle = `rgba(246, 216, 194, ${fade * 0.85})`;
              ctx.beginPath();
              ctx.arc(sx, sy, 10 * (0.7 + 0.3 * fade), 0, Math.PI * 2);
              ctx.fill();
            }
          }
        } else if (cur === 3) {
          for (const [cx, cy, cr] of POWDER_HINTS) {
            const a = assets.maskCtx.getImageData(cx, cy, 1, 1).data[3];
            if (a > 130) continue;
            ctx.strokeStyle = `rgba(139, 92, 246, ${0.24 + 0.22 * pulse})`;
            ctx.lineWidth = 2.5;
            ctx.setLineDash([8, 7]);
            ctx.beginPath();
            ctx.arc(cx, cy, cr * 0.68 + pulse * 4, 0, Math.PI * 2);
            ctx.stroke();
          }
        }
        ctx.restore();
      }

      // ---------- 파동 & 파우더·수분 파티클 ----------
      for (let i = st.ripples.length - 1; i >= 0; i--) {
        const rp = st.ripples[i];
        rp.life -= dt;
        if (rp.life <= 0) {
          st.ripples.splice(i, 1);
          continue;
        }
        const k = 1 - rp.life / rp.maxLife;
        const radius = rp.r + (rp.maxR - rp.r) * (1 - (1 - k) * (1 - k));
        ctx.save();
        ctx.globalAlpha = 1 - k;
        ctx.strokeStyle = rp.color;
        ctx.lineWidth = 3 * (1 - k * 0.6);
        ctx.beginPath();
        ctx.arc(rp.x, rp.y, radius, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }

      for (let i = st.particles.length - 1; i >= 0; i--) {
        const pt = st.particles[i];
        pt.life -= dt;
        if (pt.life <= 0) {
          st.particles.splice(i, 1);
          continue;
        }
        pt.vy += 220 * dt;
        pt.x += pt.vx * dt;
        pt.y += pt.vy * dt;
        ctx.save();
        ctx.globalAlpha = clamp(pt.life / pt.maxLife, 0, 1);
        ctx.fillStyle = pt.color;
        ctx.beginPath();
        ctx.arc(pt.x, pt.y, pt.r, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      // ---------- 완성 단계 반짝이 ----------
      if (cur >= 4 && !st.comparing && !st.reduced) {
        const seeds: [number, number, number][] = [
          [245, 250, 0],
          [785, 275, 1.3],
          [235, 595, 2.5],
          [795, 585, 3.8],
          [690, 175, 5.0],
        ];
        for (const [sx, sy, ph] of seeds) {
          const s = (0.55 + 0.45 * Math.sin(t * 3.8 + ph)) * 18;
          ctx.save();
          ctx.translate(sx, sy);
          ctx.fillStyle = ph > 2 ? 'rgba(251, 191, 36, 0.9)' : 'rgba(167, 139, 250, 0.9)';
          ctx.beginPath();
          ctx.moveTo(0, -s);
          ctx.quadraticCurveTo(s * 0.16, -s * 0.16, s, 0);
          ctx.quadraticCurveTo(s * 0.16, s * 0.16, 0, s);
          ctx.quadraticCurveTo(-s * 0.16, s * 0.16, -s, 0);
          ctx.quadraticCurveTo(-s * 0.16, -s * 0.16, 0, -s);
          ctx.fill();
          ctx.restore();
        }
      }

      // ---------- 현재 실사 도구 그리기 ----------
      if (cur >= 0 && cur < 4) {
        drawTool(
          ctx,
          assets.tools[cur],
          cur,
          st.pointer.x,
          st.pointer.y,
          st.pointer.down,
          st.pointer.vx,
          t,
          !st.pointer.inside,
        );
      }

      raf = requestAnimationFrame(render);
    };

    raf = requestAnimationFrame(render);
    return () => cancelAnimationFrame(raf);
  }, [loaded, paused]);

  const activeTool = step >= 0 && step < 4;

  return (
    <div className={`face-studio ${activeTool ? 'has-tool' : ''}`}>
      {!loaded && (
        <img className="face-studio-poster" src="/assets/face-1.png" alt="" aria-hidden="true" />
      )}
      <canvas
        ref={canvasRef}
        width={IMG}
        height={IMG}
        className="face-studio-canvas"
      />
    </div>
  );
}
