import type { Result } from '@/lib/types';

function providerLabel(provider: string) {
  if (provider === 'agy_cli') return 'Antigravity CLI (agy) 로컬 보완';
  if (provider === 'gemini_cli') return 'Gemini CLI 로컬 보완';
  if (provider.endsWith('_cli')) return '로컬 CLI 가이드 보완';
  return '구글 검색 보완';
}

export function WebSupplement({ supplement }: { supplement: Result['external_supplement'] }) {
  if (!supplement || ['disabled', 'not_needed'].includes(supplement.status)) return null;
  const available = supplement.status === 'available';
  const merged = Boolean(supplement.merged_into_guide);
  const label = providerLabel(supplement.provider);
  return <section className="web-supplement" aria-label="외부 및 CLI 보완 자료">
    <span className="report-kicker">{label}</span>
    <h2>{available ? (merged ? '부족한 성분·메이크업 가이드를 보완해 반영했어요' : '부족한 근거를 추가로 찾아봤어요') : '추가 근거를 확인하지 못했어요'}</h2>
    <p>{available
      ? merged
        ? `로컬 모델 가이드에서 부족했던 항목(${[supplement.merged_ingredients?.length ? `추천 성분: ${supplement.merged_ingredients.join(', ')}` : '', supplement.merged_makeup_count ? `바르는 순서 ${supplement.merged_makeup_count}단계` : ''].filter(Boolean).join(' · ') || '추가 근거'})을 보완해 가이드 본문과 제품 전성분 대조에 반영했어요. 아래 연구 대상과 시험 제형 한계를 함께 확인해 주세요.`
        : '아래는 검색으로 수집한 검토 전 자료예요. 연구 대상과 시험 제형을 확인해 주세요. 기존 추천 성분과 제품 후보에는 자동으로 반영하지 않아요.'
      : supplement.status === 'insufficient'
        ? '보완 결과에서 출처가 연결된 직접 근거를 확보하지 못했어요. 현재 가이드는 기존 자료를 기준으로 작성했어요.'
        : '보완 작업을 완료하지 못했어요. 현재 가이드는 기존 자료를 기준으로 작성했어요. 잠시 후 문진에서 가이드를 다시 생성할 수 있어요.'}</p>
    <details className="evidence"><summary>보완이 필요한 항목</summary><ul>{supplement.gaps.map(gap => <li key={gap}>{gap}</li>)}</ul></details>
    {supplement.findings.map((finding, index) => <article className="web-finding" key={`${finding.topic}-${index}`}>
      <span className="report-kicker">{merged ? '가이드 반영 보완 자료 · 검토 전' : '추가 수집 자료 · 검토 전'}</span>
      <h3>{finding.ingredient ? `${finding.ingredient} · ` : ''}{finding.topic}</h3>
      <p>{finding.summary}</p>
      <dl><dt>연구 대상</dt><dd>{finding.study_population}</dd><dt>시험 제형</dt><dd>{finding.studied_formulation}</dd></dl>
      <ul>{finding.limitations.map((limitation, i) => <li key={i}>{limitation}</li>)}</ul>
      <div className="web-sources">{finding.sources.filter(source => /^https:\/\//i.test(source.url)).map(source => <a key={source.url} href={source.url} target="_blank" rel="noreferrer">{source.title} ↗</a>)}</div>
    </article>)}
    {supplement.makeup_steps && supplement.makeup_steps.length > 0 && <details className="evidence"><summary>CLI로 보완된 메이크업 단계 ({supplement.makeup_steps.length})</summary><ul>{supplement.makeup_steps.map((step, i) => <li key={`${step.title}-${i}`}><strong>{step.title}</strong> · {step.method}</li>)}</ul></details>}
    {supplement.unanswered.length > 0 && <details className="evidence"><summary>아직 확인하지 못한 내용</summary><ul>{supplement.unanswered.map((item, i) => <li key={i}>{item}</li>)}</ul></details>}
    {supplement.search_suggestions.map((html, i) => <iframe key={i} title={`Google 검색 제안 ${i + 1}`} className="google-search-suggestions" srcDoc={html} sandbox="allow-popups allow-popups-to-escape-sandbox" referrerPolicy="no-referrer" />)}
  </section>;
}
