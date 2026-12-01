import pytest

from ai.retrieval import search_filter


def test_makeup_search_excludes_unavailable_tools_only(tmp_path):
    chromadb = pytest.importorskip('chromadb')
    collection = chromadb.PersistentClient(path=str(tmp_path / 'index')).create_collection('makeup', embedding_function=None)
    collection.add(ids=['brush', 'puff', 'mixed', 'hands'], embeddings=[[1.0, 0.0]] * 4,
                   metadatas=[{'concern': '모공', 'uses_brush': brush, 'uses_puff': puff} for brush, puff in [(True, False), (False, True), (True, True), (False, False)]])
    def found(kind, tools):
        return set(collection.query(query_embeddings=[[1.0, 0.0]], n_results=4, where=search_filter(kind, ['모공'], tools))['ids'][0])
    assert found('makeup', ['브러시']) == {'brush', 'hands'}
    assert found('makeup', ['손']) == {'hands'}
    assert found('skincare', ['브러시']) == {'brush', 'puff', 'mixed', 'hands'}


def test_skincare_search_prioritizes_mappable_answers_without_crossing_concerns(tmp_path, profile):
    from types import SimpleNamespace
    from ai.retrieval import Retriever
    from backend.db import Knowledge, make_database
    chromadb = pytest.importorskip('chromadb')
    factory = make_database(tmp_path / 'knowledge.sqlite')
    records = [
        ('generic', '붉어짐', '아직 사전에 없는 추출물 설명', 'knowledge', 'usable'),
        ('supported', '붉어짐', '판테놀은 보습 관리에 고려합니다.', 'knowledge', 'usable'),
        ('other-concern', '모공', '나이아신아마이드를 고려합니다.', 'knowledge', 'usable'),
        ('heldout', '붉어짐', '판테놀은 보습 관리에 고려합니다.', 'evaluation', 'usable'),
        ('unreviewed', '붉어짐', '판테놀은 보습 관리에 고려합니다.', 'knowledge', 'needs_review'),
        ('negative', '붉어짐', '판테놀을 사용하지 마세요.', 'knowledge', 'usable'),
    ]
    with factory.begin() as db:
        for key, concern, answer, split, quality in records:
            db.add(Knowledge(id=key, body={'record_id': key, 'dataset': 'skincare', 'concern': concern, 'answer': answer, 'split': split, 'quality_status': quality}))
    collection = chromadb.PersistentClient(path=str(tmp_path / 'index')).create_collection('skincare', embedding_function=None)
    collection.add(ids=[r[0] for r in records], embeddings=[[0.8, 0.2] if r[0] == 'supported' else [1.0, 0.0] for r in records],
                   metadatas=[{'record_id': r[0], 'concern': r[1]} for r in records])
    retriever = Retriever.__new__(Retriever)
    retriever.factory, retriever.collections = factory, {'skincare': collection}
    retriever.embedder = SimpleNamespace(tokenizer=SimpleNamespace(encode=lambda *args, **kwargs: [1], decode=lambda ids: 'query'), encode=lambda *args, **kwargs: SimpleNamespace(tolist=lambda: [1.0, 0.0]))
    assert [r['record_id'] for r in retriever.search(profile)['skincare']] == ['supported']


def test_skincare_search_keeps_general_references_when_no_mapped_candidate_exists(tmp_path):
    from ai.retrieval import skincare_filter
    from backend.db import Knowledge, make_database
    factory = make_database(tmp_path / 'knowledge.sqlite')
    with factory.begin() as db:
        db.add(Knowledge(id='s', body={'dataset': 'skincare', 'concern': '민감성', 'answer': '아직 사전에 없는 성분', 'split': 'knowledge', 'quality_status': 'usable'}))
    base = search_filter('skincare', ['민감성'], ['손'])
    assert skincare_filter(factory, ['민감성'], base) == base


def test_cover_request_retrieves_application_even_when_vector_hits_already_contain_a_tool(tmp_path, profile):
    from types import SimpleNamespace
    from ai.retrieval import Retriever
    from backend.db import Knowledge, make_database
    profile.tools = ['손']
    profile.makeup_discomfort = '자연스럽게 가리고 싶어요'
    factory = make_database(tmp_path / 'knowledge.sqlite')
    records = [
        ('finish', '붉어짐', 'knowledge', 'usable', '손가락 끝에 파우더를 묻혀 컨실러 위를 가볍게 눌러줍니다.'),
        ('cover', '붉어짐', 'knowledge', 'usable', '컨실러를 손끝으로 붉은 부위에 소량 두드려 얇게 바릅니다.'),
        ('heldout', '붉어짐', 'evaluation', 'usable', '컨실러를 손끝으로 소량 두드려 얇게 바릅니다.'),
        ('other', '모공', 'knowledge', 'usable', '컨실러를 손끝으로 소량 두드려 얇게 바릅니다.'),
    ]
    with factory.begin() as db:
        for key, concern, split, quality, answer in records:
            db.add(Knowledge(id=key, body={'record_id': key, 'dataset': 'makeup', 'concern': concern,
                                         'answer': answer, 'split': split, 'quality_status': quality}))
    collection = SimpleNamespace(count=lambda: 1, query=lambda **kw: {'metadatas': [[{'record_id': 'finish'}]]})
    retriever = Retriever.__new__(Retriever)
    retriever.factory, retriever.collections = factory, {'makeup': collection}
    retriever.embedder = SimpleNamespace(tokenizer=SimpleNamespace(encode=lambda *a, **k: [1], decode=lambda ids: 'query'),
                                         encode=lambda *a, **k: SimpleNamespace(tolist=lambda: [1., 0.]))
    found = retriever.search(profile)['makeup']
    assert found[0]['record_id'] == 'cover'
    assert {row['record_id'] for row in found} <= {'cover', 'finish'}


def test_rank_skincare_stratifies_primary_concern_and_discomfort_roles(profile):
    from ai.retrieval import rank_skincare
    profile = profile.model_copy(update={
        'concerns': ['민감성', '모공'],
        'primary_concern': '민감성',
        'makeup_discomfort': '오후에 이마가 번들거림',
        'skin_type': '지성',
    })
    rows = [
        {'record_id': 's1', 'dataset': 'skincare', 'concern': '민감성', 'answer': '글리세린은 보습을 위한 성분입니다.'},
        {'record_id': 's2', 'dataset': 'skincare', 'concern': '민감성', 'answer': '글리세린은 피부의 수분을 유지하고 보습을 돕습니다.'},
        {'record_id': 's3', 'dataset': 'skincare', 'concern': '모공', 'answer': '나이아신아마이드는 피지 분비를 조절합니다.'},
    ]
    ranked = rank_skincare(rows, profile)
    assert [r['record_id'] for r in ranked[:2]] == ['s1', 's3']
