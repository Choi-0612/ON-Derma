'use client';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowRight, ArrowLeft, Check, ChevronDown, ChevronUp, LoaderCircle, RotateCcw } from 'lucide-react';
import { api, emptyProfile, readStore, writeStore, storageKey, readSavedBsti, saveBsti, type Mode } from '@/lib/api';
import { DemoBanner, ErrorBox } from '@/components/Shell';
import type { Profile, SkinTypeQuestionnaire, SkinTypeResult, SkinTypeSubmission } from '@/lib/types';

export const BSTI_AXES_INFO = [
  {
    id: 'OD',
    short: '유수분',
    title: '1축 · 유수분 밸런스 (D vs O)',
    left: { code: 'D', short: '건성', name: 'Dry · 건성', desc: '피지 분비가 적고 수분이 쉽게 날아가 당김·각질이 생기기 쉬운 피부' },
    right: { code: 'O', short: '지성', name: 'Oily · 지성', desc: '피지 분비가 활발해 번들거림과 유분 다크닝 관리가 중요한 피부' },
  },
  {
    id: 'SR',
    short: '민감도',
    title: '2축 · 피부 민감도 (R vs S)',
    left: { code: 'R', short: '저항성', name: 'Resistant · 저항성', desc: '피부 장벽이 비교적 튼튼해 외부 자극이나 새 제품에 안정적인 피부' },
    right: { code: 'S', short: '민감성', name: 'Sensitive · 민감성', desc: '온도 변화·마찰·성분 자극에 쉽게 붉어지거나 트러블이 올라오는 피부' },
  },
  {
    id: 'PN',
    short: '색소',
    title: '3축 · 색소침착 경향 (N vs P)',
    left: { code: 'N', short: '비색소', name: 'Non-pigmented · 비색소성', desc: '멜라닌 색소 침착이 적고 피부 톤이 비교적 균일하게 유지되는 피부' },
    right: { code: 'P', short: '색소성', name: 'Pigmented · 색소성', desc: '자외선이나 트러블 후 갈색 자국·잡티가 남기 쉬운 피부' },
  },
  {
    id: 'WT',
    short: '탄력',
    title: '4축 · 탄력·광노화 경향 (T vs W)',
    left: { code: 'T', short: '탄탄함', name: 'Tight · 탄력 경향', desc: '광노화 요인이 적고 피부결·탄력이 비교적 탄탄하게 유지되는 피부' },
    right: { code: 'W', short: '광노화', name: 'Wrinkled · 주름 경향', desc: '자외선 노출·건조·생활 습관에 의해 잔주름·탄력 케어가 필요한 피부' },
  },
];

export const BSTI_CHARACTERS: Record<string, { image: string; name: string }> = {
  DRNT: { image: 'cozy_soft_dog.png', name: '보송포근 가나디' },
  DRNW: { image: 'moisture_otter.png', name: '보습차곡 수달' },
  DSNT: { image: 'calm_down_cat.png', name: '진정포근 냥이' },
  DSNW: { image: 'gentle_koala.png', name: '토닥보호 코알라' },
  DRPT: { image: 'ingredient_explorer_squirrel.png', name: '맑음도토리 다람쥐' },
  DRPW: { image: 'sun_guard_hedgehog.png', name: '빛지킴 고슴도치' },
  DSPT: { image: 'barrier_guard_bear.png', name: '포근방패 곰' },
  DSPW: { image: 'barrier_panda.png', name: '든든보호 판다' },
  ORNT: { image: 'dewy_serum_bunny.png', name: '산뜻촉촉 토끼' },
  ORNW: { image: 'fresh_penguin.png', name: '차곡산뜻 펭귄' },
  OSNT: { image: 'passionate_hamster.png', name: '토닥토닥 햄찌' },
  OSNW: { image: 'comfort_lamb.png', name: '편안보호 양' },
  ORPT: { image: 'routine_swan.png', name: '맑은빛 백조' },
  ORPW: { image: 'sunny_deer.png', name: '빛지킴 사슴' },
  OSPT: { image: 'quick_fix_fox.png', name: '살금진정 여우' },
  OSPW: { image: 'careful_raccoon.png', name: '조심조심 라쿤' },
};

export const BSTI_TYPE_DETAILS: Record<string, { tagline: string; traits: string; skincare: string; makeup: string }> = {
  DRNT: { tagline: '장벽은 튼튼하지만 수분 충전이 필요한 보송 피부', traits: '트러블이나 색소 고민은 적지만 세안 후 수분이 빠르게 날아가 오후에 건조함이 느껴질 수 있어요.', skincare: '세라마이드·판테놀·스쿠알란 등 보습막 형성 성분으로 수분 증발을 막아주세요.', makeup: '기초 보습 후 1~2분 흡수시킨 뒤 촉촉한 제형을 퍼프로 얇게 밀착시키면 들뜸 없이 깔끔해요.' },
  DRNW: { tagline: '수분과 탄력 영양을 차곡차곡 채워야 하는 피부', traits: '피부 자극이나 잡티는 적은 편이지만 건조함과 광노화 요인으로 잔주름이 생기기 쉬워요.', skincare: '히알루론산·펩타이드·항산화 보습 크림과 데일리 자외선 차단을 꾸준히 챙겨주세요.', makeup: '매트한 파운데이션보다 보습감 있는 베이스를 얇게 펴 바르고 눈가·팔자 부위는 소량만 두드려 주세요.' },
  DSNT: { tagline: '수분이 부족하고 작은 자극에도 쉽게 붉어지는 섬세한 피부', traits: '잡티나 주름 고민은 적지만 건조함과 함께 온도 변화·마찰에 피부가 쉽게 예민해져요.', skincare: '향료·고농도 알코올을 피하고 판테놀·마데카소사이드·베타글루칸 중심의 저자극 진정 보습이 좋아요.', makeup: '브러시 마찰보다 촉촉한 퍼프로 가볍게 두드려 밀착시키고, 붉은기는 그린 코렉터로 얇게 보정하세요.' },
  DSNW: { tagline: '진정 보습과 장벽·탄력 보호가 동시에 필요한 피부', traits: '건조하고 예민해 장벽이 쉽게 무너지며, 자외선과 건조로 인한 탄력 저하에 주의해야 해요.', skincare: '세라마이드·판테놀 장벽 크림과 무기자차 중심의 순한 자외선 차단으로 피부를 보호해 주세요.', makeup: '스킨케어를 충분히 흡수시킨 뒤 수분감 있는 쿠션·파운데이션을 마찰 없이 얇게 레이어링하세요.' },
  DRPT: { tagline: '자극엔 강하지만 건조함과 잡티 관리가 중요한 피부', traits: '피부 장벽은 튼튼한 편이지만 건조함과 함께 자외선 노출 시 기미·잡티가 남기 쉬워요.', skincare: '나이아신아마이드·비타민C 유도체 등 미백 기능성 성분과 충분한 보습제를 함께 사용해 주세요.', makeup: '자외선 차단제를 꼼꼼히 바른 뒤 촉촉한 베이스를 올리고, 잡티는 컨실러로 국소 부위만 콕 찍어 커버하세요.' },
  DRPW: { tagline: '보습·미백·자외선 차단의 3중 케어가 핵심인 피부', traits: '피부는 튼튼하지만 건조함과 색소침착, 광노화 경향이 함께 나타나 자외선 방어가 가장 중요해요.', skincare: '항산화 성분(비타민C·페룰릭애씨드)과 보습 크림, 사계절 자외선 차단 루틴을 유지해 주세요.', makeup: '전체적으로 두껍게 가리기보다 수분 광채 베이스로 톤을 정돈하고 잡티 부위만 컨실러로 커버하세요.' },
  DSPT: { tagline: '예민함과 건조, 색소 자국을 순하게 다독여야 하는 피부', traits: '건조하고 민감해 붉은기나 트러블이 생기기 쉽고, 가라앉은 자리에 갈색 자국이 남기 쉬워요.', skincare: '고자극 미백 제품 대신 나이아신아마이드·알부틴·병풀추출물 등 순한 진정·브라이트닝 성분을 추천해요.', makeup: '두꺼운 커버는 들뜸을 유발하므로 수분 프라이머 후 얇은 베이스 + 포인트 컨실러 조합이 가장 안전해요.' },
  DSPW: { tagline: '세심한 장벽 보호와 저자극 안티에이징이 필요한 피부', traits: '건조·민감·색소·탄력 네 가지 요소를 모두 순하고 자극 없이 케어해야 하는 타입이에요.', skincare: '세라마이드·판테놀로 장벽을 먼저 세우고, 펩타이드·나이아신아마이드와 순한 선크림을 매일 발라주세요.', makeup: '수분 앰플·크림으로 속건조를 잡은 뒤 촉촉한 제형을 퍼프로 가볍게 두드려 얇은 윤광 표현을 해보세요.' },
  ORNT: { tagline: '유분만 조절하면 가장 건강하고 안정적인 밸런스 피부', traits: '피부 장벽이 튼튼하고 색소·주름 고민도 적으며, T존 유분기와 번들거림만 깔끔하게 잡아주면 돼요.', skincare: '무거운 크림 대신 수분 세럼·산뜻한 젤 로션으로 유수분 균형만 가볍게 맞춰주세요.', makeup: '세미매트 파운데이션이나 쿠션을 얇게 밀착시키고 유분이 올라오는 T존·코 옆만 파우더로 가볍게 쓸어주세요.' },
  ORNW: { tagline: '피지는 넉넉하지만 속탄력과 광노화 케어가 필요한 피부', traits: '유분기가 있어 건조함은 덜 느끼지만, 자외선·생활 습관에 의한 탄력 저하 관리가 필요해요.', skincare: '가벼운 수분 제형에 펩타이드·레티놀(저녁) 등 탄력 성분을 더하고 산뜻한 선크림을 매일 발라주세요.', makeup: '모공·잔주름에 끼이지 않도록 프라이머를 소량 사용하고 세미매트 베이스를 얇게 펴 발라주세요.' },
  OSNT: { tagline: '유분과 수분 부족·민감함이 공존하는 수부지 진정 피부', traits: '겉은 번들거리지만 피부가 쉽게 붉어지거나 뾰루지가 올라올 수 있어 유분 과다와 자극을 함께 피해야 해요.', skincare: '티트리·약모밀(어성초)·판테놀·히알루론산 등 오일프리 진정 수분 케어가 잘 맞아요.', makeup: '유분기가 많은 기초는 줄이고 산뜻한 수분 베이스 후 밀착력 있는 쿠션을 퍼프로 얇게 두드려 주세요.' },
  OSNW: { tagline: '산뜻한 진정 케어와 자외선·탄력 관리가 필요한 피부', traits: '유분기와 민감성 트러블 경향이 있으면서 광노화 요인에도 노출되어 순한 항산화 케어가 중요해요.', skincare: '논코메도제닉(모공을 막지 않는) 진정 수분제와 가벼운 무기자차·펩타이드 세럼을 추천해요.', makeup: '두꺼운 파운데이션은 모공 끼임과 무너짐을 유발하니 얇은 세미매트 베이스로 피부결을 정돈하세요.' },
  ORPT: { tagline: '유분 조절과 투명한 피부 톤 케어가 포인트인 피부', traits: '장벽은 튼튼하지만 피지 분비가 활발하고 자외선·트러블 후 색소 자국이 남기 쉬운 편이에요.', skincare: '나이아신아마이드(피지 조절+미백)·비타민C 세럼과 산뜻한 선크림이 특히 잘 맞는 타입이에요.', makeup: '다크닝이 오기 쉬우므로 유분 프라이머 후 반 톤 화사하고 보송한 베이스를 얇게 밀착시켜 주세요.' },
  ORPW: { tagline: '피지 케어와 자외선 차단·항산화 루틴이 핵심인 피부', traits: '유분기와 함께 잡티·광노화 경향이 있어 야외 활동 시 자외선 차단이 무엇보다 중요해요.', skincare: '산뜻한 항산화 세럼(나이아신아마이드·비타민C)과 끈적임 없는 선크림을 매일 꼼꼼히 발라주세요.', makeup: '유분을 잡아주는 베이스로 다크닝을 예방하고, 잡티는 픽싱력 있는 컨실러로 얇게 터치해 주세요.' },
  OSPT: { tagline: '트러블 진정과 흔적 케어를 동시에 챙겨야 하는 피부', traits: '피지와 민감성 뾰루지가 올라오기 쉽고, 트러블이 지나간 자리에 갈색 흔적이 남기 쉬운 타입이에요.', skincare: '어성초·병풀·판테놀로 진정시키고 나이아신아마이드·아젤라익애씨드 등으로 흔적을 순하게 케어하세요.', makeup: '트러블 부위에 자극이 가지 않도록 깨끗한 퍼프를 쓰고, 붉은기·자국은 얇은 레이어링으로 커버하세요.' },
  OSPW: { tagline: '유분·진정·흔적·탄력을 세심하게 밸런싱해야 하는 피부', traits: '유분기와 민감도, 색소 자국과 광노화 요인이 함께 있어 가볍고 순한 기능성 루틴이 필요해요.', skincare: '무거운 오일 성분을 피하고 판테놀·나이아신아마이드·펩타이드 위주의 산뜻한 루틴과 선케어를 권장해요.', makeup: '기초 단계를 가볍게 줄여 밀림을 방지하고, 세미매트 베이스를 얇게 밀착시킨 뒤 T존만 파우더 처리하세요.' },
};

const demoQuestions: { axis: string; text: string; options: string[]; scores: number[] }[] = [
  { axis: 'OD', text: '세안 후 아무것도 바르지 않았을 때 피부 느낌은 어떤가요?', options: ['많이 당기고 건조해요', '살짝 당기는 편이에요', '대체로 편안해요', '당김 없이 유분기가 돌아요'], scores: [1, 2, 3, 4] },
  { axis: 'OD', text: '오후 시간대 얼굴의 유분·번들거림은 어느 정도인가요?', options: ['거의 없고 푸석해요', '코 주변만 살짝 돌아요', '이마·코에 뚜렷해요', '얼굴 전체에 번들거려요'], scores: [1, 2, 3, 4] },
  { axis: 'OD', text: '평소 기초 보습 후 볼 부위의 속건조는 어떤가요?', options: ['자주 당기고 각질이 떠요', '가끔 건조해요', '대체로 촉촉하고 편해요', '건조함보다 유분이 신경 쓰여요'], scores: [1, 2, 3, 4] },
  { axis: 'OD', text: '이마·T존에 기름기가 느껴지는 빈도는 어떤가요?', options: ['전혀 없어요', '가끔 있어요', '자주 있어요', '항상 있어요'], scores: [1, 2, 3, 4] },
  { axis: 'SR', text: '새 화장품을 썼을 때 따갑거나 가려운 반응이 있나요?', options: ['거의 없어요', '드물게 있어요', '종종 있어요', '자주 있어서 조심해요'], scores: [1, 2, 3, 4] },
  { axis: 'SR', text: '온도 변화나 마찰에 얼굴이 쉽게 붉어지나요?', options: ['변화가 거의 없어요', '잠깐 붉어졌다 가라앉아요', '쉽게 붉어지고 오래가요', '자주 화끈거리고 붉어져요'], scores: [1, 2, 3, 4] },
  { axis: 'SR', text: '환절기나 스트레스 시 피부 트러블이 올라오나요?', options: ['거의 없어요', '한두 번 가볍게 지나가요', '종종 올라와요', '반복적으로 예민해져요'], scores: [1, 2, 3, 4] },
  { axis: 'SR', text: '향료나 알코올 성분에 피부가 민감하게 반응하나요?', options: ['전혀 없어요', '가끔 그래요', '자주 그래요', '매우 민감해요'], scores: [1, 2, 3, 4] },
  { axis: 'PN', text: '뾰루지가 가라앉은 자리에 갈색 자국이 남는 편인가요?', options: ['거의 남지 않아요', '옅게 남았다 빨리 사라져요', '자주 남고 몇 주간 가요', '진하게 오래 남아요'], scores: [1, 2, 3, 4] },
  { axis: 'PN', text: '햇빛에 노출된 뒤 기미나 잡티가 쉽게 생기나요?', options: ['거의 없어요', '드물게 옅게 생겨요', '종종 눈에 띄어요', '쉽게 진해지고 늘어나요'], scores: [1, 2, 3, 4] },
  { axis: 'PN', text: '볼이나 광대 주변의 색소 얼룩이 신경 쓰이나요?', options: ['없어요', '아주 옅게 있어요', '조금 눈에 띄어요', '뚜렷하게 고민이에요'], scores: [1, 2, 3, 4] },
  { axis: 'PN', text: '작은 상처나 자극 후 어두운 흔적이 얼마나 가나요?', options: ['남지 않아요', '일주일 내외예요', '몇 주 이상 가요', '몇 달 이상 지속돼요'], scores: [1, 2, 3, 4] },
  { axis: 'WT', text: '최근 야외 활동이나 자외선 노출 빈도는 어떤가요?', options: ['차단제를 매일 꼼꼼히 발라요', '대체로 챙겨 바르는 편이에요', '종종 무방비로 노출돼요', '자외선 노출이 잦고 길어요'], scores: [1, 2, 3, 4] },
  { axis: 'WT', text: '웃거나 찡그린 뒤 눈가·입가 잔선 고민이 있나요?', options: ['거의 없어요', '가까이 보면 살짝 있어요', '종종 신경 쓰여요', '뚜렷하게 고민이에요'], scores: [1, 2, 3, 4] },
  { axis: 'WT', text: '건조한 실내 환경이나 수면 부족이 잦은 편인가요?', options: ['규칙적이고 촉촉해요', '가끔 건조해요', '종종 푸석해져요', '자주 건조하고 피로해요'], scores: [1, 2, 3, 4] },
  { axis: 'WT', text: '평소 과일·채소 등 항산화 식습관은 어떤가요?', options: ['매 끼니 잘 챙겨요', '하루 한 번 챙겨요', '가끔 먹어요', '거의 챙기지 못해요'], scores: [1, 2, 3, 4] },
];

function demoQuestionnaire(): SkinTypeQuestionnaire {
  return {
    version: 'demo-preview-only',
    source_url: '',
    axes: [
      { id: 'OD', name: '유분·건조', low: 'D', high: 'O', labels: ['건조 경향', '유분 경향'] },
      { id: 'SR', name: '피부 반응', low: 'R', high: 'S', labels: ['자극 반응이 적은 경향', '민감 반응 경향'] },
      { id: 'PN', name: '색소침착', low: 'N', high: 'P', labels: ['색소 자국이 적은 경향', '색소침착 경향'] },
      { id: 'WT', name: '주름·광노화', low: 'T', high: 'W', labels: ['주름·노화 요인이 적은 경향', '주름·노화 요인이 있는 경향'] },
    ],
    questions: demoQuestions.map((item, i) => ({
      id: `demo-${i}`,
      axis: item.axis,
      text: item.text,
      help: '자체 작성한 화면 체험용 질문입니다. 실제 피부유형을 판정하지 않습니다.',
      options: item.options,
      scores: item.scores,
      source: { url: '', part: 0, item: i + 1 },
    })),
    notice: '',
  };
}

const EASE = [0.22, 1, 0.36, 1] as const;

export default function SkinTest() {
  const params = useSearchParams();
  const router = useRouter();
  const reduced = useReducedMotion();
  const mode: Mode = params.get('mode') === 'demo' ? 'demo' : 'live';
  const [q, setQ] = useState<SkinTypeQuestionnaire | null>(null);
  const [answers, setAnswers] = useState<Record<string, number | null>>({});
  const [index, setIndex] = useState(-1);
  const [dir, setDir] = useState(1);
  const [result, setResult] = useState<SkinTypeResult | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const [bstiOpen, setBstiOpen] = useState(true);
  const [savedDate, setSavedDate] = useState<string | null>(null);
  const [resume, setResume] = useState<{ index: number; count: number } | null>(null);
  const [changedNote, setChangedNote] = useState(false);
  const autoTimer = useRef<number | null>(null);

  const progressKey = storageKey(mode, 'skin-progress');

  useEffect(() => () => { if (autoTimer.current) window.clearTimeout(autoTimer.current); }, []);

  useEffect(() => {
    if (mode === 'demo') return;
    const saved = readSavedBsti();
    if (saved?.result) {
      setResult(saved.result);
      setAnswers(saved.submission.answers || {});
      setSavedDate(saved.date);
      setDone(true);
    }
  }, [mode]);

  useEffect(() => {
    if (!q) return;
    const p = readStore<{ version: string; answers: Record<string, number | null>; index: number } | null>(progressKey, null);
    if (!p) return;
    if (p.version !== q.version) {
      writeStore(progressKey, null);
      setChangedNote(true);
      return;
    }
    setAnswers(p.answers);
    if (p.index >= 0) setResume({ index: p.index, count: Object.keys(p.answers).length });
  }, [q, progressKey]);

  useEffect(() => {
    if (q && index >= 0 && !done) writeStore(progressKey, { version: q.version, answers, index });
  }, [q, answers, index, done, progressKey]);

  useEffect(() => {
    if (done) writeStore(progressKey, null);
  }, [done, progressKey]);

  function restart() {
    if (autoTimer.current) window.clearTimeout(autoTimer.current);
    writeStore(progressKey, null);
    setAnswers({});
    setResume(null);
    setDone(false);
    setSavedDate(null);
    setDir(1);
    setIndex(0);
  }

  const qHead = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (index > 0) qHead.current?.focus({ preventScroll: true });
  }, [index]);

  useEffect(() => {
    const c = new AbortController();
    if (mode === 'demo') {
      setQ(demoQuestionnaire());
      return;
    }
    api<SkinTypeQuestionnaire>('/skin-type/questions', 'GET', undefined, c.signal)
      .then(setQ)
      .catch(e => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [mode, retry]);

  // 실시간 4축 밸런스 계산 (백엔드 assess 와 동일한 1~4 평균, 중립 2.5 기준)
  const liveAxes = useMemo(() => {
    return BSTI_AXES_INFO.map(info => {
      const qs = q?.questions.filter(item => item.axis === info.id) || [];
      const known: number[] = [];
      let answeredAny = 0;
      for (const item of qs) {
        if (Object.hasOwn(answers, item.id)) {
          answeredAny++;
          const ans = answers[item.id];
          if (ans !== null && ans !== undefined) {
            const sc = item.scores[ans - 1];
            if (typeof sc === 'number') known.push(sc);
          }
        }
      }
      const mean = known.length ? known.reduce((a, b) => a + b, 0) / known.length : 2.5;
      // 1.0 → 0%(왼쪽 low), 2.5 → 50%(중립), 4.0 → 100%(오른쪽 high)
      const pct = Math.max(4, Math.min(96, ((mean - 1) / 3) * 100));
      const letter = known.length === 0 ? '·' : mean < 2.5 ? info.left.code : mean > 2.5 ? info.right.code : '·';
      const lean = known.length === 0 ? '응답 전' : mean < 2.45 ? info.left.short : mean > 2.55 ? info.right.short : '균형';
      return { ...info, mean, pct, letter, lean, answeredCount: answeredAny, totalCount: qs.length || 4 };
    });
  }, [q, answers]);

  function goQuestion(nextIdx: number) {
    if (!q || nextIdx < -1 || nextIdx >= q.questions.length) return;
    if (autoTimer.current) window.clearTimeout(autoTimer.current);
    setDir(nextIdx >= index ? 1 : -1);
    setIndex(nextIdx);
  }

  function selectAnswer(qIdx: number, qId: string, val: number | null) {
    if (!q || busy) return;
    if (autoTimer.current) window.clearTimeout(autoTimer.current);
    setAnswers(prev => ({ ...prev, [qId]: val }));

    // 마지막 문항 전까지는 현재 문항(qIdx) 기준으로 정확히 qIdx + 1 로만 이동 (연타 시 건너뜀 방지)
    if (qIdx < q.questions.length - 1) {
      const nextIdx = qIdx + 1;
      autoTimer.current = window.setTimeout(() => {
        setDir(1);
        setIndex(nextIdx);
      }, reduced ? 60 : 250);
    }
  }

  async function next() {
    if (!q) return;
    if (index < q.questions.length - 1) {
      goQuestion(index + 1);
      return;
    }
    const missingIdx = q.questions.findIndex(item => !Object.hasOwn(answers, item.id));
    if (missingIdx >= 0) {
      setError(`${missingIdx + 1}번 문항에 아직 답하지 않아 해당 문항으로 이동했어요.`);
      goQuestion(missingIdx);
      return;
    }
    setError('');
    if (mode === 'demo') {
      // 데모에서도 실시간 계산된 4축 경향 미리보기 제공
      const demoAxes = liveAxes.map(ax => {
        const letter = ax.answeredCount >= 3 && ax.mean !== 2.5 ? (ax.mean > 2.5 ? ax.right.code : ax.left.code) : null;
        return {
          id: ax.id,
          name: ax.short,
          low: ax.left.code,
          high: ax.right.code,
          labels: [`${ax.left.short} 경향`, `${ax.right.short} 경향`],
          letter,
          label: letter ? (letter === ax.right.code ? `${ax.right.short} 경향` : `${ax.left.short} 경향`) : '판정 보류',
          answered: ax.answeredCount,
          mean: Number(ax.mean.toFixed(2)),
          status: (ax.answeredCount < 3 ? 'insufficient' : Math.abs(ax.mean - 2.5) <= 0.5 ? 'borderline' : 'directional') as 'insufficient' | 'borderline' | 'directional',
          explanation: '화면 체험용 예시 응답 경향입니다.',
        };
      });
      const demoCode = demoAxes.map(a => a.letter || '?').join('');
      const resolved = demoAxes.every(a => a.letter);
      const demoChar = resolved && BSTI_CHARACTERS[demoCode]
        ? { ...BSTI_CHARACTERS[demoCode], background: '#eff6ff', accent: '#2563eb' }
        : null;
      setResult({
        version: q.version,
        legacy: false,
        code: resolved ? demoCode : null,
        display_code: demoCode,
        summary: demoAxes.map(a => a.label).join(' · '),
        basic_skin_type: demoAxes[0].letter === 'O' ? '지성' : demoAxes[0].letter === 'D' ? '건성' : '모름',
        notice: '화면 체험용 예시 결과입니다.',
        character: demoChar,
        axes: demoAxes,
      });
      setDone(true);
      return;
    }
    setBusy(true);
    setError('');
    try {
      const res = await api<SkinTypeResult>('/skin-type/assess', 'POST', { version: q.version, answers });
      const now = new Date().toISOString();
      setResult(res);
      setSavedDate(now);
      saveBsti({ result: res, submission: { version: res.version, answers }, date: now });
      const p = readStore<Profile>(storageKey(mode, 'draft'), emptyProfile);
      writeStore(storageKey(mode, 'draft'), {
        ...p,
        skin_type: res.basic_skin_type || '모름',
        skin_type_assessment: { version: res.version, answers },
      });
      setDone(true);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function apply() {
    if (result) {
      const ver = result.version || q?.version || 'baumann-selected-16-v2';
      const p = readStore<Profile>(storageKey(mode, 'draft'), emptyProfile);
      const submission: SkinTypeSubmission = { version: ver, answers };
      writeStore(storageKey(mode, 'draft'), {
        ...p,
        skin_type: result.basic_skin_type || '모름',
        skin_type_assessment: submission,
      });
    }
    router.push(`/consultation?mode=${mode}&step=2`);
  }

  const question = q?.questions[index];
  const code = result?.code || result?.display_code || '';
  const detail = code ? BSTI_TYPE_DETAILS[code] : undefined;
  const activeLetters = new Set((result?.display_code || '').split(''));
  const totalQ = q?.questions.length || 16;
  const answeredTotal = q ? q.questions.filter(item => Object.hasOwn(answers, item.id)).length : 0;

  return (
    <>
      {mode === 'demo' && <DemoBanner text="화면 체험용 설문입니다. 실제 의학적 피부유형을 판정하지 않습니다." />}
      <div className={`container skin-page ${index >= 0 && !done ? 'skin-page-compact' : ''}`}>
        {index >= 0 && !done ? null : (
          <Link className="text-link" href={`/consultation?mode=${mode}&step=2`}>
            <ArrowLeft size={16} />문진으로 돌아가기
          </Link>
        )}

        {index < 0 && !done ? (
          <div className="skin-intro">
            <div className="bsti-intro-axes" aria-hidden="true">
              {BSTI_AXES_INFO.map(ax => (
                <div key={ax.id} className="bsti-intro-pill">
                  <b>{ax.left.code}</b>
                  <span>{ax.short}</span>
                  <b>{ax.right.code}</b>
                </div>
              ))}
            </div>
            <h1>4축 밸런스 피부유형 테스트</h1>
            <p>
              16개 질문에 답할 때마다 유수분·민감도·색소·탄력 4가지 밸런스 축이 실시간으로 움직여요.
              <br />
              결과는 평소 피부 경향 참고용이며 의료 진단이 아니에요.
            </p>
            {changedNote && <p className="resume-note">질문이 변경되어 새로 시작해요.</p>}
            {resume ? (
              <>
                <p className="resume-note">이어서 답할 수 있어요 · {resume.index + 1} / {q?.questions.length}</p>
                <button className="button" onClick={() => { setIndex(resume.index); setResume(null); }}>
                  이어서 답하기 <ArrowRight size={17} />
                </button>
                <button className="text-link" onClick={restart}>처음부터</button>
              </>
            ) : (
              <button className="button" disabled={!q} onClick={() => setIndex(0)}>
                {mode === 'demo' ? '인터랙티브 설문 시작' : '설문 시작하기'} <ArrowRight size={17} />
              </button>
            )}
            {!q && !error && <p>서버에서 설문을 불러오고 있어요.</p>}
            {error && <ErrorBox message={error} retry={() => setRetry(n => n + 1)} />}
            {mode !== 'demo' && <Link className="text-link" href="/skin-type?mode=demo">서버 없이 화면 체험하기 →</Link>}
          </div>
        ) : done ? (
          <div className="skin-result">
            <div className="skin-code-row">
              {result?.display_code && <span className="skin-code">{result.display_code}</span>}
              {savedDate && <span className="bsti-saved-pill">자동 저장됨 · {new Date(savedDate).toLocaleDateString('ko-KR')}</span>}
              {mode === 'demo' && <span className="skin-code">체험 예시 결과</span>}
            </div>

            {result?.character?.image ? (
              <img
                src={`/assets/skin-types/${result.character.image.replace(/[^a-zA-Z0-9._-]/g, '')}`}
                alt={result.character.name || '피부유형 캐릭터'}
                width={180}
                height={180}
              />
            ) : (
              <div className="bsti-hero-code" aria-label={`피부유형 코드 ${result?.display_code || ''}`}>
                {(result?.display_code || '????').split('').map((ch, i) => (
                  <div key={i} className="bsti-code-tile">
                    <strong>{ch}</strong>
                    <span>{BSTI_AXES_INFO[i]?.short}</span>
                  </div>
                ))}
              </div>
            )}

            <h1 className="skin-title">
              {result?.character?.name || detail?.tagline || (mode === 'demo' ? '4축 피부 밸런스 체험 결과' : '답변 경향을 확인해 주세요')}
            </h1>
            <p>{detail?.tagline ? `${detail.tagline} · ${result?.summary || ''}` : result?.summary}</p>

            {/* 4축 양방향 밸런스 스펙트럼 요약 */}
            <div className="bsti-result-bars">
              {BSTI_AXES_INFO.map((info, idx) => {
                const ax = result?.axes.find(a => a.id === info.id);
                const mean = ax?.mean ?? liveAxes[idx].mean;
                const pct = Math.max(5, Math.min(95, ((mean - 1) / 3) * 100));
                const leftOn = ax?.letter === info.left.code;
                const rightOn = ax?.letter === info.right.code;
                return (
                  <div key={info.id} className="bsti-spectrum-card">
                    <div className="bsti-spec-head">
                      <span className={leftOn ? 'on' : ''}><b>{info.left.code}</b> {info.left.short}</span>
                      <small>{info.short}</small>
                      <span className={rightOn ? 'on' : ''}>{info.right.short} <b>{info.right.code}</b></span>
                    </div>
                    <div className="bsti-spec-track">
                      <i className="bsti-spec-mid" />
                      <motion.span
                        className="bsti-spec-thumb"
                        initial={false}
                        animate={{ left: `${pct}%` }}
                        transition={{ type: 'spring', stiffness: 260, damping: 24 }}
                      />
                    </div>
                    <p className="bsti-spec-note">{ax?.label} · {ax?.answered ?? 4}/4문항 반영</p>
                  </div>
                );
              })}
            </div>

            <div className="bsti-guide-box">
              <button type="button" className="bsti-toggle" aria-expanded={bstiOpen} onClick={() => setBstiOpen(v => !v)}>
                <span>
                  <strong>{result?.display_code ? `${result.display_code} 맞춤 스킨케어·메이크업 해설` : 'BSTI 4가지 피부 축 해설'}</strong>
                  <small>4가지 피부 축 조합으로 내 피부 성향과 베이스 밀착 팁을 확인해요</small>
                </span>
                <span className="bsti-toggle-action">
                  {bstiOpen ? <>접기 <ChevronUp size={16} /></> : <>펼쳐보기 <ChevronDown size={16} /></>}
                </span>
              </button>
              {bstiOpen && (
                <div className="bsti-panel">
                  {detail && (
                    <div className="bsti-my-type">
                      <div className="bsti-my-head">
                        <span className="bsti-badge">{code}</span>
                        <strong>{result?.character?.name ? `${result.character.name} · ${detail.tagline}` : detail.tagline}</strong>
                      </div>
                      <p className="bsti-my-traits">{detail.traits}</p>
                      <div className="bsti-tips-grid">
                        <div><span>추천 스킨케어</span><p>{detail.skincare}</p></div>
                        <div><span>베이스 메이크업 팁</span><p>{detail.makeup}</p></div>
                      </div>
                    </div>
                  )}
                  <div className="bsti-axes-explain">
                    <h3>BSTI 4가지 축 알파벳 가이드</h3>
                    <p>바우만 피부유형(BSTI)은 피부를 4가지 기준으로 나누어 총 16가지 유형으로 분류해요. 파란색으로 표시된 알파벳이 나의 경향이에요.</p>
                    <div className="bsti-dichotomy-list">
                      {BSTI_AXES_INFO.map(ax => (
                        <div key={ax.id} className="bsti-dichotomy-row">
                          <span className="bsti-axis-title">{ax.title}</span>
                          <div className="bsti-pair">
                            <div className={`bsti-letter-card ${activeLetters.has(ax.left.code) ? 'active' : ''}`}>
                              <b>{ax.left.code}</b>
                              <div><strong>{ax.left.name}</strong><p>{ax.left.desc}</p></div>
                            </div>
                            <div className={`bsti-letter-card ${activeLetters.has(ax.right.code) ? 'active' : ''}`}>
                              <b>{ax.right.code}</b>
                              <div><strong>{ax.right.name}</strong><p>{ax.right.desc}</p></div>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>

            <div className="skin-actions">
              <button className="button" onClick={apply}>
                {mode === 'demo' ? '메이크업 문진으로 이동' : '결과를 문진에 반영'}<ArrowRight size={16} />
              </button>
              <button className="text-link" onClick={() => { setDone(false); setIndex(0); }}>내 답변 수정</button>
              <button className="text-link" onClick={restart}><RotateCcw size={15} />다시 설문하기</button>
            </div>
          </div>
        ) : question ? (
          <div className="skin-question">
            <div className="field-top">
              <Link className="text-link" href={`/consultation?mode=${mode}&step=2`}>
                <ArrowLeft size={15} />문진으로 돌아가기
              </Link>
              <span><b>{index + 1} / {totalQ}</b> · 응답 {answeredTotal}개 완료</span>
            </div>

            {/* 클릭해서 원하는 문항으로 바로 이동 가능한 16단계 도트 네비게이션 */}
            <div className="bsti-step-dots" role="navigation" aria-label="문항 바로가기">
              {q?.questions.map((item, qi) => {
                const answered = Object.hasOwn(answers, item.id);
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-label={`${qi + 1}번 문항`}
                    aria-current={qi === index ? 'step' : undefined}
                    className={qi === index ? 'current' : answered ? 'answered' : ''}
                    onClick={() => goQuestion(qi)}
                  />
                );
              })}
            </div>

            {/* 실시간 반응형 4축 밸런스 대시보드 */}
            <div className="bsti-live-board" aria-label="실시간 피부 4축 밸런스">
              {liveAxes.map(ax => {
                const isCurrent = ax.id === question.axis;
                return (
                  <div key={ax.id} className={`bsti-live-axis ${isCurrent ? 'current' : ''}`}>
                    <div className="bsti-live-labels">
                      <span className={ax.letter === ax.left.code ? 'active' : ''}>{ax.left.code} {ax.left.short}</span>
                      <strong>{ax.short}</strong>
                      <span className={ax.letter === ax.right.code ? 'active' : ''}>{ax.right.short} {ax.right.code}</span>
                    </div>
                    <div className="bsti-live-track">
                      <i className="bsti-live-center" />
                      <motion.div
                        className="bsti-live-fill"
                        initial={false}
                        animate={{
                          left: `${Math.min(50, ax.pct)}%`,
                          width: `${Math.abs(ax.pct - 50)}%`,
                        }}
                        transition={{ type: 'spring', stiffness: 320, damping: 26 }}
                      />
                      <motion.span
                        className={`bsti-live-dot ${ax.answeredCount > 0 ? 'lit' : ''}`}
                        initial={false}
                        animate={{ left: `${ax.pct}%` }}
                        transition={{ type: 'spring', stiffness: 320, damping: 26 }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            {/* 부드럽게 슬라이드 전환되는 문항 카드 */}
            <div className="bsti-q-stage">
              <AnimatePresence mode="popLayout" initial={false} custom={dir}>
                <motion.div
                  key={question.id}
                  custom={dir}
                  initial={reduced ? false : { opacity: 0, x: dir * 24 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={reduced ? undefined : { opacity: 0, x: -dir * 24 }}
                  transition={{ duration: 0.2, ease: EASE }}
                >
                  <span className="bsti-q-badge">
                    {BSTI_AXES_INFO.find(a => a.id === question.axis)?.title}
                  </span>
                  <h1 tabIndex={-1} ref={qHead}>{question.text}</h1>
                  {mode !== 'demo' && question.help && <p className="skin-help">{question.help}</p>}

                  <fieldset className="skin-options">
                    <legend className="sr-only">{question.text}</legend>
                    {[
                      ...question.options.map((label, i) => ({ label, value: (i + 1) as number | null, level: i + 1 })),
                      ...(!question.scores.includes(null) ? [{ label: '잘 모르겠어요', value: null, level: 0 }] : []),
                    ].map((o, i) => {
                      const on = Object.hasOwn(answers, question.id) && answers[question.id] === o.value;
                      return (
                        <label
                          key={i}
                          className={`option-card bsti-option ${on ? 'selected' : ''}`}
                          onClick={() => {
                            if (on && index < totalQ - 1) selectAnswer(index, question.id, o.value);
                          }}
                        >
                          <input
                            type="radio"
                            className="sr-only"
                            name={`q-${question.id}`}
                            checked={on}
                            onChange={() => selectAnswer(index, question.id, o.value)}
                          />
                          <span className="bsti-opt-text">
                            {o.level > 0 && <i className="bsti-opt-num">{o.level}</i>}
                            {o.label}
                          </span>
                          <span className="option-check" aria-hidden="true">{on && <Check size={14} />}</span>
                        </label>
                      );
                    })}
                  </fieldset>
                </motion.div>
              </AnimatePresence>
            </div>

            <div className="intake-actions">
              <button className="text-link" onClick={() => goQuestion(index - 1)} disabled={busy}>
                <ArrowLeft size={16} />이전
              </button>
              <button
                className="button"
                disabled={busy || !Object.hasOwn(answers, question.id)}
                onClick={() => void next()}
              >
                {busy ? (
                  <LoaderCircle className="spin" size={17} />
                ) : (
                  <>
                    {index === totalQ - 1 ? '결과 확인하기' : '다음 문항'}
                    <ArrowRight size={17} />
                  </>
                )}
              </button>
            </div>
            {error && <ErrorBox message={error} />}
          </div>
        ) : null}
      </div>
    </>
  );
}
