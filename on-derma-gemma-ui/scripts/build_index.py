import argparse
import hashlib
import json
from itertools import chain

from backend.config import ROOT, settings
from backend.db import Analysis, Knowledge, make_database
from ai.tools import TOOL_FILTER_VERSION, mentions_tool
from ai.ingredients import skincare_source_text


def chunks(text, tokenizer, size=120, overlap=20):
    ids = tokenizer.encode(text, add_special_tokens=False, verbose=False)
    return [tokenizer.decode(ids[i:i + size]) for i in range(0, len(ids), size - overlap)]


def prune_stale(collections, cached_ids, current_ids, factory, record_ids):
    """Withdraw records no longer eligible, including their saved analyses."""
    for kind, collection in collections.items():
        stale = sorted(set(cached_ids[kind]) - current_ids[kind])
        for start in range(0, len(stale), 1000):
            collection.delete(ids=stale[start:start + 1000])
    with factory.begin() as db:
        removed = {key for key, in db.query(Knowledge.id)} - record_ids
        for key in removed:
            db.delete(db.get(Knowledge, key))
        withdrawn = 0
        for job in db.query(Analysis).filter(Analysis.status == 'completed'):
            references = {ref['record_id'] for ref in (job.result or {}).get('evidence', [])}
            references.update((job.result or {}).get('evidence_ids', []))
            if removed & references:
                job.status, job.phase, job.result = 'failed', '참고 자료 검수 필요', None
                job.error = '참고 자료가 검수 대기로 변경되어 이전 결과를 철회했습니다. 가이드를 다시 생성해 주세요.'
                withdrawn += 1
    return {'removed_records': len(removed), 'withdrawn_analyses': withdrawn}


def build(rebuild=False):
    import chromadb
    import torch
    from sentence_transformers import SentenceTransformer

    storage = settings.resolved(settings.storage_path)
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    embedder = SentenceTransformer(settings.embedding_model, device=device)
    client = chromadb.PersistentClient(path=str(storage / "chroma"))
    factory = make_database(storage / "on_derma.sqlite")
    collections = {}
    cached = {}
    for name in ("makeup", "skincare"):
        if rebuild and name in [c.name for c in client.list_collections()]:
            client.delete_collection(name)
        collection = client.get_or_create_collection(name, metadata={"embedding_model": settings.embedding_model, "hnsw:space": "cosine"}, embedding_function=None)
        if collection.metadata.get("embedding_model") != settings.embedding_model:
            raise ValueError("임베딩 모델 변경: --rebuild로 인덱스를 재구축하세요.")
        collections[name] = collection
        cached[name] = {}
        for offset in range(0, collection.count(), 1000):
            existing = collection.get(limit=1000, offset=offset, include=["documents", "metadatas"])
            cached[name].update({key: (text, meta) for key, text, meta in zip(existing["ids"], existing["documents"], existing["metadatas"])})
    count = {"makeup": 0, "skincare": 0, "skipped": 0}
    batches = {k: [] for k in collections}
    updates = {k: [] for k in collections}
    current_ids = {k: set() for k in collections}
    record_ids = set()
    record_hashes = {}

    def flush_updates(kind):
        rows = updates[kind]
        if rows:
            collections[kind].update(ids=[row[0] for row in rows], metadatas=[row[1] for row in rows])
            rows.clear()

    def flush(kind):
        rows = batches[kind]
        if not rows:
            return
        collections[kind].upsert(ids=[r[0] for r in rows], documents=[r[1] for r in rows],
            embeddings=embedder.encode([r[1] for r in rows], normalize_embeddings=True).tolist(), metadatas=[r[2] for r in rows])
        rows.clear()

    if rebuild:
        with factory.begin() as db:
            db.query(Knowledge).delete()
    with (settings.resolved(settings.processed_path) / "knowledge.jsonl").open() as stream, \
            (ROOT / "data/catalog/supplemental_skincare.jsonl").open() as supplements, factory.begin() as db:
        for line in chain(stream, supplements):
            row = json.loads(line)
            if row["quality_status"] not in ("usable", "reviewed") or row.get("split") != "knowledge":
                count["skipped"] += 1
                continue
            db.merge(Knowledge(id=row["record_id"], body=row))
            record_ids.add(row['record_id'])
            record_hashes[row['record_id']] = hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            kind = row["dataset"]
            body = skincare_source_text(row) if kind == 'skincare' else row['answer']
            for index, text in enumerate(chunks(row["question"] + "\n" + body, embedder.tokenizer)):
                key = f"{row['record_id']}:{index}"
                current_ids[kind].add(key)
                meta = {"record_id": row["record_id"], "concern": row["concern"], "skin_type": str(row["skin_type"]), "quality_status": row["quality_status"]}
                if kind == 'makeup':
                    meta.update(uses_puff=mentions_tool(row['answer'], '퍼프'), uses_brush=mentions_tool(row['answer'], '브러시'))
                old = cached[kind].get(key)
                if old and old[0] == text:
                    if old[1] != meta:
                        updates[kind].append((key, meta))
                        if len(updates[kind]) >= 64:
                            flush_updates(kind)
                    continue
                batches[kind].append((key, text, meta))
                if len(batches[kind]) >= 64:
                    flush(kind)
            count[kind] += 1
            if sum(count[k] for k in collections) % 500 == 0:
                print({"records_processed": sum(count[k] for k in collections), "device": device}, flush=True)
        for kind in collections:
            flush(kind)
            flush_updates(kind)
    count.update(prune_stale(collections, {kind: cached[kind].keys() for kind in collections}, current_ids, factory, record_ids))
    metadata = {key: value for key, value in collections['makeup'].metadata.items() if key != 'hnsw:space'}
    collections['makeup'].modify(metadata=metadata | {'tool_filters': True, 'tool_filter_version': TOOL_FILTER_VERSION})
    knowledge_hash = hashlib.sha256(json.dumps(record_hashes, sort_keys=True).encode()).hexdigest()
    (storage / "index_manifest.json").write_text(json.dumps({"embedding_model": settings.embedding_model, "counts": {key: count[key] for key in ('makeup', 'skincare', 'skipped')}, 'tool_filter_version': TOOL_FILTER_VERSION, 'knowledge_hash': knowledge_hash}))
    print(count)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--rebuild", action="store_true")
    build(p.parse_args().rebuild)
