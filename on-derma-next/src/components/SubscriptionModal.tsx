'use client';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import { useCallback, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { ArrowRight, Check, RotateCcw, Sparkles, X } from 'lucide-react';

const QUOTA_KEY = 'on-derma-next:v1:daily-quota';
const OPEN_EVENT = 'on-derma:open-subscription';
const QUOTA_EVENT = 'on-derma:quota-change';

function todayKey() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export function readDailyRemaining(): number {
  if (typeof window === 'undefined') return 1;
  try {
    const raw = window.localStorage.getItem(QUOTA_KEY);
    if (!raw) return 1;
    const parsed = JSON.parse(raw) as { date?: string; used?: number };
    if (parsed.date !== todayKey()) return 1;
    return Math.max(0, 1 - (parsed.used || 0));
  } catch {
    return 1;
  }
}

export function markDailyGuideUsed() {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.setItem(QUOTA_KEY, JSON.stringify({ date: todayKey(), used: 1 }));
    window.dispatchEvent(new Event(QUOTA_EVENT));
  } catch {
    // 저장소 제한 환경 무시
  }
}

export function resetDailyGuideQuota() {
  if (typeof window === 'undefined') return;
  try {
    window.localStorage.removeItem(QUOTA_KEY);
    window.dispatchEvent(new Event(QUOTA_EVENT));
  } catch {
    // 저장소 제한 환경 무시
  }
}

export function openSubscriptionModal() {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new Event(OPEN_EVENT));
}

export function useDailyQuota() {
  const [remaining, setRemaining] = useState(1);
  useEffect(() => {
    const sync = () => setRemaining(readDailyRemaining());
    sync();
    window.addEventListener(QUOTA_EVENT, sync);
    window.addEventListener('storage', sync);
    return () => {
      window.removeEventListener(QUOTA_EVENT, sync);
      window.removeEventListener('storage', sync);
    };
  }, []);
  return remaining;
}

export function SubscriptionModal() {
  const reduced = useReducedMotion();
  const [mounted, setMounted] = useState(false);
  const [open, setOpen] = useState(false);
  const [previewApplied, setPreviewApplied] = useState(false);
  const remaining = useDailyQuota();

  const close = useCallback(() => {
    setOpen(false);
    setPreviewApplied(false);
  }, []);

  useEffect(() => {
    setMounted(true);
    const onOpen = () => {
      setPreviewApplied(false);
      setOpen(true);
    };
    window.addEventListener(OPEN_EVENT, onOpen);
    return () => window.removeEventListener(OPEN_EVENT, onOpen);
  }, []);

  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close();
    };
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener('keydown', onKey);
    };
  }, [open, close]);

  if (!mounted) return null;

  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div
          className="sub-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="sub-modal-title"
          initial={reduced ? false : { opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={reduced ? undefined : { opacity: 0 }}
          transition={{ duration: 0.18 }}
          onClick={e => {
            if (e.target === e.currentTarget) close();
          }}
        >
          <motion.div
            className="sub-modal-card"
            initial={reduced ? false : { opacity: 0, scale: 0.95, y: 14 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={reduced ? undefined : { opacity: 0, scale: 0.96, y: 10 }}
            transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
          >
            <button type="button" className="icon-button sub-modal-close" aria-label="구독 안내 닫기" onClick={close}>
              <X size={20} />
            </button>

            <div className="sub-modal-head">
              <span className="sub-eyebrow">
                <Sparkles size={13} />ON.Derma 멤버십 요금제
              </span>
              <h2 id="sub-modal-title">하루 1회 무료로 시작하고, 필요할 땐 무제한으로</h2>
              <p>상황·계절마다 달라지는 피부 컨디션에 맞춰 언제든 맞춤 메이크업 가이드를 받아보세요.</p>
            </div>

            <div className="sub-plan-grid">
              {/* Free 플랜 */}
              <article className="sub-plan">
                <div className="sub-plan-top">
                  <span className="sub-plan-name">Free · 기본 플랜</span>
                  <div className="sub-price-row">
                    <strong>0원</strong>
                    <span>/ 평생 무료</span>
                  </div>
                  <span className={`sub-quota-tag ${remaining === 0 ? 'zero' : ''}`}>
                    오늘 잔여 무료 생성 {remaining} / 1회
                  </span>
                </div>
                <ul className="sub-features">
                  <li><Check size={15} />맞춤 메이크업·스킨케어 가이드 <b>하루 1회 생성</b></li>
                  <li><Check size={15} />4축 밸런스 피부유형(BSTI) 진단 무료</li>
                  <li><Check size={15} />가이드 결과 기반 AI 추가 질문 <b>하루 1회</b></li>
                  <li><Check size={15} />가이드 저장 <b>7회</b></li>
                </ul>
                <button type="button" className="button outline sub-plan-btn" onClick={close}>
                  현재 이용 중인 플랜
                </button>
              </article>

              {/* Plus 구독 플랜 */}
              <article className="sub-plan featured">
                <span className="sub-best-pill">추천 멤버십</span>
                <div className="sub-plan-top">
                  <span className="sub-plan-name">ON.Derma Plus</span>
                  <div className="sub-price-row">
                    <strong>월 1,900원</strong>
                    <span>/ 언제든 해지 가능</span>
                  </div>
                  <span className="sub-quota-tag plus">가이드 생성 횟수 무제한</span>
                </div>
                <ul className="sub-features">
                  <li><Check size={15} /><b>가이드 무제한 생성</b></li>
                  <li><Check size={15} />4축 밸런스 피부유형(BSTI) 진단 무료</li>
                  <li><Check size={15} />가이드 결과 기반 <b>AI 추가 질문 무제한</b></li>
                  <li><Check size={15} /><b>가이드 저장 제한 없음</b></li>
                </ul>
                <button
                  type="button"
                  className="button sub-plan-btn"
                  onClick={() => setPreviewApplied(true)}
                >
                  월 1,900원으로 구독 시작하기 <ArrowRight size={16} />
                </button>
              </article>
            </div>

            {previewApplied && (
              <div className="sub-demo-toast" role="status">
                <div>
                  <strong>캡스톤 시연용 프리뷰 화면입니다</strong>
                  <p>실제 결제는 진행되지 않으며, 발표 시연 중에는 잔여 횟수가 0회여도 계속 가이드를 생성하실 수 있습니다.</p>
                </div>
                {remaining === 0 && (
                  <button
                    type="button"
                    className="sub-reset-btn"
                    onClick={() => {
                      resetDailyGuideQuota();
                      setPreviewApplied(false);
                    }}
                  >
                    <RotateCcw size={13} />무료 횟수 1회로 초기화
                  </button>
                )}
              </div>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}
