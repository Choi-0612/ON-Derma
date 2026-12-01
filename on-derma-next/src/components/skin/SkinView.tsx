'use client';
// 3D 장면을 감싸는 껍데기: three 번들을 나중에 불러오고(첫 화면을 가볍게),
// WebGL 이 없으면 CSS 단면으로 대신하고, 화면 밖에 있으면 그리기를 멈춘다.
import dynamic from 'next/dynamic';
import { useRef } from 'react';
import { useCanvasEnv } from '@/components/three/useCanvasEnv';
import type { SkinSceneProps } from './SkinScene';
import { STAGE_META, type Stage } from './stages';

export function SkinFallback({ visible }: { visible: Stage[] }) {
  return (
    <div className="skin-fallback" aria-hidden="true">
      <div className="skin-fb-block">
        {[...visible].reverse().map(s => <span key={s} className="skin-fb-film" style={{ background: STAGE_META[s].color }} />)}
        <span className="skin-fb-layer corneum" />
        <span className="skin-fb-layer epidermis" />
        <span className="skin-fb-layer dermis" />
      </div>
    </div>
  );
}

const SkinScene = dynamic(() => import('./SkinScene'), { ssr: false, loading: () => <SkinFallback visible={[]} /> });

type Props = Omit<SkinSceneProps, 'paused' | 'reduced'> & { label: string; className?: string };

export function SkinView({ label, className = '', ...scene }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const { gl, inView, reduced } = useCanvasEnv(ref);

  return (
    <div ref={ref} className={`skin-view ${className}`} role="img" aria-label={label}>
      {gl ? <SkinScene {...scene} reduced={reduced} paused={!inView} /> : <SkinFallback visible={scene.visible} />}
    </div>
  );
}
