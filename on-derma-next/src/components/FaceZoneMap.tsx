'use client';

export type FaceZoneId = 'forehead' | 'eyes' | 'nose' | 'cheeks' | 'chin';

export const FACE_ZONES: { id: FaceZoneId; label: string; pin: [number, number] }[] = [
  { id: 'forehead', label: '이마 · T존', pin: [506, 228] },
  { id: 'eyes', label: '눈가', pin: [356, 416] },
  { id: 'nose', label: '코 · 코 옆', pin: [504, 486] },
  { id: 'cheeks', label: '양 볼', pin: [642, 514] },
  { id: 'chin', label: '턱 · 입가', pin: [504, 676] },
];

type Props = {
  activeZone: FaceZoneId | null;
  highlightedZones: FaceZoneId[];
  onSelectZone: (zone: FaceZoneId) => void;
  caption?: string;
};

export function FaceZoneMap({ activeZone, highlightedZones, onSelectZone, caption }: Props) {
  const isLit = (z: FaceZoneId) => highlightedZones.includes(z);
  const isAct = (z: FaceZoneId) => activeZone === z;
  const cls = (z: FaceZoneId) =>
    `fzm-zone ${isAct(z) ? 'active' : ''} ${isLit(z) ? 'lit' : ''}`;

  const activeMeta = FACE_ZONES.find(z => z.id === activeZone);

  return (
    <div className="fzm-card">
      <div className="fzm-photo-frame">
        <svg
          viewBox="172 44 680 736"
          className="fzm-svg"
          role="group"
          aria-label="가상 인물 얼굴 부위 선택 맵"
        >
          {/* 홈 체험 카드와 동일한 실사 스튜디오 모델 베이스 */}
          <image
            href="/assets/face-4.png"
            x="0"
            y="0"
            width="1024"
            height="1024"
            preserveAspectRatio="xMidYMid slice"
          />

          {/* 1. 이마 · T존 */}
          <g
            className={cls('forehead')}
            onClick={() => onSelectZone('forehead')}
            role="button"
            tabIndex={0}
            aria-label="이마 및 T존 부위 선택"
            aria-pressed={isAct('forehead') || isLit('forehead')}
            onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelectZone('forehead'); } }}
          >
            <path d="M360 268 C366 196 424 164 506 164 C588 164 646 196 652 268 C614 286 562 294 506 294 C450 294 398 286 360 268 Z" />
            <circle cx="506" cy="228" r="13" className="fzm-ring" />
            <circle cx="506" cy="228" r="6" className="fzm-dot" />
          </g>

          {/* 2. 눈가 (눈동자는 가리지 않도록 눈 밑·눈꼬리 초승달 영역) */}
          <g
            className={cls('eyes')}
            onClick={() => onSelectZone('eyes')}
            role="button"
            tabIndex={0}
            aria-label="눈가 부위 선택"
            aria-pressed={isAct('eyes') || isLit('eyes')}
            onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelectZone('eyes'); } }}
          >
            <path d="M318 392 C336 408 378 414 434 406 C432 430 398 442 358 438 C330 434 314 414 318 392 Z" />
            <path d="M686 392 C668 408 626 414 570 406 C572 430 606 442 646 438 C674 434 690 414 686 392 Z" />
            <circle cx="356" cy="420" r="12" className="fzm-ring" />
            <circle cx="356" cy="420" r="5.5" className="fzm-dot" />
            <circle cx="648" cy="420" r="12" className="fzm-ring" />
            <circle cx="648" cy="420" r="5.5" className="fzm-dot" />
          </g>

          {/* 3. 코 · 코 옆 */}
          <g
            className={cls('nose')}
            onClick={() => onSelectZone('nose')}
            role="button"
            tabIndex={0}
            aria-label="코 및 코 옆 부위 선택"
            aria-pressed={isAct('nose') || isLit('nose')}
            onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelectZone('nose'); } }}
          >
            <path d="M480 368 L528 368 L560 492 C564 522 540 540 504 540 C468 540 444 522 448 492 Z" />
            <circle cx="504" cy="486" r="13" className="fzm-ring" />
            <circle cx="504" cy="486" r="6" className="fzm-dot" />
          </g>

          {/* 4. 양 볼 */}
          <g
            className={cls('cheeks')}
            onClick={() => onSelectZone('cheeks')}
            role="button"
            tabIndex={0}
            aria-label="양 볼 부위 선택"
            aria-pressed={isAct('cheeks') || isLit('cheeks')}
            onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelectZone('cheeks'); } }}
          >
            <ellipse cx="366" cy="516" rx="64" ry="56" transform="rotate(-8 366 516)" />
            <ellipse cx="640" cy="516" rx="64" ry="56" transform="rotate(8 640 516)" />
            <circle cx="362" cy="516" r="13" className="fzm-ring" />
            <circle cx="362" cy="516" r="6" className="fzm-dot" />
            <circle cx="644" cy="516" r="13" className="fzm-ring" />
            <circle cx="644" cy="516" r="6" className="fzm-dot" />
          </g>

          {/* 5. 턱 · 입가 */}
          <g
            className={cls('chin')}
            onClick={() => onSelectZone('chin')}
            role="button"
            tabIndex={0}
            aria-label="턱 및 입가 부위 선택"
            aria-pressed={isAct('chin') || isLit('chin')}
            onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onSelectZone('chin'); } }}
          >
            <path d="M416 654 C446 644 474 644 504 644 C534 644 562 644 592 654 C584 700 548 724 504 724 C460 724 424 700 416 654 Z" />
            <circle cx="504" cy="684" r="13" className="fzm-ring" />
            <circle cx="504" cy="684" r="6" className="fzm-dot" />
          </g>
        </svg>

        {activeMeta && (
          <span className="fzm-active-tag" aria-hidden="true">
            {activeMeta.label} 선택됨
          </span>
        )}
      </div>

      <div className="fzm-pills" role="group" aria-label="부위 빠른 선택">
        {FACE_ZONES.map(z => (
          <button
            key={z.id}
            type="button"
            className={`fzm-pill ${isAct(z.id) ? 'active' : ''} ${isLit(z.id) ? 'lit' : ''}`}
            onClick={() => onSelectZone(z.id)}
          >
            {z.label}
          </button>
        ))}
      </div>
      {caption && <p className="fzm-caption">{caption}</p>}
      <small className="fzm-ai-sub">AI 생성 가상 인물 예시</small>
    </div>
  );
}
