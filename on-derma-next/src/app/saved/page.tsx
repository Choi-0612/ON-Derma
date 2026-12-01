'use client';
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useDismiss } from '@/components/Popover';
import { MoreHorizontal } from 'lucide-react';
import { readSaved, downloadGuide, readSavedBsti, SAVE_LIMIT, type SavedGuide, type SavedBsti } from '@/lib/api';

export default function Saved() {
  const [items, setItems] = useState<SavedGuide[]>([]);
  const [ready, setReady] = useState(false);
  const [savedBsti, setSavedBsti] = useState<SavedBsti | null>(null);
  const [error, setError] = useState('');
  const [menu, setMenu] = useState<string | null>(null);
  const [status, setStatus] = useState('');
  const menuRoot = useRef<HTMLDivElement>(null);
  const menuBtn = useRef<HTMLButtonElement>(null);
  const closeMenu = useCallback(() => setMenu(null), []);
  useDismiss(menu !== null, closeMenu, menuRoot, menuBtn);

  useEffect(() => {
    const sync = (e: StorageEvent) => {
      if (e.key === 'on-derma-next:v1:saved') setItems(readSaved());
      if (e.key === 'on-derma-next:v1:bsti') setSavedBsti(readSavedBsti());
    };
    window.addEventListener('storage', sync);
    return () => window.removeEventListener('storage', sync);
  }, []);

  useEffect(() => {
    setItems(readSaved());
    setSavedBsti(readSavedBsti());
    setReady(true);
  }, []);

  function remove(item: SavedGuide) {
    setMenu(null);
    if (!confirm('이 브라우저에서 저장한 가이드를 삭제할까요?')) return;
    try {
      const next = readSaved().filter(i => !(i.id === item.id && i.mode === item.mode));
      localStorage.setItem('on-derma-next:v1:saved', JSON.stringify(next));
      setItems(next);
      setStatus('가이드를 삭제했어요.');
    } catch {
      setError('저장 공간에 접근하지 못했어요.');
    }
  }

  const shown = items.filter(i => i.mode === 'live');

  return (
    <div className="container saved-page">
      <h1>나의 가이드</h1>
      <p className="saved-sub">이 브라우저에만 저장돼요. 다른 기기와는 동기화되지 않아요.</p>

      {ready && savedBsti?.result && (
        <div className="saved-bsti-card">
          {savedBsti.result.character?.image ? (
            <img
              src={`/assets/skin-types/${savedBsti.result.character.image.replace(/[^a-zA-Z0-9._-]/g, '')}`}
              alt={savedBsti.result.character.name || '내 피부유형 캐릭터'}
              width={56}
              height={56}
            />
          ) : (
            <div className="saved-bsti-code" aria-hidden="true">{savedBsti.result.display_code}</div>
          )}
          <div className="saved-bsti-info">
            <div>
              <span className="bsti-badge">{savedBsti.result.display_code}</span>
              <strong>{savedBsti.result.character?.name || '저장된 내 피부유형'}</strong>
              <small>{new Date(savedBsti.date).toLocaleDateString('ko-KR')} 저장</small>
            </div>
            <p>{savedBsti.result.summary}</p>
          </div>
          <Link className="text-link" href="/skin-type">상세 해설 / 재검사 →</Link>
        </div>
      )}

      <p className="saved-count">{ready ? `${shown.length} / ${SAVE_LIMIT}개 저장됨` : ''}</p>
      <p className="saved-status" role="status">{status}</p>
      {error && <p role="alert">{error}</p>}

      {!ready ? (
        <p className="saved-empty">불러오는 중이에요.</p>
      ) : shown.length ? (
        <ul className="saved-list">
          {shown.map(item => {
            const key = `${item.id}-${item.mode}`;
            return (
              <li key={key}>
                <Link
                  className="saved-main"
                  href={`/guide/${encodeURIComponent(item.id)}?mode=live&from=saved${item.view?.tab && item.view.tab !== 'makeup' ? `&tab=${item.view.tab}` : ''}`}
                >
                  <time>{new Date(item.date).toLocaleDateString('ko-KR')}</time>
                  <strong>{[item.result.profile.primary_concern, item.result.profile.makeup_purpose].filter(Boolean).join(' · ')}</strong>
                  <p>{item.result.guide.profile_summary}</p>
                </Link>
                <div className="saved-more" ref={menu === key ? menuRoot : undefined}>
                  <button
                    ref={menu === key ? menuBtn : undefined}
                    className="icon-button"
                    aria-label={`${[item.result.profile.primary_concern, item.result.profile.makeup_purpose].filter(Boolean).join(' · ') || '가이드'} 더보기`}
                    aria-expanded={menu === key}
                    onClick={() => setMenu(menu === key ? null : key)}
                  >
                    <MoreHorizontal size={20} />
                  </button>
                  {menu === key && (
                    <div className="saved-menu">
                      {(() => {
                        const sel = (item.view?.selection || []).filter(x => item.result.products.some(p => p.id === x));
                        return (
                          <button onClick={() => { downloadGuide(item.result, sel); setMenu(null); }}>
                            가이드 다운로드{sel.length > 0 && <small>비교 제품 {sel.length}개 포함</small>}
                          </button>
                        );
                      })()}
                      <button onClick={() => remove(item)}>삭제</button>
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="saved-empty">
          <h2>아직 저장한 가이드가 없어요</h2>
          <p>가이드를 만든 뒤 저장하면 다시 볼 수 있어요.</p>
          <Link className="hm-link" href="/consultation">첫 가이드 만들기 →</Link>
        </div>
      )}
    </div>
  );
}
