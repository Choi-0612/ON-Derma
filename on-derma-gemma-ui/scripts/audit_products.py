"""Compare stored products with the rendered notice, without approving them."""
import argparse
import json
import re
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from backend.config import ROOT, settings
from backend.db import Product, make_database, now
from scripts.crawl import goods_number


def audit(ids, output):
    factory = make_database(settings.resolved(settings.storage_path) / "on_derma.sqlite")
    with factory() as db:
        products = [db.get(Product, key) for key in ids]
        if any(product is None for product in products):
            raise ValueError("DB에 없는 상품 ID입니다.")
    report = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page(locale="ko-KR")
        try:
            for product in products:
                goods_number(product.oliveyoung_url)
                row = {"id": product.id, "url": product.oliveyoung_url, "audited_at": now().isoformat(), "review_decision": "pending"}
                try:
                    response = page.goto(product.oliveyoung_url, wait_until="domcontentloaded", timeout=30000)
                    if response and response.status in (401, 403, 429):
                        raise PermissionError(f"접근 제한 HTTP {response.status}")
                    if re.search(r"Just a moment|접근 제한|잠시만 기다려|Access", page.title(), re.I):
                        raise PermissionError("접근 확인 페이지")
                    page.get_by_text("상품정보 제공고시", exact=True).click(timeout=10000)
                    page.wait_for_timeout(500)
                    observed = page.evaluate("""() => {
                        const text = selector => document.querySelector(selector)?.textContent.trim() || '';
                        const notice = label => {
                            for (const row of document.querySelectorAll('tr')) {
                                if (row.querySelector('th')?.textContent.trim() === label)
                                    return row.querySelector('td')?.innerText.trim() || '';
                            }
                            return '';
                        };
                        return {
                            name: text('[data-qa-name="text-product-title"]'),
                            price: text('[data-qa-name="text-product-discount-price"]') || text('[data-qa-name="text-product-original-price"]'),
                            volume: notice('내용물의 용량 또는 중량'),
                            ingredients_raw: notice('화장품법에 따라 기재해야 하는 모든 성분') || notice('전성분'),
                            product_spec: notice('제품 주요 사양'),
                            precautions: notice('사용할 때의 주의사항')
                        };
                    }""")
                    price = re.sub(r"\D", "", observed["price"])
                    observed["price"] = int(price) if price else None
                    compact = lambda value: re.sub(r"\s+", "", value)
                    row.update(observed)
                    row["matches"] = {
                        "name": compact(observed["name"]) == compact(product.name),
                        "price": observed["price"] == product.price,
                        "volume": bool(observed["volume"]) and compact(observed["volume"]) == compact(product.volume),
                        "ingredients": bool(observed["ingredients_raw"]) and compact(observed["ingredients_raw"]) == compact(product.ingredients_raw),
                    }
                    notice = page.locator("tr").filter(has_text="화장품법에 따라 기재해야 하는 모든 성분").first
                    if not notice.count():
                        notice = page.locator("tr").filter(has_text="전성분").first
                    notice.screenshot(path=str(output.parent / f"audit-{product.goods_no}.png"))
                    print(product.id, observed["price"], row["matches"], flush=True)
                except Exception as exc:
                    row["error"] = str(exc)
                    row["access_limited"] = isinstance(exc, PermissionError)
                    print(product.id, row["error"], flush=True)
                report.append(row)
                output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
                if row.get("access_limited"):
                    break
                # Keep public-page requests sequential and spaced like the crawler.
                time.sleep(2)
        finally:
            browser.close()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", action="append", required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "data/reports/product-audit.json")
    args = parser.parse_args()
    audit(args.id, args.output)
