"""Check traceability and export the first 20 fixed queries for relevance review."""
import json

from ai.retrieval import Retriever
from backend.config import ROOT, settings
from backend.db import make_database
from backend.schemas import Profile
from scripts.evaluate import cases


if __name__ == '__main__':
    retriever = Retriever(make_database(settings.resolved(settings.storage_path) / 'on_derma.sqlite'))
    rows = []
    for case in list(cases())[:20]:
        refs = retriever.search(Profile.model_validate(case['profile']))
        if any(row['split'] != 'knowledge' or row['quality_status'] not in ('usable', 'reviewed') for records in refs.values() for row in records):
            raise ValueError('평가용 또는 미검수 자료가 검색에 포함되었습니다.')
        rows.append(case | {'references': refs, 'relevance_review': {'makeup': None, 'skincare': None}})
    path = ROOT / 'data/reports/retrieval20.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    print({'queries': len(rows), 'with_makeup': sum(bool(row['references']['makeup']) for row in rows), 'with_skincare': sum(bool(row['references']['skincare']) for row in rows), 'report': str(path)})
