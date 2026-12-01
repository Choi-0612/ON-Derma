'use client';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useRef, useState } from 'react';
import { Menu, Sparkles, X } from 'lucide-react';
import { openSubscriptionModal, SubscriptionModal } from '@/components/SubscriptionModal';

export function Brand() {
  return (
    <Link className="brand" href="/" aria-label="ON.Derma 홈">
      <img src="/assets/on-derma-logo.png?v=blue" alt="ON.Derma" width={2172} height={724} />
    </Link>
  );
}

export function Header() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const btn = useRef<HTMLButtonElement>(null);
  const close = () => {
    setOpen(false);
    btn.current?.focus();
  };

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
  }, [open]);

  useEffect(() => {
    setOpen(false);
  }, [path]);

  return (
    <header className="header">
      <div className="header-inner">
        <Brand />
        <nav className={open ? 'nav open' : 'nav'} aria-label="주 메뉴">
          <Link href="/#how" onClick={() => setOpen(false)}>이용 방법</Link>
          <Link href="/skin-type" onClick={() => setOpen(false)}>피부유형 알아보기</Link>
          <Link href="/saved" aria-current={path === '/saved' ? 'page' : undefined} onClick={() => setOpen(false)}>나의 가이드</Link>
          <button
            type="button"
            className="nav-sub"
            onClick={() => {
              setOpen(false);
              openSubscriptionModal();
            }}
          >
            구독 요금제 (월 1,900원)
          </button>
          <Link className="nav-login" href="/login" onClick={() => setOpen(false)}>로그인</Link>
        </nav>
        <div className="header-right">
          <button type="button" className="header-sub-btn" onClick={openSubscriptionModal}>
            <Sparkles size={14} />구독
          </button>
          <Link className="login-link" href="/login">로그인</Link>
          <button
            ref={btn}
            className="icon-button mobile-menu"
            aria-label={open ? '메뉴 닫기' : '메뉴 열기'}
            aria-expanded={open}
            onClick={() => (open ? close() : setOpen(true))}
          >
            {open ? <X /> : <Menu />}
          </button>
        </div>
      </div>
      {open && <div className="nav-backdrop" aria-hidden="true" onClick={close} />}
      <SubscriptionModal />
    </header>
  );
}

export function Footer() {
  return (
    <footer className="footer">
      <div className="container footer-top">
        <Brand />
        <p>피부 문진 기반 메이크업 가이드</p>
      </div>
      <div className="container footer-bottom">
        <p>의학적 진단을 대신하지 않습니다. 제품 구매 전 전성분과 최신 판매 정보를 확인해 주세요.</p>
        <span>© 2026 ON.Derma · 캡스톤 프로젝트</span>
      </div>
    </footer>
  );
}

export function DemoBanner({ text = '화면 체험용 예시입니다. 실제 분석·추천이 아닙니다.' }: { text?: string }) {
  return (
    <div className="demo-banner">
      <span className="status-dot" />
      {text}
    </div>
  );
}

export function ErrorBox({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="error-box" role="alert">
      <strong>잠시 확인이 필요해요.</strong>
      <p>{message}</p>
      {retry && <button className="text-link" onClick={retry}>다시 시도하기 →</button>}
    </div>
  );
}
