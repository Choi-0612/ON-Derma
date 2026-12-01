"""Collect publicly accessible Olive Young pages; never bypass access challenges."""
import argparse
import asyncio
import hashlib
import json
import re
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from ai.ingredients import ingredient_ids, split_formulas
from backend.config import ROOT, settings
from backend.db import Product, make_database, now

DETAIL = "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo="


def goods_number(url):
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.hostname not in ("www.oliveyoung.co.kr", "oliveyoung.co.kr"):
        raise ValueError("올리브영 공개 상품 URL만 수집할 수 있습니다.")
    goods = parse_qs(parsed.query).get("goodsNo", [""])[0]
    if not re.fullmatch(r"A\d{12}", goods):
        raise ValueError("유효한 goodsNo가 없습니다.")
    return goods


def product_links(html, base):
    result = set()
    for anchor in BeautifulSoup(html, "html.parser").select("a[href]"):
        url = urljoin(base, anchor["href"])
        try:
            result.add(DETAIL + goods_number(url))
        except ValueError:
            continue
    return sorted(result)


def label_value(soup, label):
    for row in soup.select("tr"):
        cells = row.find_all(["th", "td"], recursive=False)
        if len(cells) >= 2 and label in cells[0].get_text(" ", strip=True):
            return cells[1].get_text("\n", strip=True)
    for term in soup.select("dt"):
        if label in term.get_text(" ", strip=True):
            value = term.find_next_sibling("dd")
            if value:
                return value.get_text("\n", strip=True)
    # Some product notices use two direct child blocks instead of table cells.
    for node in soup.find_all(string=re.compile(re.escape(label))):
        if node.strip() != label:
            continue
        parent = node.parent
        sibling = parent.find_next_sibling()
        if sibling:
            text = sibling.get_text("\n", strip=True)
            if text and len(text) < 20000:
                return text
    return ""


def parse_product(html, url, category, variant=""):
    goods = goods_number(url)
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text() if soup.title else ""
    if any(t in title for t in ("Just a moment", "잠시만 기다려", "접근 제한", "접속 확인", "차단", "Access")) or soup.select_one("#challenge-form"):
        raise PermissionError("올리브영 접근 확인·제한 페이지입니다. 수집을 중단합니다.")
    if "상품을 찾을 수 없어요" in soup.get_text(" ", strip=True):
        raise ValueError("판매 종료·중지 또는 존재하지 않는 상품입니다.")
    structured = {}
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text())
            candidates = data if isinstance(data, list) else data.get("@graph", [data])
            for entry in candidates:
                if entry.get("@type") == "Product":
                    structured = entry
        except (ValueError, AttributeError, TypeError):
            continue
    def meta(key):
        node = soup.find("meta", attrs={"property": key})
        return node.get("content", "") if node else ""
    name_node = soup.select_one('[data-qa-name="text-product-title"]')
    name = structured.get("name") or (name_node.get_text(" ", strip=True) if name_node else "") or meta("og:title").split("|")[0].strip() or title.split("|")[0].strip()
    if not name or name.strip() in ("올리브영", "올리브영 온라인몰") or len(name) > 500:
        raise ValueError("제품명을 추출하지 못했습니다.")
    brand = structured.get("brand", {})
    brand = brand.get("name", "") if isinstance(brand, dict) else str(brand)
    brand_node = soup.select_one('button[class*="TopUtils_btn-brand"]')
    if not brand and brand_node:
        brand = brand_node.get_text(" ", strip=True)
    offers = structured.get("offers", {})
    if isinstance(offers, list):
        offers = offers[0] if offers else {}
    price = offers.get("price")
    if price is None:
        # Use sale-price elements; never pick an arbitrary number from page text.
        node = soup.select_one('[data-qa-name="text-product-discount-price"]') or soup.select_one('[data-qa-name="text-product-original-price"]') or soup.select_one(".price-2 strong, .price-2 .num, .prd_price .price-2, [itemprop=price]")
        price = (node.get("content") or node.get_text()) if node else None
    try:
        price = int(float(re.sub(r"[^\d.]", "", str(price)))) if price is not None else None
    except ValueError:
        price = None
    raw = label_value(soup, "화장품법에 따라 기재해야 하는 모든 성분") or label_value(soup, "전성분")
    volume = label_value(soup, "내용물의 용량 또는 중량")
    image = structured.get("image") or meta("og:image")
    if isinstance(image, list):
        image = image[0] if image else ""
    if isinstance(image, dict):
        image = image.get("url", "")
    formulas = split_formulas(raw)
    if formulas and variant:
        selected = next((formula for formula in formulas if formula["label"] == variant), None)
        if not selected:
            raise ValueError("지정한 본품·옵션의 전성분 구분을 찾지 못했습니다.")
        raw = selected["raw"]
    multi_formula = bool(formulas and not variant)
    bundle = bool(re.search(r"기획|세트|증정|\+", name))
    status = "collected" if raw and price is not None and not multi_formula and not bundle else "needs_review"
    key = hashlib.sha256(variant.encode()).hexdigest()[:12] if variant else "default"
    return {"id": f"{goods}:{key}", "goods_no": goods, "variant": variant, "name": name, "brand": brand,
        "category": category, "volume": volume, "price": price, "image_url": str(image or ""),
        "oliveyoung_url": DETAIL + goods, "ingredients_raw": raw, "ingredients": [] if multi_formula else ingredient_ids(raw), "ingredient_formulas": formulas,
        "ingredient_source_url": DETAIL + goods if raw else "", "status": status, "checked_at": now()}


async def crawl(args):
    from playwright.async_api import async_playwright

    output = ROOT / "data/raw/oliveyoung"
    output.mkdir(parents=True, exist_ok=True)
    factory = make_database(settings.resolved(settings.storage_path) / "on_derma.sqlite")
    urls = set(args.url or [])
    report = {"collected": [], "failed": []}
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=not args.headed)
        page = await browser.new_page(locale="ko-KR")
        try:
            if args.list_url:
                with factory() as db:
                    collected = {item.goods_no for item in db.query(Product).filter(Product.category == args.category) if item.ingredients_raw and item.price is not None}
                if urlparse(args.list_url).hostname not in ("www.oliveyoung.co.kr", "oliveyoung.co.kr"):
                    raise ValueError("목록은 올리브영 URL이어야 합니다.")
                response = await page.goto(args.list_url, wait_until="domcontentloaded", timeout=30000)
                if response and response.status in (401, 403, 429):
                    report["failed"].append({"url": args.list_url, "reason": f"목록 접근 제한 HTTP {response.status}"})
                    return
                list_title = await page.title()
                if any(s in list_title for s in ("잠시만 기다려", "Just a moment", "접근 제한")):
                    report["failed"].append({"url": args.list_url, "reason": "목록 접속 확인 페이지"})
                    return
                for index in range(args.pages):
                    await page.wait_for_timeout(2000)
                    list_html = await page.content()
                    urls.update(product_links(list_html, args.list_url))
                    (output / f"{args.category}-list-{index + 1}.html").write_text(list_html)
                    pending_count = len(urls) if args.refresh else sum(goods_number(url) not in collected for url in urls)
                    if pending_count >= args.limit:
                        break
                    numbered = page.locator(f'a[data-page-no="{index + 2}"]')
                    if await numbered.count() and await numbered.first.is_visible():
                        await numbered.first.click()
                        continue
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    more = page.get_by_role("button", name=re.compile("더보기|더 보기"))
                    if await more.count() and await more.first.is_visible():
                        await more.first.click()
                    else:
                        next_page = page.get_by_role("link", name=re.compile("다음"))
                        if await next_page.count() and await next_page.first.is_visible():
                            await next_page.first.click()
                        else:
                            break
                (output / "discovered.json").write_text(json.dumps(sorted(urls), ensure_ascii=False, indent=2))
                if not args.refresh:
                    urls = {url for url in urls if goods_number(url) not in collected}
                print(json.dumps({"detail_urls": len(urls), "category": args.category}, ensure_ascii=False), flush=True)
            for url in sorted(urls)[:args.limit]:
                for attempt in range(3):
                    try:
                        response = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                        if response and response.status in (401, 403, 429):
                            raise PermissionError(f"접근 제한 HTTP {response.status}")
                        if response and response.status >= 500:
                            raise RuntimeError(f"일시적 HTTP {response.status}")
                        await page.wait_for_timeout(2000)
                        notice = page.get_by_text("상품정보 제공고시", exact=True)
                        if await notice.count() and await notice.first.is_visible():
                            await notice.first.click()
                            await page.wait_for_timeout(500)
                        html = await page.content()
                        (output / f"{goods_number(url)}_last.html").write_text(html)
                        row = parse_product(html, url, args.category, args.variant)
                        (output / f"{row['id'].replace(':', '_')}.html").write_text(html)
                        with factory.begin() as db:
                            db.merge(Product(**row))
                        report["collected"].append({"id": row["id"], "name": row["name"], "status": row["status"]})
                        print(json.dumps(report["collected"][-1], ensure_ascii=False), flush=True)
                        break
                    except PermissionError as exc:
                        report["failed"].append({"url": url, "reason": str(exc)})
                        break
                    except ValueError as exc:
                        report["failed"].append({"url": url, "reason": str(exc)})
                        break
                    except Exception as exc:
                        if attempt == 2:
                            report["failed"].append({"url": url, "reason": str(exc)[:500]})
                        else:
                            await asyncio.sleep((5, 15)[attempt])
                await asyncio.sleep(2)
        finally:
            await browser.close()
            (output / "crawl_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
            (output / f"{args.category}-crawl-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({"collected": len(report["collected"]), "failed": len(report["failed"]), "report": str(output / "crawl_report.json")}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--category", choices=["cream", "serum"], required=True)
    parser.add_argument("--url", action="append", help="실제 상품 상세 URL; 여러 번 지정 가능")
    parser.add_argument("--list-url")
    parser.add_argument("--pages", type=int, default=5)
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--variant", default="")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--refresh", action="store_true", help="이미 수집한 목록 상품의 가격·성분도 갱신")
    options = parser.parse_args()
    if not options.url and not options.list_url:
        parser.error("--url 또는 --list-url이 필요합니다")
    asyncio.run(crawl(options))
