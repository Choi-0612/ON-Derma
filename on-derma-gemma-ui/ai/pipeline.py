from ai.generate import generate_guide
from ai.recommend import product_recommendations
from ai.local_model import memory_error
from ai.ingredients import skincare_source_text
from ai.web_supplement import merge_supplement_into_guide


class Pipeline:
    cache_version = 'hybrid-v9'

    def __init__(self, factory):
        from ai.local_model import LocalModel
        from ai.retrieval import Retriever
        from ai.web_supplement import WebSupplement
        from backend.config import settings

        self.factory = factory
        self.retriever = Retriever(factory)
        self.model = LocalModel()
        self.web_supplement = WebSupplement(settings)

    def _generate_local_guide(self, profile, refs, progress, seed=42):
        try:
            return generate_guide(self.model, profile, refs, seed=seed)
        except (MemoryError, RuntimeError) as exc:
            if not memory_error(exc):
                raise
            refs_trimmed = {k: v[:1] for k, v in refs.items()}
            original = self.model.generate
            try:
                self.model.generate = lambda messages, **kwargs: original(messages, max_tokens=768, **kwargs)
                try:
                    return generate_guide(self.model, profile, refs_trimmed, seed=seed)
                except (MemoryError, RuntimeError) as retry_error:
                    if not memory_error(retry_error):
                        raise
                    progress('메모리 사용을 줄이기 위해 작은 로컬 모델로 전환하고 있어요')
                    self.model.use_fallback()
                    return generate_guide(self.model, profile, refs_trimmed, seed=seed)
            finally:
                self.model.generate = original

    def run(self, profile, progress=lambda _: None, seed=42):
        progress("관련 메이크업·스킨케어 자료를 찾고 있어요")
        refs = self.retriever.search(profile)
        evidence = [
            {
                "record_id": r["record_id"],
                "dataset": r["dataset"],
                "question": r["question"],
                "answer": skincare_source_text(r) if r['dataset'] == 'skincare' else r['answer'],
                "sources": r["sources"],
                "quality_status": r["quality_status"],
            }
            for v in refs.values()
            for r in v
        ]
        progress("로컬 모델이 가이드를 작성하고 있어요")
        web_supplement = getattr(self, 'web_supplement', None)
        try:
            guide = self._generate_local_guide(profile, refs, progress, seed=seed)
        except ValueError:
            if not (web_supplement and getattr(web_supplement, 'enabled', False)):
                raise
            guide, supplement, extra_evidence = web_supplement.fallback_guide(profile, refs, progress)
            evidence.extend(extra_evidence)
        else:
            supplement = web_supplement.run(profile, guide, refs, progress) if web_supplement else None
            guide = merge_supplement_into_guide(profile, guide, supplement, evidence)
        progress("가이드를 마무리하고 있어요" if profile.product_category is None else "전성분과 예산·제외 조건을 대조하고 있어요")
        return {
            "profile": profile.model_dump(),
            "guide": guide.model_dump(),
            **product_recommendations(self.factory, profile, guide.ingredient_candidates),
            "pipeline_version": self.cache_version,
            "external_supplement": supplement,
            "evidence": evidence,
            "metrics": self.model.last_metrics,
        }
