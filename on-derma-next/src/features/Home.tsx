'use client';
// 메인 화면: 사용자가 도구를 직접 움직여 메이크업 4단계를 체험하는 2D 실사 히어로 + 스크롤로 나타나는 이용 방법.
import Link from 'next/link';
import { AnimatePresence, motion, useReducedMotion, type Variants } from 'motion/react';
import { useState } from 'react';
import { ArrowRight, Eye, MousePointerClick, RotateCcw, Sparkles } from 'lucide-react';
import { FaceView } from '@/components/face/FaceView';
import type { FacePhase } from '@/components/face/FaceScene';
import type { PhotoProgressInfo } from '@/components/face/PhotoFaceScene';
import { STAGE_META } from '@/components/skin/stages';

const EASE = [0.22, 1, 0.36, 1] as const;
const stagger: Variants = { hidden: {}, show: { transition: { staggerChildren: 0.09, delayChildren: 0.05 } } };
const rise: Variants = { hidden: { opacity: 0, y: 18 }, show: { opacity: 1, y: 0, transition: { duration: 0.6, ease: EASE } } };

const HERO_STEPS = [
  {
    verb: '바르기',
    what: '보습',
    color: STAGE_META.prep.color,
    guide: '스포이트로 얼굴에 세럼을 톡톡·쓱 발라 보세요',
    activeSay: '촉촉~ 수분이 스며들어요!',
  },
  {
    verb: '두드리기',
    what: '베이스',
    color: STAGE_META.base.color,
    guide: '쿠션 퍼프로 양 볼 붉은기를 톡톡 두드려 보세요',
    activeSay: '톡톡톡! 붉은기가 정돈돼요',
  },
  {
    verb: '커버',
    what: '잡티',
    color: STAGE_META.spot.color,
    guide: '컨실러 팁으로 코 옆 잡티 4곳을 콕콕 찍어 보세요',
    activeSay: '콕콕, 감쪽같이 커버!',
  },
  {
    verb: '마무리',
    what: '파우더',
    color: STAGE_META.set.color,
    guide: '브러시로 이마·볼을 쓱쓱 쓸어 보송하게 마무리해요',
    activeSay: '쓱쓱~ 보송하고 생기 있게!',
  },
];

export function HomeHero() {
  const reduced = useReducedMotion();
  // 0 바르기 → 1 두드리기 → 2 커버 → 3 마무리 → 4 완성
  const [step, setStep] = useState<FacePhase>(0);
  const [stepKey, setStepKey] = useState(0);
  const [autoFillKey, setAutoFillKey] = useState(0);
  const [comparing, setComparing] = useState(false);
  const [progress, setProgress] = useState<PhotoProgressInfo>({ percent: 0, spotsDone: 0, spotsTotal: 4 });

  const go = (s: FacePhase) => {
    setComparing(false);
    setStep(s);
    setStepKey(k => k + 1);
  };

  const handleStepComplete = (completedStep: number) => {
    const next = Math.min(4, completedStep + 1) as FacePhase;
    setComparing(false);
    setStep(next);
    setStepKey(k => k + 1);
  };

  const currentMeta = step >= 0 && step < 4 ? HERO_STEPS[step] : null;
  const bubble =
    step >= 4
      ? comparing
        ? '처음 맨얼굴 (전후 비교 중)'
        : '완성! 오늘도 예쁘게'
      : currentMeta
        ? progress.percent > 0
          ? step === 2
            ? `콕콕! 잡티 커버 ${progress.spotsDone}/${progress.spotsTotal}`
            : currentMeta.activeSay
          : currentMeta.guide
        : '';

  const statusText =
    step >= 4
      ? '4단계 메이크업 완성'
      : step === 2
        ? `잡티 커버 ${progress.spotsDone} / ${progress.spotsTotal}`
        : `${currentMeta?.verb ?? ''} ${progress.percent}%`;

  return (
    <section className="hm-hero container">
      <motion.div className="hm-copy" variants={stagger} initial={reduced ? false : 'hidden'} animate="show">
        <motion.span className="hm-eyebrow" variants={rise}><span className="status-dot" />1분 맞춤 문진 · 내 피부 전용 메이크업 가이드</motion.span>
        <motion.h1 variants={rise}>내 피부에 맞는 메이크업은 뭘까?<br />메이크업 순서부터 스킨케어 제품 추천까지</motion.h1>
        <motion.p variants={rise}>질문 6개면 충분해요. 내 피부 고민과 평소 화장 습관에 맞춰{' '}<br className="hm-br" />메이크업 순서부터 잘 맞는 성분, 올리브영 추천템까지 알려 드려요.</motion.p>
        <motion.div className="hm-actions" variants={rise}>
          <Link className="button" href="/consultation">1분 만에 내 가이드 받기 <ArrowRight size={18} /></Link>
          <Link className="hm-link" href="/guide/demo">예시 결과 먼저 보기 <ArrowRight size={16} /></Link>
        </motion.div>
      </motion.div>

      <motion.div
        className="hm-visual"
        initial={reduced ? false : { opacity: 0, scale: 0.96, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.9, ease: EASE, delay: 0.15 }}
      >
        <div className="hm-try-head">
          <span className="hm-try-badge">
            <MousePointerClick size={15} />직접 해보는 피부 고민 해결 체험
          </span>
        </div>
        <div className="hm-card">
          <FaceView
            className="hm-face"
            variant="photo"
            step={step}
            stepKey={stepKey}
            autoFillKey={autoFillKey}
            comparing={comparing}
            onStepComplete={handleStepComplete}
            onProgress={setProgress}
            label="가상 인물의 2D 메이크업 체험 캔버스. 스포이트, 쿠션 퍼프, 컨실러 팁, 파우더 브러시를 직접 움직여 단계별 피부 변화를 체험할 수 있습니다"
          />
          <AnimatePresence>
            {!reduced && bubble && (
              <motion.span
                key={bubble}
                className="hm-bubble"
                aria-hidden="true"
                initial={{ opacity: 0, scale: 0.85, y: 6 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.9, y: -4 }}
                transition={{ type: 'spring', stiffness: 420, damping: 24 }}
              >{bubble}</motion.span>
            )}
          </AnimatePresence>
          <ol className="hm-stages" aria-label="메이크업 단계">
            {HERO_STEPS.map((s, i) => (
              <li key={s.verb}>
                <button
                  type="button"
                  className={i < step || step === 4 ? 'done' : i === step ? 'on' : ''}
                  aria-current={i === step ? 'step' : undefined}
                  onClick={() => go(i as FacePhase)}
                  style={{ '--c': s.color } as React.CSSProperties}
                >
                  <span>{String(i + 1).padStart(2, '0')}</span><b>{s.verb}</b>{s.what}
                </button>
              </li>
            ))}
          </ol>
          <div className="hm-controls">
            {step < 4 ? (
              <>
                <div className="hm-meter" aria-hidden="true">
                  <span>{statusText}</span>
                  <i><b style={{ width: `${progress.percent}%`, background: currentMeta?.color }} /></i>
                </div>
                <button type="button" className="hm-next" onClick={() => setAutoFillKey(k => k + 1)}>
                  <Sparkles size={15} />바로 채우기
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  className={`hm-compare ${comparing ? 'on' : ''}`}
                  onClick={() => setComparing(v => !v)}
                >
                  <Eye size={15} />{comparing ? '완성 얼굴 보기' : '맨얼굴 비교'}
                </button>
                <button type="button" className="hm-next" onClick={() => go(0)}>
                  <RotateCcw size={15} />처음부터 다시
                </button>
              </>
            )}
          </div>
        </div>
        <p className="hm-ai-note">
          위 이미지는 AI로 생성된 가상 인물이며 실제 사람이 아닙니다.
          <br />
          이해를 돕기 위한 연출 예시이며, 피부 상태에 따라 실제 메이크업 결과는 다를 수 있습니다.
        </p>
        <p className="sr-only" aria-live="polite">{statusText}</p>
      </motion.div>
    </section>
  );
}

const HOW = [
  { title: '1분 만에 피부 고민 체크', body: '‘오후면 볼이 들떠요’, ‘코 옆에 끼어요’ 같은 평소 고민과 자주 쓰는 도구를 가볍게 골라요.' },
  { title: '들뜸 없는 순서·성분 처방', body: '내 피부에 맞는 기초 준비부터 베이스·잡티 커버 노하우, 꼭 필요한 성분까지 한눈에 정리해 드려요.' },
  { title: '예산 맞춤 올리브영 템 비교', body: '원하는 제형과 예산만 고르면 추천 성분이 담긴 올리브영 인기 제품을 최대 3개까지 비교할 수 있어요.' },
];

export function HomeHow() {
  const reduced = useReducedMotion();
  return (
    <motion.section
      className="hm-how container"
      id="how"
      variants={stagger}
      initial={reduced ? false : 'hidden'}
      whileInView="show"
      viewport={{ once: true, amount: 0.3 }}
    >
      {HOW.map((h, i) => (
        <motion.div key={h.title} variants={rise} whileHover={reduced ? undefined : { y: -4 }}>
          <span>{i + 1}</span>
          <h2>{h.title}</h2>
          <p>{h.body}</p>
        </motion.div>
      ))}
    </motion.section>
  );
}
