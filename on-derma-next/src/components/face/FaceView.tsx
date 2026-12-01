'use client';
// 메인 얼굴 래퍼:
// - variant: 'photo' = 사용자가 도구를 직접 조작하는 2D 실사 메이크업 캔버스
// - variant: 'clay'  = 기존 3D 클레이 캐릭터 (되돌릴 수 있게 보존)
import dynamic from 'next/dynamic';
import { useRef } from 'react';
import { useCanvasEnv } from '@/components/three/useCanvasEnv';
import type { FacePhase } from './FaceScene';
import type { PhotoProgressInfo } from './PhotoFaceScene';

export function FaceFallback({ variant }: { variant: 'photo' | 'clay' }) {
  if (variant === 'photo') {
    return (
      <div className="face-fallback" aria-hidden="true">
        <img className="face-fb-photo" src="/assets/face-1.png" alt="" />
      </div>
    );
  }
  return (
    <div className="face-fallback" aria-hidden="true">
      <div className="face-fb-head"><i className="eye l" /><i className="eye r" /><i className="cheek l" /><i className="cheek r" /><i className="mouth" /></div>
    </div>
  );
}

const ClayScene = dynamic(() => import('./FaceScene'), { ssr: false, loading: () => <FaceFallback variant="clay" /> });
const PhotoScene = dynamic(() => import('./PhotoFaceScene'), { ssr: false, loading: () => <FaceFallback variant="photo" /> });

type Props = {
  variant?: 'photo' | 'clay';
  /** 실사(photo): 부모가 단계를 관리하고 사용자가 직접 도구로 채우면 onStepComplete */
  step?: FacePhase;
  stepKey?: number;
  autoFillKey?: number;
  comparing?: boolean;
  onStepComplete?: (completedStep: number) => void;
  onProgress?: (info: PhotoProgressInfo) => void;
  /** 클레이(clay): 장면이 자동으로 돌며 단계를 알려 줌 */
  onPhase?: (p: FacePhase) => void;
  label: string;
  className?: string;
};

export function FaceView({
  variant = 'photo',
  label,
  className = '',
  onPhase,
  step = 0,
  stepKey = 0,
  autoFillKey = 0,
  comparing = false,
  onStepComplete,
  onProgress,
}: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const { gl, inView, reduced } = useCanvasEnv(ref);
  return (
    <div ref={ref} className={`face-view ${className}`} role="img" aria-label={label}>
      {variant === 'photo' ? (
        <PhotoScene
          step={step}
          stepKey={stepKey}
          autoFillKey={autoFillKey}
          comparing={comparing}
          onStepComplete={onStepComplete}
          onProgress={onProgress}
          reduced={reduced}
          paused={!inView}
        />
      ) : !gl ? (
        <FaceFallback variant="clay" />
      ) : (
        <ClayScene onPhase={onPhase} reduced={reduced} paused={!inView} />
      )}
    </div>
  );
}
