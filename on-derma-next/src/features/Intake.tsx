'use client';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, Check, Hand, LoaderCircle, RotateCcw, ShieldCheck, Sparkles } from 'lucide-react';
import { api, emptyProfile, readStore, writeStore, storageKey, readSaved, readSavedBsti, type SavedBsti, type Mode } from '@/lib/api';
import type { Profile, Job } from '@/lib/types';
import { demoResult } from '@/lib/demo';
import { DemoBanner, ErrorBox } from '@/components/Shell';
import { FaceZoneMap, FACE_ZONES, type FaceZoneId } from '@/components/FaceZoneMap';
import { markDailyGuideUsed, openSubscriptionModal, useDailyQuota } from '@/components/SubscriptionModal';

const labels = ['피부 고민', '화장 불편함', '피부 타입', '메이크업 목적', '사용 도구', '제외 성분'];
const titles = [
  '신경 쓰이는 부위와 피부 고민은?',
  '어느 부위에서 화장이 가장 불편한가요?',
  '평소 느끼는 피부 타입은?',
  '어떤 자리에서 할 메이크업인가요?',
  '주로 어떤 도구로 바르시나요?',
  '피하고 싶은 성분이 있나요?',
];
const hints = [
  '얼굴 부위를 눌러 보거나 오른쪽 고민 칩을 모두 골라 주세요.',
  '불편한 얼굴 부위를 누르면 자주 겪는 증상을 클릭 한 번으로 담을 수 있어요.',
  '잘 모르겠으면 ‘모름’을 고르거나 4축 피부유형 테스트를 이용해 보세요.',
  '가장 가까운 상황 하나를 골라 주세요.',
  '평소 자주 쓰는 도구를 모두 골라 주세요.',
  '자주 피하는 성분을 눌러 고르거나 직접 입력해 주세요. 없으면 비워 두세요.',
];

const concerns = ['여드름', '민감성', '붉어짐', '색소침착', '모공', '주름', '탄력'];
const types = ['건성', '지성', '복합성', '중성', '모름'];
const purposes = [
  { name: '데일리', desc: '매일 부담 없이 깔끔하고 자연스럽게' },
  { name: '비즈니스/공식행사', desc: '오랜 시간 단정하고 무너짐 없이' },
  { name: '결혼식/약혼식', desc: '조명 아래서도 화사하고 매끈하게' },
  { name: '사진 촬영/프로필', desc: '카메라 앞에서 결점·모공 커버 중심' },
  { name: '면접', desc: '신뢰감을 주는 맑고 정돈된 피부톤' },
  { name: '무대/공연용', desc: '땀과 강한 조명에도 탄탄한 지속력' },
  { name: '이벤트/파티', desc: '생기 있는 윤기와 입체감 강조' },
  { name: '레저/스포츠', desc: '야외 활동·땀에도 가볍고 산뜻하게' },
];

const ZONE_CONCERNS: Record<FaceZoneId, string[]> = {
  forehead: ['여드름', '모공', '주름'],
  eyes: ['주름', '탄력', '색소침착'],
  nose: ['모공', '붉어짐', '여드름'],
  cheeks: ['붉어짐', '민감성', '색소침착', '모공', '탄력'],
  chin: ['여드름', '민감성', '색소침착'],
};

const CONCERN_ZONES: Record<string, FaceZoneId[]> = {
  여드름: ['forehead', 'nose', 'chin'],
  민감성: ['cheeks', 'chin'],
  붉어짐: ['cheeks', 'nose'],
  색소침착: ['cheeks', 'eyes', 'chin'],
  모공: ['nose', 'cheeks', 'forehead'],
  주름: ['eyes', 'forehead'],
  탄력: ['cheeks', 'eyes'],
};

const ZONE_DISCOMFORTS: Record<FaceZoneId, string[]> = {
  forehead: [
    '오후면 이마·T존 유분이 올라와 번들거려요.',
    '이마의 좁쌀이나 요철이 베이스를 바르면 더 부각돼요.',
    '시간이 지나면 톤이 칙칙해지는 다크닝이 와요.',
  ],
  eyes: [
    '눈가 잔주름에 파운데이션·컨실러가 끼어요.',
    '눈 밑이 건조해서 커버하면 갈라져 보여요.',
  ],
  nose: [
    '코 옆에 파운데이션이 뭉치고 끼어요.',
    '코 모공이 부각되고 유분 때문에 금방 지워져요.',
    '코 옆 붉은기가 잘 가려지지 않아요.',
  ],
  cheeks: [
    '오후가 되면 볼 화장이 하얗게 들떠요.',
    '두드릴수록 볼 각질이 일어나 밀착이 안 돼요.',
    '볼의 붉은기나 잡티가 얇게는 잘 안 가려져요.',
  ],
  chin: [
    '입가와 턱 주변이 건조해서 하얗게 각질이 떠요.',
    '턱 트러블 자국을 가리려다 화장이 두꺼워져요.',
  ],
};

const COMMON_EXCLUDED = ['향료', '에탄올', '실리콘 오일', '에센셜 오일', '파라벤', '페녹시에탄올'];

function row(p: Profile, savedBsti?: SavedBsti | null) {
  const bstiLabel = p.skin_type_assessment
    ? savedBsti?.result?.display_code
      ? ` · BSTI(${savedBsti.result.display_code}) 반영`
      : ' · BSTI 설문 반영'
    : '';
  return [
    p.concerns.join(', ') + (p.concerns.length > 1 ? ` · 우선: ${p.primary_concern}` : ''),
    p.makeup_discomfort,
    p.skin_type ? `${p.skin_type}${bstiLabel}` : '',
    p.makeup_purpose,
    p.tools.join(', '),
    p.excluded_ingredients.join(', ') || '제외 성분 없음',
  ];
}

function cleanList(text: string) {
  return [...new Set(text.split(/[,，]/).map(s => s.trim()).filter(Boolean))];
}

const EASE = [0.22, 1, 0.36, 1] as const;

export default function Intake() {
  const search = useSearchParams();
  const router = useRouter();
  const reduced = useReducedMotion();
  const mode: Mode = search.get('mode') === 'demo' ? 'demo' : 'live';
  const raw = Number(search.get('step') || 0);
  const step = Number.isInteger(raw) ? Math.min(6, Math.max(0, raw)) : 0;
  const editing = search.get('edit') === '1';

  const [profile, setProfile] = useState<Profile>(emptyProfile);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [restored, setRestored] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const [excludedText, setExcludedText] = useState('');
  const [savedBsti, setSavedBsti] = useState<SavedBsti | null>(null);
  const [activeZone0, setActiveZone0] = useState<FaceZoneId | null>(null);
  const [activeZone1, setActiveZone1] = useState<FaceZoneId>('cheeks');
  const prevStepRef = useRef(step);
  const dir = step >= prevStepRef.current ? 1 : -1;
  prevStepRef.current = step;
  const lock = useRef(false);
  const remaining = useDailyQuota();

  useEffect(() => {
    const bsti = mode === 'demo' ? null : readSavedBsti();
    setSavedBsti(bsti);
    const saved = readStore<Profile | null>(storageKey(mode, 'draft'), null);
    const base = saved
      ? { ...emptyProfile, ...saved, excluded_ingredients: cleanList((saved.excluded_ingredients || []).join(',')) }
      : emptyProfile;
    const next = !base.skin_type && bsti
      ? { ...base, skin_type: bsti.result.basic_skin_type || '모름', skin_type_assessment: bsti.submission }
      : base;
    setExcludedText(next.excluded_ingredients.join(', '));
    setProfile(next);
    setRestored(!!saved);
    setLoaded(true);
  }, [mode]);

  useEffect(() => {
    if (loaded) writeStore(storageKey(mode, 'draft'), profile);
  }, [profile, loaded, mode]);

  useEffect(() => {
    if (!loaded) return;
    if (step === 6) {
      const e = readStore<{ index: number; before: string } | null>(storageKey(mode, 'edit'), null);
      const b = e ? document.querySelector<HTMLButtonElement>(`[data-edit-row="${e.index}"]`) : null;
      if (b) {
        b.focus({ preventScroll: true });
        return;
      }
    }
    heading.current?.focus({ preventScroll: true });
  }, [step, loaded, mode]);

  useEffect(() => {
    document.title = `${step === 6 ? '답변 확인' : `${step + 1} / 6 · ${labels[step]}`} | ON.Derma`;
  }, [step]);

  const patch = (p: Partial<Profile>) => setProfile(old => ({ ...old, ...p }));

  const goto = (s: number, edit = false) => {
    setError('');
    setMissing(null);
    writeStore(storageKey(mode, 'edit'), edit ? { index: s, before: row(profile, savedBsti)[s] } : null);
    router.push(`/consultation?mode=${mode}&step=${s}${edit ? '&edit=1' : ''}`, { scroll: false });
  };

  const finishEdit = () => {
    setError('');
    const e = readStore<{ index: number; before: string } | null>(storageKey(mode, 'edit'), null);
    if (e && typeof window !== 'undefined' && window.history.length > 1) {
      router.back();
    } else router.replace(`/consultation?mode=${mode}&step=6`, { scroll: false });
  };

  const [missing, setMissing] = useState<number | null>(null);
  const missRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (missing !== null) missRef.current?.focus();
  }, [missing]);

  const valid = [
    !!profile.concerns.length && !!profile.primary_concern,
    !!profile.makeup_discomfort.trim(),
    !!profile.skin_type,
    !!profile.makeup_purpose,
    !!profile.tools.length,
    true,
  ];

  function toggle(name: string, key: 'concerns' | 'tools') {
    const list = profile[key].includes(name) ? profile[key].filter(c => c !== name) : [...profile[key], name];
    patch(
      key === 'concerns'
        ? { concerns: list, primary_concern: list.includes(profile.primary_concern) ? profile.primary_concern : list[0] || '' }
        : { tools: list },
    );
  }

  // 1단계: 선택된 고민들에 해당하는 얼굴 부위 하이라이트
  const step0Highlighted = useMemo(() => {
    const set = new Set<FaceZoneId>();
    for (const c of profile.concerns) {
      for (const z of CONCERN_ZONES[c] || []) set.add(z);
    }
    return [...set];
  }, [profile.concerns]);

  // 2단계: 입력된 불편 문장에 포함된 부위 하이라이트
  const step1Highlighted = useMemo(() => {
    const txt = profile.makeup_discomfort;
    const set = new Set<FaceZoneId>();
    if (/이마|T존|번들|다크닝/.test(txt)) set.add('forehead');
    if (/눈가|눈 밑/.test(txt)) set.add('eyes');
    if (/코/.test(txt)) set.add('nose');
    if (/볼|들떠|각질|붉은기/.test(txt)) set.add('cheeks');
    if (/턱|입가/.test(txt)) set.add('chin');
    return [...set];
  }, [profile.makeup_discomfort]);

  function toggleDiscomfortChip(sentence: string) {
    const cur = profile.makeup_discomfort.trim();
    if (cur.includes(sentence)) {
      const next = cur
        .replace(sentence, '')
        .replace(/\s{2,}/g, ' ')
        .trim();
      patch({ makeup_discomfort: next });
    } else {
      const next = cur ? `${cur} ${sentence}` : sentence;
      patch({ makeup_discomfort: next.slice(0, 1000) });
    }
  }

  function toggleExcludedChip(ing: string) {
    const current = profile.excluded_ingredients;
    const next = current.includes(ing) ? current.filter(x => x !== ing) : [...current, ing];
    setExcludedText(next.join(', '));
    patch({ excluded_ingredients: next });
  }

  async function generate() {
    if (lock.current) return;
    {
      const miss = valid.findIndex(v => !v);
      if (miss >= 0) {
        setMissing(miss);
        return;
      }
    }
    writeStore(storageKey(mode, 'edit'), null);
    lock.current = true;
    setBusy(true);
    setError('');
    try {
      const p = { ...profile, product_category: null, budget: null };
      if (mode === 'demo') {
        const id = `demo-${crypto.randomUUID()}`;
        writeStore(storageKey(mode, `result:${id}`), demoResult(p));
        markDailyGuideUsed();
        router.push(`/guide/${id}?mode=demo&from=intake`);
      } else {
        let id = readStore<string | null>(storageKey(mode, 'session'), null);
        if (id && readSaved().some(x => x.id === id && x.mode === 'live')) id = null;
        if (!id) {
          id = (await api<{ id: string }>('/sessions', 'POST')).id;
          writeStore(storageKey(mode, 'session'), id);
        }
        await api(`/sessions/${encodeURIComponent(id)}/profile`, 'PATCH', p);
        const job = await api<Job>(`/sessions/${encodeURIComponent(id)}/analyses`, 'POST');
        writeStore(storageKey(mode, `job:${id}`), job);
        markDailyGuideUsed();
        router.push(`/guide/${encodeURIComponent(id)}?mode=live&from=intake`);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  if (!loaded) return <div className="loading-state">문진을 준비하고 있어요.</div>;
  const editInfo = step === 6 ? readStore<{ index: number; before: string } | null>(storageKey(mode, 'edit'), null) : null;
  const recommendedConcerns = activeZone0 ? ZONE_CONCERNS[activeZone0] : [];

  return (
    <>
      {mode === 'demo' && <DemoBanner />}
      <div className={`container intake-page ${step <= 1 ? 'intake-wide' : ''}`}>
        <div className="flow-heading">
          <Link href="/" className="text-link"><ArrowLeft size={16} />홈으로</Link>
          <span className="mini-label">{step === 6 ? '답변 확인' : `${step + 1} / 6 · ${labels[step]}`}</span>
          <button
            className="text-link"
            disabled={busy}
            onClick={() => {
              if (window.confirm('입력한 답변을 지우고 다시 시작할까요?')) {
                const bsti = mode === 'demo' ? null : readSavedBsti();
                setProfile(
                  bsti
                    ? { ...emptyProfile, skin_type: bsti.result.basic_skin_type || '모름', skin_type_assessment: bsti.submission }
                    : { ...emptyProfile },
                );
                setExcludedText('');
                setRestored(false);
                writeStore(storageKey(mode, 'session'), null);
                goto(0);
              }
            }}
          >
            <RotateCcw size={14} />처음부터
          </button>
        </div>

        {/* 일일 무료 생성 횟수 안내 및 구독 팝업 열기 배지 */}
        <button type="button" className={`quota-banner ${remaining === 0 ? 'zero' : ''}`} onClick={openSubscriptionModal}>
          <span className="quota-left">
            <i className="quota-dot" aria-hidden="true" />
            {remaining > 0 ? (
              <>오늘 무료 생성 <b>1회 가능</b> (잔여 {remaining}/1회)</>
            ) : (
              <>오늘 잔여 무료 생성 <b>0회</b> (일일 1회 사용 완료)</>
            )}
          </span>
          <span className="quota-cta">
            <Sparkles size={13} />무제한 생성 월 1,900원 →
          </span>
        </button>

        {/* 클릭 이동 가능한 6단계 스텝 바 */}
        <div className="intake-step-pills" role="navigation" aria-label="문진 단계">
          {labels.map((lb, i) => (
            <button
              key={lb}
              type="button"
              className={i === step ? 'current' : valid[i] && i < step ? 'done' : ''}
              aria-current={i === step ? 'step' : undefined}
              onClick={() => goto(i, editing)}
            >
              <span>{i + 1}</span>{lb}
            </button>
          ))}
        </div>

        {restored && step === 0 && <p className="draft-note resume">이전 답변을 이어서 작성 중</p>}

        {step < 6 ? (
          <AnimatePresence mode="wait" initial={false} custom={dir}>
            <motion.div
              key={step}
              custom={dir}
              initial={reduced ? false : { opacity: 0, x: dir * 24 }}
              animate={{ opacity: 1, x: 0 }}
              exit={reduced ? undefined : { opacity: 0, x: -dir * 24 }}
              transition={{ duration: 0.25, ease: EASE }}
              className="intake-grid"
            >
              <aside className="question-side">
                <h1 ref={heading} tabIndex={-1}>{titles[step]}</h1>
                <p>{hints[step]}</p>
              </aside>

              <section className="answer-panel" aria-label={labels[step]}>
                {/* 1단계: 인터랙티브 2D 얼굴 맵 + 고민 선택 */}
                {step === 0 && (
                  <div className="intake-map-split">
                    <FaceZoneMap
                      activeZone={activeZone0}
                      highlightedZones={step0Highlighted}
                      onSelectZone={z => setActiveZone0(prev => (prev === z ? null : z))}
                      caption="얼굴 부위를 눌러 자주 생기는 고민을 확인해 보세요"
                    />
                    <div className="intake-map-right">
                      {activeZone0 && (
                        <div className="zone-spotlight">
                          <Sparkles size={14} />
                          <span>
                            <b>{FACE_ZONES.find(z => z.id === activeZone0)?.label}</b> 주요 고민:{' '}
                            {recommendedConcerns.join(' · ')}
                          </span>
                        </div>
                      )}
                      <fieldset className="chip-grid">
                        <legend className="sr-only">{titles[0]}</legend>
                        {concerns.map(c => {
                          const selected = profile.concerns.includes(c);
                          const suggested = recommendedConcerns.includes(c);
                          return (
                            <label
                              className={`chip-option ${selected ? 'selected' : ''} ${!selected && suggested ? 'suggested' : ''}`}
                              key={c}
                            >
                              <input
                                type="checkbox"
                                className="sr-only"
                                checked={selected}
                                onChange={() => toggle(c, 'concerns')}
                              />
                              <span className="box" aria-hidden="true">
                                {selected && <Check size={13} strokeWidth={3} />}
                              </span>
                              {c}
                            </label>
                          );
                        })}
                      </fieldset>

                      {profile.concerns.length > 1 && (
                        <div className="priority-pills">
                          <span className="field-label">가장 먼저 해결하고 싶은 1순위 고민 (클릭)</span>
                          <div className="chip-grid">
                            {profile.concerns.map(c => (
                              <button
                                key={c}
                                type="button"
                                className={`priority-pill ${profile.primary_concern === c ? 'active' : ''}`}
                                onClick={() => patch({ primary_concern: c })}
                              >
                                {profile.primary_concern === c && '★ '}
                                {c}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {/* 2단계: 인터랙티브 2D 얼굴 맵 + 부위별 들뜸·끼임 원클릭 문장 조합 */}
                {step === 1 && (
                  <div className="intake-map-split">
                    <FaceZoneMap
                      activeZone={activeZone1}
                      highlightedZones={step1Highlighted}
                      onSelectZone={setActiveZone1}
                      caption="불편한 얼굴 부위를 누르면 예시 증상이 바뀌어요"
                    />
                    <div className="intake-map-right">
                      <div className="zone-preset-box">
                        <span className="zone-preset-head">
                          <b>{FACE_ZONES.find(z => z.id === activeZone1)?.label}</b> 자주 겪는 메이크업 고민 (누르면 바로 입력돼요)
                        </span>
                        <div className="zone-preset-list">
                          {ZONE_DISCOMFORTS[activeZone1].map(sentence => {
                            const active = profile.makeup_discomfort.includes(sentence);
                            return (
                              <button
                                key={sentence}
                                type="button"
                                className={`preset-sentence ${active ? 'selected' : ''}`}
                                onClick={() => toggleDiscomfortChip(sentence)}
                              >
                                <span>{active ? '✓' : '+'}</span>
                                {sentence}
                              </button>
                            );
                          })}
                        </div>
                      </div>

                      <label className="field-label" htmlFor="discomfort">
                        내 화장 불편함 (직접 수정·추가 가능)
                        <textarea
                          id="discomfort"
                          maxLength={1000}
                          rows={4}
                          placeholder="위에서 부위별 증상을 눌러 담거나 자유롭게 적어 주세요."
                          value={profile.makeup_discomfort}
                          onChange={e => patch({ makeup_discomfort: e.target.value })}
                        />
                      </label>
                      <div className="field-top">
                        <span>부위 · 시간 · 원하는 표현을 함께 적어주시면 더 정확해요.</span>
                        <span>{profile.makeup_discomfort.length}/1000</span>
                      </div>
                    </div>
                  </div>
                )}

                {/* 3단계: 피부 타입 + 캐릭터 없는 깔끔한 BSTI 연동 */}
                {step === 2 && (
                  <>
                    <fieldset className="option-grid">
                      <legend className="sr-only">{titles[2]}</legend>
                      {types.map(t => (
                        <label key={t} className={`option-card ${profile.skin_type === t ? 'selected' : ''}`}>
                          <input
                            type="radio"
                            className="sr-only"
                            name="skin_type"
                            checked={profile.skin_type === t}
                            onChange={() => patch({ skin_type: t, skin_type_assessment: null })}
                          />
                          <span>
                            {t}
                            <small>
                              {(
                                {
                                  건성: '세안 후 쉽게 당겨요',
                                  지성: '유분이 쉽게 올라와요',
                                  복합성: 'T존은 유분, 볼은 건조해요',
                                  중성: '비교적 균형 잡혀 있어요',
                                  모름: '아직 잘 모르겠어요',
                                } as Record<string, string>
                              )[t]}
                            </small>
                          </span>
                          <span className="option-check" aria-hidden="true">{profile.skin_type === t && <Check size={14} />}</span>
                        </label>
                      ))}
                    </fieldset>
                    {savedBsti ? (
                      <div className={`bsti-saved-callout ${profile.skin_type_assessment ? 'active' : ''}`}>
                        <div>
                          <strong>
                            저장된 내 BSTI · {savedBsti.result.display_code}{' '}
                            {savedBsti.result.character?.name ? `(${savedBsti.result.character.name})` : ''}
                          </strong>
                          <p>
                            {profile.skin_type_assessment
                              ? `문진에 자동 반영되어 있어요 (${savedBsti.result.summary})`
                              : '클릭 한 번으로 저장된 4축 피부유형 결과를 문진에 바로 적용할 수 있어요.'}
                          </p>
                        </div>
                        <div className="bsti-saved-actions">
                          {!profile.skin_type_assessment && (
                            <button
                              type="button"
                              className="button small"
                              onClick={() => patch({ skin_type: savedBsti.result.basic_skin_type || '모름', skin_type_assessment: savedBsti.submission })}
                            >
                              내 BSTI 바로 적용
                            </button>
                          )}
                          <Link className="text-link" href={`/skin-type?mode=${mode}`}>
                            {profile.skin_type_assessment ? '결과 보기 / 재검사 →' : '다시 테스트 →'}
                          </Link>
                        </div>
                      </div>
                    ) : (
                      <Link className="inline-callout" href={`/skin-type?mode=${mode}`}>
                        <span>
                          내 피부 타입을 정확히 모르겠다면<strong>4축 피부유형 테스트 하기 →</strong>
                        </span>
                      </Link>
                    )}
                  </>
                )}

                {/* 4단계: 메이크업 목적 */}
                {step === 3 && (
                  <fieldset className="option-grid">
                    <legend className="sr-only">{titles[3]}</legend>
                    {purposes.map(item => (
                      <label className={`option-card ${profile.makeup_purpose === item.name ? 'selected' : ''}`} key={item.name}>
                        <input
                          type="radio"
                          className="sr-only"
                          name="purpose"
                          checked={profile.makeup_purpose === item.name}
                          onChange={() => patch({ makeup_purpose: item.name })}
                        />
                        <span>
                          {item.name}
                          <small>{item.desc}</small>
                        </span>
                        <span className="option-check" aria-hidden="true">{profile.makeup_purpose === item.name && <Check size={14} />}</span>
                      </label>
                    ))}
                  </fieldset>
                )}

                {/* 5단계: 실사 도구 프리뷰 카드 */}
                {step === 4 && (
                  <fieldset className="tool-card-grid">
                    <legend className="sr-only">{titles[4]}</legend>
                    {[
                      { name: '퍼프', desc: '톡톡 두드려 얇고 쫀쫀하게 밀착', img: '/assets/tools/puff.webp' },
                      { name: '브러시', desc: '결을 따라 매끈하고 섬세하게 표현', img: '/assets/tools/brush.webp' },
                      { name: '손', desc: '체온으로 자연스럽게 녹여 밀착', img: null },
                    ].map(tool => {
                      const on = profile.tools.includes(tool.name);
                      return (
                        <label key={tool.name} className={`tool-pick-card ${on ? 'selected' : ''}`}>
                          <input
                            type="checkbox"
                            className="sr-only"
                            checked={on}
                            onChange={() => toggle(tool.name, 'tools')}
                          />
                          <div className="tool-pick-thumb" aria-hidden="true">
                            {tool.img ? <img src={tool.img} alt="" /> : <Hand size={36} />}
                          </div>
                          <strong>{tool.name}</strong>
                          <small>{tool.desc}</small>
                          <span className="option-check" aria-hidden="true">{on && <Check size={14} />}</span>
                        </label>
                      );
                    })}
                  </fieldset>
                )}

                {/* 6단계: 자주 피하는 성분 원클릭 칩 + 직접 입력 */}
                {step === 5 && (
                  <>
                    <div className="excluded-quick">
                      <span className="mini-label">자주 제외하는 성분 빠른 선택</span>
                      <div className="chip-grid">
                        {COMMON_EXCLUDED.map(ing => {
                          const on = profile.excluded_ingredients.includes(ing);
                          return (
                            <button
                              key={ing}
                              type="button"
                              className={`chip-option ${on ? 'selected' : ''}`}
                              onClick={() => toggleExcludedChip(ing)}
                            >
                              <span className="box" aria-hidden="true">{on && <Check size={13} strokeWidth={3} />}</span>
                              {ing}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <label className="field-label" htmlFor="excluded" style={{ marginTop: 18 }}>
                      직접 성분명 입력 (쉼표로 구분)
                      <input
                        id="excluded"
                        value={excludedText}
                        maxLength={1000}
                        placeholder="예: 향료, 에탄올"
                        onChange={e => {
                          setExcludedText(e.target.value);
                          patch({ excluded_ingredients: cleanList(e.target.value) });
                        }}
                      />
                    </label>
                    {profile.excluded_ingredients.length > 0 && (
                      <p className="field-summary">
                        제외할 성분 {profile.excluded_ingredients.length}개 · {profile.excluded_ingredients.join(', ')}
                      </p>
                    )}
                    <p className="form-help">제품 구매 전에는 전성분과 알레르기 정보를 직접 한 번 더 확인해 주세요.</p>
                    <button
                      type="button"
                      className={`option-card wide ${profile.excluded_ingredients.length === 0 ? 'selected' : ''}`}
                      aria-pressed={profile.excluded_ingredients.length === 0}
                      onClick={() => {
                        setExcludedText('');
                        patch({ excluded_ingredients: [] });
                      }}
                    >
                      특별히 제외할 성분 없어요{' '}
                      <span className="option-check" aria-hidden="true">
                        {profile.excluded_ingredients.length === 0 && <Check size={14} />}
                      </span>
                    </button>
                  </>
                )}

                <div className="intake-actions">
                  <button
                    className="text-link"
                    disabled={busy}
                    onClick={() => (editing ? finishEdit() : step === 0 ? router.push('/') : goto(step - 1))}
                  >
                    <ArrowLeft size={16} />
                    {editing ? '답변 확인으로' : '이전'}
                  </button>
                  <button
                    className="button"
                    disabled={!valid[step]}
                    onClick={() => {
                      if (editing) finishEdit();
                      else goto(step + 1);
                    }}
                  >
                    {editing ? '수정 완료' : step === 5 ? '답변 확인' : '다음'}
                    <ArrowRight size={17} />
                  </button>
                </div>
              </section>
            </motion.div>
          </AnimatePresence>
        ) : (
          <section className="review-page">
            <h1 ref={heading} tabIndex={-1}>답변을 확인해 주세요</h1>
            <p>제품 제형과 예산은 가이드를 받은 뒤에 고를 수 있어요.</p>
            {missing !== null && (
              <div className="error-box" role="alert" tabIndex={-1} ref={missRef}>
                <strong>{labels[missing]} 답변이 비어 있어요.</strong>
                <button className="text-link" onClick={() => goto(missing, true)}>
                  {labels[missing]} {missing === 1 || missing === 5 ? '입력하기' : '선택하기'} →
                </button>
              </div>
            )}
            <dl className="review-list">
              {row(profile, savedBsti).map((value, i) => {
                const e = editInfo;
                const changed = e && e.index === i && e.before !== value;
                return (
                  <div key={labels[i]}>
                    <dt>
                      {labels[i]}
                      {changed && <span className="changed">변경됨</span>}
                    </dt>
                    <dd>{value || '아직 답변하지 않았어요'}</dd>
                    <button className="text-link" data-edit-row={i} disabled={busy} onClick={() => goto(i, true)} aria-label={`${labels[i]} 수정`}>
                      수정
                    </button>
                  </div>
                );
              })}
            </dl>
            <div className="review-bottom">
              <p><ShieldCheck size={17} />의학적 진단이 아닌 뷰티 참고 가이드예요.</p>
              <button className="button" disabled={busy} onClick={() => void generate()}>
                {busy ? <><LoaderCircle className="spin" size={18} />가이드 요청 중</> : <>가이드 만들기 <ArrowRight size={17} /></>}
              </button>
            </div>
          </section>
        )}

        {error && <ErrorBox message={error} retry={step === 6 ? () => void generate() : undefined} />}
        {mode === 'live' && (
          <p className="mode-hint">
            실제 API 연결 모드입니다. 백엔드가 없다면 <Link href="/consultation?mode=demo">데모로 체험하기 →</Link>
          </p>
        )}
      </div>
    </>
  );
}
