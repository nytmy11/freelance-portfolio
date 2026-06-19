"""
デモ用の「バラバラな生データ」を生成するスクリプト。

実案件では複数の販売システム（新システム/旧システム、店舗ごとの独自運用など）から
それぞれ異なる形式でデータが出てくることが多い。ここでは、よくある3つの
「あるある」を再現する:

  1. 注文システムA（CSV）   : 日付が DD/MM/YYYY、金額がカンマ区切り文字列、
                              重複行・顧客ID欠損あり
  2. 注文システムB（Excel） : 店舗名がコード（TKY/SJK/YOK）、注文IDが欠損する行あり、
                              返品は金額マイナスで表現
  3. 顧客マスタ（JSON）     : 顧客ID→氏名・会員区分のマスタデータ

pipeline.py がこれらを統合してDBに格納する元データとなる。
"""

import json
import os
import random

import pandas as pd

random.seed(7)

INPUT_DIR = os.path.join(os.path.dirname(__file__), "input")
os.makedirs(INPUT_DIR, exist_ok=True)

CUSTOMER_IDS = [f"C{i:04d}" for i in range(1, 31)]
STORE_CODE_MAP_INTERNAL = {"渋谷店": "TKY", "新宿店": "SJK", "横浜店": "YOK"}


def build_system_a() -> pd.DataFrame:
    """注文システムA: CSV。日付DD/MM/YYYY、金額が文字列、重複・欠損あり。"""
    rows = []
    for i in range(1, 121):
        order_id = f"A{i:05d}"
        day, month, year = random.randint(1, 28), random.randint(1, 12), 2024
        cust = random.choice(CUSTOMER_IDS) if random.random() > 0.08 else ""  # 8%は顧客ID欠損
        amount = random.randint(800, 15000)
        store = random.choice(list(STORE_CODE_MAP_INTERNAL.keys()))
        rows.append({
            "注文ID": order_id,
            "注文日": f"{day:02d}/{month:02d}/{year}",
            "顧客ID": cust,
            "金額": f"{amount:,}",  # "12,800" のようなカンマ区切り文字列
            "店舗": store,
        })

    # 重複行（同じ注文IDがそのまま二重に抽出されたケース）を数件混ぜる
    rows.extend(random.sample(rows, 5))

    df = pd.DataFrame(rows)
    path = os.path.join(INPUT_DIR, "orders_system_a.csv")
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"  作成: {os.path.basename(path)} ({len(df)}行)")
    return df


def build_system_b() -> pd.DataFrame:
    """注文システムB: Excel。店舗コード、注文ID欠損あり、返品はマイナス金額。"""
    rows = []
    for i in range(1, 101):
        order_id = f"B{i:05d}" if random.random() > 0.04 else None  # 4%は注文ID欠損
        cust = random.choice(CUSTOMER_IDS)
        is_refund = random.random() < 0.06  # 6%は返品
        amount = -random.randint(500, 8000) if is_refund else random.randint(500, 12000)
        store_code = random.choice(list(STORE_CODE_MAP_INTERNAL.values()))
        rows.append({
            "OrderID": order_id,
            "OrderDate": f"2024-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}",
            "CustomerCode": cust,
            "Amount": amount,
            "StoreCode": store_code,
        })
    df = pd.DataFrame(rows)
    path = os.path.join(INPUT_DIR, "orders_system_b.xlsx")
    df.to_excel(path, index=False)
    print(f"  作成: {os.path.basename(path)} ({len(df)}行)")
    return df


def build_customer_master() -> None:
    """顧客マスタ: JSON。顧客ID -> 氏名・会員区分。"""
    segments = ["VIP", "レギュラー", "新規"]
    master = {
        cid: {"氏名": f"顧客{cid[1:]}", "会員区分": random.choice(segments)}
        for cid in CUSTOMER_IDS
    }
    path = os.path.join(INPUT_DIR, "customers_master.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(master, f, ensure_ascii=False, indent=2)
    print(f"  作成: {os.path.basename(path)} ({len(master)}件)")


def main() -> None:
    print("バラバラな生データを生成中...")
    build_system_a()
    build_system_b()
    build_customer_master()
    print(f"完了: {INPUT_DIR}")


if __name__ == "__main__":
    main()
