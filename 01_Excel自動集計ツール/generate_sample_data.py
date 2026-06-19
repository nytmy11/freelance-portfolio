"""
デモ用のサンプルExcelを生成するスクリプト。

実案件では顧客から「店舗ごと・月ごとにバラバラのExcel」が渡される想定。
ここでは、その「バラバラな入力」を再現して input/ に出力する。
ポートフォリオ閲覧者が consolidate.py の効果を体感できるようにするためのもの。
"""

import os
import random
from datetime import date

import pandas as pd

random.seed(42)

INPUT_DIR = os.path.join(os.path.dirname(__file__), "input")
os.makedirs(INPUT_DIR, exist_ok=True)

STORES = ["渋谷店", "新宿店", "横浜店"]
PRODUCTS = ["コーヒー", "紅茶", "ケーキ", "サンドイッチ", "サラダ"]
MONTHS = ["2024-01", "2024-02", "2024-03"]


def make_one_file(store: str, month: str) -> None:
    rows = []
    for _ in range(random.randint(20, 40)):
        product = random.choice(PRODUCTS)
        qty = random.randint(1, 15)
        unit_price = {"コーヒー": 480, "紅茶": 450, "ケーキ": 620,
                      "サンドイッチ": 580, "サラダ": 540}[product]
        rows.append({
            "日付": f"{month}-{random.randint(1, 28):02d}",
            "商品名": product,
            "数量": qty,
            "単価": unit_price,
            "売上": qty * unit_price,
        })
    df = pd.DataFrame(rows)
    path = os.path.join(INPUT_DIR, f"売上_{store}_{month}.xlsx")
    df.to_excel(path, index=False, sheet_name="売上")
    print(f"  作成: {os.path.basename(path)} ({len(df)}行)")


def main() -> None:
    print("サンプルExcelを生成中...")
    for store in STORES:
        for month in MONTHS:
            make_one_file(store, month)
    print(f"完了: {INPUT_DIR} に {len(STORES) * len(MONTHS)} ファイル")


if __name__ == "__main__":
    main()
