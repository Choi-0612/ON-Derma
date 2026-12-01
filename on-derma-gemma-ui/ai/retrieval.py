from backend.config import settings
from backend.db import Knowledge
from scripts.data import concern_name
from ai.tools import TOOL_FILTER_VERSION, mentions_tool
from ai.guide_contract import ingredient_roles
from scripts.data import EXCLUSIONS
from collections import Counter
import re
from ai.source_parts import cover_action, fragments, method_score, relevant_method, requested_products, selected_method


def wanted_skincare_roles(discomfort: str) -> set[str]:
    roles = set()
    for trigger, role in (
        (r'번들|유분|피지', '피지 조절'),
        (r'건조|당김', '보습'),
        (r'따가|자극', '피부 진정'),
    ):
        if re.search(trigger, discomfort or ''):
            roles.add(role)
    return roles


def rank_skincare(records, profile, factory=None, concerns=()):
    primary = concern_name(profile.primary_concern)
    secondary = [concern_name(c) for c in profile.concerns if concern_name(c) != primary]
    wanted_roles = wanted_skincare_roles(profile.makeup_discomfort)

    def roles_of(row):
        return {role for item in ingredient_roles(row) for role in item.get('roles', [])}

    def names_of(row):
        return {item['name'] for item in ingredient_roles(row)}

    pool = list(records)
    need_concern = any(not any(concern_name(r.get('concern')) == c for r in pool[:2]) for c in [primary, *secondary])
    need_role = bool(wanted_roles and not (wanted_roles & {role for r in pool[:2] for role in roles_of(r)}))
    if (need_concern or need_role) and factory is not None:
        with factory() as db:
            rows = db.query(Knowledge).filter(
                Knowledge.body['dataset'].as_string() == 'skincare',
                Knowledge.body['concern'].as_string().in_(concerns),
            )
            extras = [
                row.body for row in rows
                if row.id not in EXCLUSIONS
                and row.body.get('split') == 'knowledge'
                and row.body.get('quality_status') in ('usable', 'reviewed')
                and ingredient_roles(row.body)
            ]
        seen = {r['record_id'] for r in pool}
        pool.extend(r for r in extras if r['record_id'] not in seen)

    if not pool:
        return []

    selected = []
    first = next((r for r in pool if concern_name(r.get('concern')) == primary), pool[0])
    selected.append(first)
    first_names = names_of(first)

    # Second slot: prioritize missing secondary concern or missing discomfort role with a distinct ingredient.
    second = None
    if wanted_roles and not (wanted_roles & roles_of(first)):
        second = next((r for r in pool if r['record_id'] != first['record_id']
                       and (wanted_roles & roles_of(r)) and (names_of(r) - first_names)), None)
    if second is None and secondary:
        second = next((r for r in pool if r['record_id'] != first['record_id']
                       and concern_name(r.get('concern')) in secondary), None)
    if second is not None:
        selected.append(second)

    used = {r['record_id'] for r in selected}
    for r in pool:
        if r['record_id'] not in used:
            selected.append(r)
            used.add(r['record_id'])
    return selected


def makeup_methods(row, profile):
    is_oily = getattr(profile, 'skin_type', '') == '지성' or bool(re.search(r'번들|유분|피지|무너', getattr(profile, 'makeup_discomfort', '') or ''))
    methods = []
    for part in fragments(row['answer'], Counter()):
        method = selected_method(part, profile.tools)
        if not method or not relevant_method(method, profile.makeup_discomfort):
            continue
        if is_oily and re.search(r'(?:파우더|픽서).{0,10}(?:생략|피하|사용하지)', method):
            continue
        methods.append(method)
    return methods


def rank_makeup(records, profile):
    wanted = requested_products(profile.makeup_discomfort)
    target_skin = '정상' if getattr(profile, 'skin_type', '') == '중성' else getattr(profile, 'skin_type', '')
    ranked = []
    for index, row in enumerate(records):
        methods = makeup_methods(row, profile)
        if not methods or wanted and not any(wanted.intersection(requested_products(method)) for method in methods):
            continue
        anchor = any(mentions_tool(method, tool) for method in methods for tool in profile.tools)
        skin_match = int(bool(target_skin and row.get('skin_type') == target_skin))
        ranked.append((anchor, max(method_score(method, profile.makeup_discomfort) for method in methods), skin_match, index, row))
    ranked.sort(key=lambda item: (-item[1], -item[2], item[3]))
    if ranked and ranked[0][1] > 0:
        products = {name for method in makeup_methods(ranked[0][4], profile) for name in requested_products(method)}
        ranked = [item for item in ranked if item[1] > 0 or item[0] and any(
            products.intersection(requested_products(method)) for method in makeup_methods(item[4], profile))]
    if ranked and not ranked[0][0]:
        anchor = next((item for item in ranked[1:] if item[0]), None)
        if anchor:
            ranked = [ranked[0], anchor, *[item for item in ranked[1:] if item != anchor]]
    return [row for _, _, _, _, row in ranked]


def search_filter(kind, concerns, tools):
    filters = [{'concern': {'$in': concerns}}]
    if kind == 'makeup':
        for tool, field in (('퍼프', 'uses_puff'), ('브러시', 'uses_brush')):
            if tool not in tools:
                filters.append({field: False})
    return {'$and': filters} if len(filters) > 1 else filters[0]


def skincare_filter(factory, concerns, base_filter):
    # Search supported ingredient records within the selected concerns first.
    with factory() as db:
        rows = db.query(Knowledge).filter(
            Knowledge.body['dataset'].as_string() == 'skincare',
            Knowledge.body['concern'].as_string().in_(concerns),
        )
        ids = [row.id for row in rows
               if row.id not in EXCLUSIONS
               and row.body['quality_status'] in ('usable', 'reviewed')
               and row.body.get('split') == 'knowledge'
               and ingredient_roles(row.body)]
    return {'$and': [base_filter, {'record_id': {'$in': ids}}]} if ids else base_filter


class Retriever:
    def __init__(self, factory):
        import chromadb
        import json
        from sentence_transformers import SentenceTransformer
        from backend.config import ROOT

        self.factory = factory
        supp_path = ROOT / "data/catalog/supplemental_skincare.jsonl"
        if supp_path.exists():
            with self.factory.begin() as db:
                for line in supp_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    if row.get("quality_status") in ("usable", "reviewed") and row.get("split") == "knowledge":
                        db.merge(Knowledge(id=row["record_id"], body=row))
        self.embedder = SentenceTransformer(settings.embedding_model, device="cpu")
        client = chromadb.PersistentClient(path=str(settings.resolved(settings.storage_path) / "chroma"))
        self.collections = {name: client.get_collection(name, embedding_function=None) for name in ("makeup", "skincare")}
        for collection in self.collections.values():
            if collection.metadata.get("embedding_model") != settings.embedding_model:
                raise ValueError("검색 인덱스의 임베딩 모델이 설정과 다릅니다.")
        if self.collections['makeup'].metadata.get('tool_filter_version') != TOOL_FILTER_VERSION:
            raise ValueError('도구 조건 검색을 위해 scripts.build_index를 다시 실행하세요.')

    def search(self, profile):
        result = {}
        concerns = list(dict.fromkeys(concern_name(c) for c in profile.concerns))
        related = {"주름": ["노화피부"], "탄력": ["노화피부"], "붉어짐": ["주사피부", "모세혈관 확장 피부"]}
        concerns += [name for c in list(concerns) for name in related.get(c, [])]
        for kind, collection in self.collections.items():
            terms = [profile.primary_concern, *profile.concerns]
            terms += [profile.skin_type, profile.makeup_discomfort, profile.makeup_purpose, *profile.tools] if kind == "makeup" else [profile.skin_type, "성분 관리"]
            query_ids = self.embedder.tokenizer.encode(" ".join(terms), add_special_tokens=False)[:120]
            vector = self.embedder.encode(self.embedder.tokenizer.decode(query_ids), normalize_embeddings=True).tolist()
            if collection.count() == 0:
                result[kind] = []
                continue
            filters = search_filter(kind, concerns, profile.tools)
            if kind == 'skincare':
                filters = skincare_filter(self.factory, concerns, filters)
            hits = collection.query(query_embeddings=[vector], n_results=min(25 if kind == 'makeup' else 10, collection.count()), where=filters, include=["metadatas", "distances"])
            ids = list(dict.fromkeys(m["record_id"] for m in hits["metadatas"][0]))
            with self.factory() as db:
                records = [row.body for key in ids if (row := db.get(Knowledge, key))]
            if kind == 'makeup':
                records = rank_makeup(records, profile)
                needs_cover = any(term in profile.makeup_discomfort for term in ('가리', '커버', '색소')) and not any(
                    cover_action(method) for row in records[:2] for method in makeup_methods(row, profile))
                if not records or needs_cover or not any(mentions_tool(method, tool) for row in records[:2]
                                       for method in makeup_methods(row, profile) for tool in profile.tools):
                    # Vector similarity alone can return only tool-free passages.
                    # Supplement from eligible same-concern/product application evidence.
                    products = {name for row in records[:2] for method in makeup_methods(row, profile)
                                for name in requested_products(method)}
                    if needs_cover:
                        products = set()
                    with self.factory() as db:
                        pool = db.query(Knowledge).filter(
                            Knowledge.body['dataset'].as_string() == 'makeup',
                            Knowledge.body['concern'].as_string().in_(concerns))
                        anchors = [row.body for row in pool if row.id not in EXCLUSIONS
                                   and row.body.get('split') == 'knowledge'
                                   and row.body['quality_status'] in ('usable', 'reviewed')
                                   and any(mentions_tool(method, tool) and (not products or products.intersection(requested_products(method)))
                                           for method in makeup_methods(row.body, profile) for tool in profile.tools)]
                    records = rank_makeup([*records, *anchors], profile)
                records = list({row['record_id']: row for row in records}.values())
            elif kind == 'skincare':
                records = rank_skincare(records, profile, self.factory, concerns)
            result[kind] = records[:5 if kind == 'makeup' else 3]
        return result
