import json
import time

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.schemas import Profile


@pytest.fixture
def profile():
    return Profile(concerns=["붉어짐"], primary_concern="붉어짐", makeup_discomfort="화장이 들떠요", skin_type="복합성", makeup_purpose="데일리", tools=["퍼프"], product_category="cream", budget=30000, excluded_ingredients=["향료"])


@pytest.fixture
def guide_data():
    return {"profile_summary": "데일리·퍼프 사용 조건을 반영합니다.", "makeup_steps": [{"title": "얇게 바르기", "method": "퍼프로 얇게 두드립니다.", "evidence_ids": ["makeup:test"]}], "care_goals": ["보습 고려"], "ingredient_candidates": [{"name": "판테놀", "reason": "붉어짐 고민의 관리에서 판테놀을 고려했어요. 자료는 보습과 피부 장벽 관리를 위한 성분으로 설명합니다.", "evidence_ids": ["skincare:test"]}], "limitations": []}


class TestPipeline:
    """Test double for API lifecycle only; never used in production."""
    __test__ = False
    def __init__(self, factory):
        self.model = self
        self.runs = 0

    def generate(self, messages, max_tokens=1200, seed=42):
        return json.dumps({"answer": "현재 가이드의 퍼프 사용법을 설명합니다.", "evidence_ids": ["makeup:test"]}, ensure_ascii=False)

    def run(self, profile, progress, seed=42):
        self.runs += 1
        progress("테스트 처리")
        time.sleep(0.1)
        return {"profile": profile.model_dump(), "guide": {"profile_summary": profile.makeup_purpose + " · " + ','.join(profile.tools), "makeup_steps": [{"title": "테스트 단계", "method": "API 수명주기 시험용 응답", "evidence_ids": ["makeup:test"]}], "care_goals": [], "ingredient_candidates": [], "limitations": []}, "products": [], "evidence": [{"record_id": "makeup:test"}], "product_notice": "시험용 응답"}


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "test.sqlite", pipeline_factory=TestPipeline, ai_enabled=True)
    with TestClient(app) as c:
        for _ in range(100):
            if c.get('/api/health').json()['ai'] == 'ready':
                break
            time.sleep(0.01)
        yield c


def wait_result(client, key):
    for _ in range(100):
        row = client.get(f'/api/analyses/{key}').json()
        if row['status'] in ('completed', 'failed'):
            return row
        time.sleep(0.02)
    raise AssertionError("Job did not finish")
