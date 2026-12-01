"""Inspect and explicitly verify imported products before recommendation."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from ai.ingredients import ingredient_ids, split_formulas
from ai.catalog import catalog_ingredient_ids
from backend.config import settings
from backend.schemas import PRODUCT_CATEGORIES
from backend.db import Product, make_database, now, product_dict
from scripts.crawl import goods_number


def main():
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["list", "import", "verify"])
    p.add_argument("--file", type=Path)
    p.add_argument("--id", action="append")
    args = p.parse_args()
    factory = make_database(settings.resolved(settings.storage_path) / "on_derma.sqlite")
    with factory.begin() as db:
        if args.action == "import":
            if not args.file:
                p.error("--file JSON 배열 필요")
            for row in json.loads(args.file.read_text()):
                goods = goods_number(row["oliveyoung_url"])
                if row["goods_no"] != goods or not row["id"].startswith(goods + ":"):
                    raise ValueError("상품 ID와 URL이 다릅니다.")
                row["ingredients"] = ingredient_ids(row.get("ingredients_raw", ""))
                row["ingredient_formulas"] = split_formulas(row.get("ingredients_raw", ""))
                row["status"] = "needs_review"
                collected_at = row.get('checked_at')
                timestamp = datetime.fromisoformat(collected_at) if collected_at else now()
                row["checked_at"] = timestamp.astimezone(timezone.utc).replace(tzinfo=None) if timestamp.tzinfo else timestamp
                db.merge(Product(**row))
        elif args.action == "verify":
            if not args.id:
                p.error("--id 필요")
            for key in args.id:
                row = db.get(Product, key)
                if not row or not row.ingredients_raw or not row.ingredient_source_url or row.price is None:
                    raise ValueError(f"{key}: 제품·전성분·가격·출처 확인 필요")
                if row.category not in PRODUCT_CATEGORIES:
                    raise ValueError("지원하지 않는 제품군")
                if split_formulas(row.ingredients_raw) and row.category != "set":
                    raise ValueError("본품과 증정품 전성분이 섞여 있습니다. --variant로 본품의 구분명을 지정해 다시 수집하세요.")
                goods_number(row.oliveyoung_url)
                row.ingredients = catalog_ingredient_ids(row)
                row.status = "verified"
        else:
            print(json.dumps([product_dict(row) for row in db.query(Product)], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
