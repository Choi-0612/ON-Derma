// 메이크업 가이드 단계를 피부 단면 3D 위에 쌓이는 "층"으로 연결하는 규칙입니다.
// three.js 를 불러오지 않는 순수 로직이라 서버·클라이언트 어디서든 가볍게 씁니다.
export type Stage = 'prep' | 'base' | 'spot' | 'set';

export const STAGES: Stage[] = ['prep', 'base', 'spot', 'set'];

export const STAGE_META: Record<Stage, { label: string; color: string; layer: string }> = {
  prep: { label: '보습·준비', color: '#3b82f6', layer: '보습막' },
  base: { label: '베이스', color: '#d99a6c', layer: '베이스 막' },
  spot: { label: '부분 보정', color: '#f59e0b', layer: '부분 보정' },
  set: { label: '마무리·고정', color: '#8b5cf6', layer: '파우더 막' },
};

// 앞의 규칙이 먼저 이깁니다. "필요한 부위만 마무리"는 부분 보정, "파우더로 마무리"는 마무리로 분류됩니다.
const RULES: [Stage, RegExp][] = [
  ['spot', /컨실러|커버|부분|국소|잡티|다크서클|필요한 부위|코 옆|코옆|붉은 부위/],
  ['set', /파우더|세팅|고정|픽서|픽싱|마무리|수정 화장|미스트|지속/],
  ['base', /베이스|파운데이션|쿠션|프라이머|톤업|비비|BB|CC|퍼프|스펀지|브러시/i],
  ['prep', /보습|수분|세안|토너|스킨케어|크림|선크림|자외선|준비|진정|흡수/],
];

function match(text: string): Stage | null {
  for (const [stage, re] of RULES) if (re.test(text)) return stage;
  return null;
}

export function classifyStep(step: { title: string; method: string }, index: number, total: number): Stage {
  const byTitle = match(step.title);
  if (byTitle) return byTitle;
  const byMethod = match(step.method);
  if (byMethod) return byMethod;
  if (index === 0) return 'prep';
  if (index === total - 1) return 'set';
  return 'base';
}

/** 0..index 단계까지 쌓인 층(중복 없이, 바르는 순서 유지) */
export function stagesUpTo(stages: Stage[], index: number): Stage[] {
  const seen = new Set<Stage>();
  for (const s of stages.slice(0, index + 1)) seen.add(s);
  return STAGES.filter(s => seen.has(s));
}
