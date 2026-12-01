import pytest

from backend.db import Analysis, Knowledge, make_database
from scripts.build_index import prune_stale


def test_incremental_index_removes_quarantined_records_and_withdraws_results(tmp_path):
    chromadb = pytest.importorskip('chromadb')
    collection = chromadb.PersistentClient(path=str(tmp_path / 'index')).create_collection('skincare', embedding_function=None)
    collection.add(ids=['keep:0', 'drop:0', 'keep:1'], embeddings=[[1.0, 0.0]] * 3)
    factory = make_database(tmp_path / 'test.sqlite')
    with factory.begin() as db:
        db.add_all([Knowledge(id=key, body={'record_id': key}) for key in ('keep', 'drop')])
        for key in ('keep', 'drop'):
            db.add(Analysis(id=key, session_id='s', profile_version=1, profile={}, status='completed', result={'evidence': [{'record_id': key}]}))
    result = prune_stale({'skincare': collection}, {'skincare': collection.get()['ids']}, {'skincare': {'keep:0'}}, factory, {'keep'})
    assert set(collection.get()['ids']) == {'keep:0'}
    assert result == {'removed_records': 1, 'withdrawn_analyses': 1}
    with factory() as db:
        assert db.get(Knowledge, 'drop') is None
        assert db.get(Knowledge, 'keep') is not None
        assert db.get(Analysis, 'drop').status == 'failed'
        assert db.get(Analysis, 'drop').result is None
        assert db.get(Analysis, 'keep').status == 'completed'
    assert prune_stale({'skincare': collection}, {'skincare': collection.get()['ids']}, {'skincare': {'keep:0'}}, factory, {'keep'}) == {'removed_records': 0, 'withdrawn_analyses': 0}
