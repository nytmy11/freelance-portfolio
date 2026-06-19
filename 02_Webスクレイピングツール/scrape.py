"""
Webスクレイピング・データ収集ツール（ポートフォリオ作品 #2）

対象サイト: https://books.toscrape.com/
  スクレイピング練習用に公式に公開されているサンドボックスサイト
  （トップページに "We love being scraped!" と明記されている）。
  実案件では、このスクレイピング部分（fetch / parse）を
  顧客が指定するECサイト・求人サイト等の構造に合わせて差し替える。

収集する想定シナリオ:
  「競合ECサイトの商品ラインナップ・価格・評価を定期的に収集して
   一覧化したい」という、価格調査・競合分析系の案件を想定。

取得項目: カテゴリ / タイトル / 価格(GBP) / 評価(1-5) / 在庫有無
出力: output/books.csv

実行:
  .venv/Scripts/python.exe scrape.py [--max-pages N]
"""

import argparse
import csv
import os
import re
import time

import requests
from bs4 import BeautifulSoup

BASE_URL = "https://books.toscrape.com/"
CATALOGUE_URL = BASE_URL + "catalogue/page-{page}.html"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")

HEADERS = {"User-Agent": "PortfolioScraperBot/1.0 (+for skill demonstration)"}
REQUEST_INTERVAL_SEC = 0.5  # サイトに負荷をかけないためのレート制限

RATING_WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


def fetch_html(url: str) -> str:
    res = requests.get(url, headers=HEADERS, timeout=10)
    res.raise_for_status()
    return res.text


def parse_books_from_page(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    books = []
    for card in soup.select("article.product_pod"):
        title = card.select_one("h3 a")["title"]

        price_text = card.select_one("p.price_color").text
        price = float(re.sub(r"[^\d.]", "", price_text))

        rating_class = card.select_one("p.star-rating")["class"]
        rating_word = next((c for c in rating_class if c in RATING_WORDS), None)
        rating = RATING_WORDS.get(rating_word, None)

        in_stock = "In stock" in card.select_one("p.instock.availability").text

        books.append({
            "タイトル": title,
            "価格(GBP)": price,
            "評価": rating,
            "在庫": "あり" if in_stock else "なし",
        })
    return books


def get_total_pages(html: str) -> int:
    soup = BeautifulSoup(html, "lxml")
    current = soup.select_one("li.current")
    if not current:
        return 1
    # "Page 1 of 50" のような文字列から総ページ数を取り出す
    m = re.search(r"of\s+(\d+)", current.text)
    return int(m.group(1)) if m else 1


def scrape_all(max_pages: int | None = None) -> list[dict]:
    print("1ページ目を取得して総ページ数を確認...")
    first_html = fetch_html(CATALOGUE_URL.format(page=1))
    total_pages = get_total_pages(first_html)
    if max_pages:
        total_pages = min(total_pages, max_pages)
    print(f"  対象ページ数: {total_pages}")

    all_books = parse_books_from_page(first_html)
    print(f"  page-1: {len(all_books)}件")

    for page in range(2, total_pages + 1):
        time.sleep(REQUEST_INTERVAL_SEC)
        html = fetch_html(CATALOGUE_URL.format(page=page))
        books = parse_books_from_page(html)
        all_books.extend(books)
        print(f"  page-{page}: {len(books)}件")

    return all_books


def save_csv(books: list[dict], path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(books[0].keys()))
        writer.writeheader()
        writer.writerows(books)


def main() -> None:
    parser = argparse.ArgumentParser(description="books.toscrape.com から商品データを収集")
    parser.add_argument("--max-pages", type=int, default=5,
                         help="取得する最大ページ数（デフォルト5、全件取得は --max-pages 0）")
    args = parser.parse_args()
    max_pages = None if args.max_pages == 0 else args.max_pages

    books = scrape_all(max_pages=max_pages)
    out_path = os.path.join(OUTPUT_DIR, "books.csv")
    save_csv(books, out_path)
    print(f"完了: {len(books)}件 → {out_path}")


if __name__ == "__main__":
    main()
