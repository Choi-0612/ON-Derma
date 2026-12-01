'use client';
// 메이크업 가이드를 한 단계씩 넘기며 보는 화면.
// 왼쪽 피부 단면 3D 위에 지금 단계까지의 층이 쌓이고, 오른쪽 카드에 그 단계의 방법이 나온다.
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import { useEffect, useMemo, useState, type KeyboardEvent } from 'react';
import { ArrowLeft, ArrowRight, Layers, ListOrdered } from 'lucide-react';
import { SkinView } from '@/components/skin/SkinView';
import { STAGE_META, classifyStep, stagesUpTo } from '@/components/skin/stages';

type Step = { title: string; method: string };

export function MakeupStepper({ steps }: { steps: Step[] }) {
  const [index, setIndex] = useState(0);
  const [dir, setDir] = useState(1);
  const [view, setView] = useState<'steps' | 'list'>('steps');
  const reduced = useReducedMotion();
  const signature = steps.map(s => s.title).join('|');
  useEffect(() => { setIndex(0); }, [signature]);

  const stages = useMemo(() => steps.map((s, i) => classifyStep(s, i, steps.length)), [steps]);
  if (!steps.length) return null;
  const current = Math.min(index, steps.length - 1);
  const step = steps[current];
  const stage = stages[current];
  const visible = stagesUpTo(stages, current);
  const last = steps.length - 1;

  function go(next: number) {
    if (next < 0 || next > last || next === current) return;
    setDir(next > current ? 1 : -1);
    setIndex(next);
  }
  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === 'ArrowRight') { e.preventDefault(); go(current + 1); }
    if (e.key === 'ArrowLeft') { e.preventDefault(); go(current - 1); }
  }

  const shift = reduced ? 0 : 28;
  const label = `피부 단면 그림. ${visible.map(s => STAGE_META[s].layer).join(', ') || '아무것도 바르지 않은 피부'}까지 쌓인 모습`;

  return (
    <div className="mk">
      <div className="mk-top">
        <p className="mk-count"><strong>STEP {String(current + 1).padStart(2, '0')}</strong> / {String(steps.length).padStart(2, '0')}</p>
        <div className="segmented" role="group" aria-label="보기 방식">
          <button aria-pressed={view === 'steps'} className={view === 'steps' ? 'active' : ''} onClick={() => setView('steps')}><Layers size={15} />단계별로</button>
          <button aria-pressed={view === 'list'} className={view === 'list' ? 'active' : ''} onClick={() => setView('list')}><ListOrdered size={15} />한눈에 보기</button>
        </div>
      </div>

      {view === 'list' ? (
        <div className="makeup-steps">
          {steps.map((s, i) => (
            <article key={`${s.title}-${i}`}>
              <span className="step-index">{String(i + 1).padStart(2, '0')}</span>
              <div><h3>{s.title}</h3><p>{s.method}</p></div>
            </article>
          ))}
        </div>
      ) : (
        <div className="mk-stage" onKeyDown={onKey}>
          <div className="mk-visual">
            <SkinView visible={visible} active={stage} labels interactive label={label} />
            <ul className="mk-legend" aria-label="쌓인 층">
              {visible.map(s => (
                <li key={s} className={s === stage ? 'on' : ''} style={{ '--c': STAGE_META[s].color } as React.CSSProperties}>{STAGE_META[s].layer}</li>
              ))}
            </ul>
          </div>

          <div className="mk-card">
            <div className="mk-progress" aria-hidden="true"><motion.span animate={{ width: `${((current + 1) / steps.length) * 100}%` }} transition={{ duration: reduced ? 0 : 0.45, ease: [0.22, 1, 0.36, 1] }} /></div>
            <div className="mk-body" aria-live="polite">
              <AnimatePresence mode="wait" initial={false} custom={dir}>
                <motion.div
                  key={current}
                  custom={dir}
                  initial={{ opacity: 0, x: dir * shift }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={{ opacity: 0, x: -dir * shift }}
                  transition={{ duration: reduced ? 0 : 0.28, ease: [0.22, 1, 0.36, 1] }}
                >
                  <span className="mk-chip" style={{ '--c': STAGE_META[stage].color } as React.CSSProperties}>{STAGE_META[stage].label}</span>
                  <h3>{step.title}</h3>
                  <p>{step.method}</p>
                </motion.div>
              </AnimatePresence>
            </div>
            <div className="mk-nav">
              <button className="button outline" onClick={() => go(current - 1)} disabled={current === 0}><ArrowLeft size={16} />이전</button>
              {current < last
                ? <button className="button" onClick={() => go(current + 1)}>다음 단계<ArrowRight size={16} /></button>
                : <button className="button outline" onClick={() => go(0)}>처음부터 다시</button>}
            </div>
          </div>

          <ol className="mk-rail">
            {steps.map((s, i) => (
              <li key={`${s.title}-${i}`}>
                <button
                  className={i === current ? 'on' : i < current ? 'done' : ''}
                  aria-current={i === current ? 'step' : undefined}
                  onClick={() => go(i)}
                  style={{ '--c': STAGE_META[stages[i]].color } as React.CSSProperties}
                >
                  <span>{String(i + 1).padStart(2, '0')}</span>{s.title}
                </button>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
