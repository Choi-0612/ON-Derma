import json

from ai.local_model import memory_error
from ai.pipeline import Pipeline
from backend.db import make_database


def test_memory_retry_reduces_context_before_switching_model(tmp_path, profile, guide_data):
    class Model:
        calls, fallbacks = 0, 0
        last_metrics = {}
        def generate(self, messages, max_tokens=1200, seed=42):
            self.calls += 1
            context = json.loads(messages[1]['content'].split('\n', 1)[1])
            if self.calls == 1:
                assert len(context['references']['makeup']) == 2
                raise MemoryError()
            assert max_tokens == 768 and len(context['references']['makeup']) == 1
            if self.calls == 2:
                raise RuntimeError('Metal::malloc: failed to allocate buffer')
            return json.dumps(guide_data)
        def use_fallback(self):
            self.fallbacks += 1
    class Retriever:
        def search(self, profile):
            return {kind: [{'record_id': f'{kind}:test' + (str(index) if index else ''), 'dataset': kind, 'question': '시험 질문', 'answer': '베이스를 퍼프로 소량 두드려 얇게 바릅니다. 판테놀은 보습과 피부 장벽 관리에 고려합니다.', 'sources': [], 'quality_status': 'reviewed'} for index in range(3)] for kind in ('makeup', 'skincare')}
    pipeline = Pipeline.__new__(Pipeline)
    pipeline.factory = make_database(tmp_path / 'memory.sqlite')
    pipeline.model, pipeline.retriever = Model(), Retriever()
    result = pipeline.run(profile)
    assert pipeline.model.calls == 3 and pipeline.model.fallbacks == 1
    assert result['guide']['makeup_steps']
    assert not memory_error(RuntimeError('잘못된 입력 형식'))
