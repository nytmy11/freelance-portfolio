"""
データ基盤ETLパイプライン（ポートフォリオ作品 #4）

複数システムに分散した「形式の異なる」注文データ（CSV / Excel / JSON）を
  1. 抽出（Extract）
  2. 形式統一・クレンジング・品質チェック（Transform）
  3. 顧客マスタで補完してDBに格納（Load）
する、データ基盤の最小サンプル。

実案件でよくある「あるある」への対応:
  - 日付形式の違い（DD/MM/YYYY と YYYY-MM-DD）
  - 金額がカンマ区切り文字列になっている
  - 店舗が名称とコードで別管理されている → マッピングで統一
  - 重複行・欠損行 → 検知してログに残し、除去
  - 返品（マイナス金額） → 削除せず「返品」として識別を残す

何度実行しても同じ結果になる（=再実行安全）ように、DBへの書き込みは
都度テーブルを作り直す方式にしている。

実行:
  .venv/Scripts/python.exe pipeline.py
"""

import json
import logging
import os
import sqlite3
from datetime import datetime

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

matplotlib.rcParams["font.family"] = ["Yu Gothic", "MS Gothic", "sans-serif"]
matplotlib.rcParams["axes.unicode_minus"] = False

# --- ログ設定 -----------------------------------------------------------
BASE_DIR = os.path.dirname(__file__)
LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
log_path = os.path.join(LOG_DIR, f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(log_path, encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

# --- パス・マッピング定義 -------------------------------------------------
INPUT_DIR = os.path.join(BASE_DIR, "input")
DATA_DIR = os.path.join(BASE_DIR, "data")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
DB_PATH = os.path.join(DATA_DIR, "warehouse.db")

STORE_CODE_TO_NAME = {"TKY": "渋谷店", "SJK": "新宿店", "YOK": "横浜店"}

COMMON_COLUMNS = ["order_id", "order_date", "customer_id", "amount", "store", "is_refund", "source_system"]


def extract_system_a() -> pd.DataFrame:
    path = os.path.join(INPUT_DIR, "orders_system_a.csv")
    df = pd.read_csv(path, dtype=str)
    logger.info(f"システムA抽出: {os.path.basename(path)} {len(df)}行")
    return df


def extract_system_b() -> pd.DataFrame:
    path = os.path.join(INPUT_DIR, "orders_system_b.xlsx")
    df = pd.read_excel(path)
    logger.info(f"システムB抽出: {os.path.basename(path)} {len(df)}行")
    return df


def extract_customer_master() -> pd.DataFrame:
    path = os.path.join(INPUT_DIR, "customers_master.json")
    with open(path, encoding="utf-8") as f:
        master = json.load(f)
    df = pd.DataFrame([
        {"customer_id": cid, "customer_name": v["氏名"], "segment": v["会員区分"]}
        for cid, v in master.items()
    ])
    logger.info(f"顧客マスタ抽出: {os.path.basename(path)} {len(df)}件")
    return df


def transform_system_a(df: pd.DataFrame) -> pd.DataFrame:
    """日付DD/MM/YYYY・カンマ区切り金額・重複行・顧客ID欠損に対応する。"""
    before = len(df)
    df = df.drop_duplicates(subset=["注文ID"]).copy()
    removed = before - len(df)
    if removed:
        logger.warning(f"システムA: 重複行を{removed}件除去")

    df["order_id"] = "A-" + df["注文ID"]
    df["order_date"] = pd.to_datetime(df["注文日"], format="%d/%m/%Y")
    df["amount"] = df["金額"].str.replace(",", "", regex=False).astype(int)
    df["store"] = df["店舗"]

    missing_cust = df["顧客ID"].isna() | (df["顧客ID"].str.strip() == "")
    if missing_cust.sum():
        logger.warning(f"システムA: 顧客ID欠損を{missing_cust.sum()}件検出 → UNKNOWN扱い")
    df["customer_id"] = df["顧客ID"].where(~missing_cust, "UNKNOWN")

    df["is_refund"] = False
    df["source_system"] = "system_a"
    return df[COMMON_COLUMNS]


def transform_system_b(df: pd.DataFrame) -> pd.DataFrame:
    """注文ID欠損行の除去・店舗コードのマッピング・返品の識別を行う。"""
    before = len(df)
    df = df.dropna(subset=["OrderID"]).copy()
    removed = before - len(df)
    if removed:
        logger.warning(f"システムB: 注文ID欠損行を{removed}件除去")

    df["order_id"] = "B-" + df["OrderID"]
    df["order_date"] = pd.to_datetime(df["OrderDate"], format="%Y-%m-%d")
    df["amount"] = df["Amount"].astype(int)
    df["store"] = df["StoreCode"].map(STORE_CODE_TO_NAME)
    df["customer_id"] = df["CustomerCode"]

    df["is_refund"] = df["amount"] < 0
    refund_count = df["is_refund"].sum()
    if refund_count:
        logger.info(f"システムB: 返品データを{refund_count}件検出（削除せず is_refund=True として保持）")

    df["source_system"] = "system_b"
    return df[COMMON_COLUMNS]


def enrich_with_customer_master(orders: pd.DataFrame, customers: pd.DataFrame) -> pd.DataFrame:
    merged = orders.merge(customers, on="customer_id", how="left")
    unmatched = merged["customer_name"].isna().sum()
    if unmatched:
        logger.warning(f"顧客マスタに該当なし: {unmatched}件 → 氏名不明として保持")
    merged["customer_name"] = merged["customer_name"].fillna("不明")
    merged["segment"] = merged["segment"].fillna("不明")
    return merged


def load_to_sqlite(fact_orders: pd.DataFrame, dim_customers: pd.DataFrame) -> None:
    """SQLiteに格納する。テーブルは毎回作り直すため再実行しても結果は安定する。"""
    os.makedirs(DATA_DIR, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        fact_orders.to_sql("fact_orders", conn, if_exists="replace", index=False)
        dim_customers.to_sql("dim_customers", conn, if_exists="replace", index=False)
    logger.info(f"DB格納完了: {DB_PATH} (fact_orders={len(fact_orders)}行, dim_customers={len(dim_customers)}行)")


def save_quality_report(fact_orders: pd.DataFrame, stats: dict) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(OUTPUT_DIR, "dq_report.xlsx")

    stats_df = pd.DataFrame(stats.items(), columns=["項目", "件数"])
    by_store = fact_orders.groupby("store", as_index=False).agg(
        件数=("order_id", "count"), 売上合計=("amount", "sum")
    )

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        stats_df.to_excel(writer, sheet_name="データ品質サマリー", index=False)
        by_store.to_excel(writer, sheet_name="店舗別集計", index=False)
        fact_orders.to_excel(writer, sheet_name="統合後データ", index=False)

    return out_path


def save_chart(fact_orders: pd.DataFrame) -> str:
    """店舗別の注文件数・売上合計の棒グラフを保存する。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    by_store = fact_orders.groupby("store").agg(件数=("order_id", "count"), 売上合計=("amount", "sum"))

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    by_store["件数"].plot(kind="bar", ax=axes[0], color="#4C78A8")
    axes[0].set_title("店舗別 統合後の注文件数")
    axes[0].set_xlabel("")

    by_store["売上合計"].plot(kind="bar", ax=axes[1], color="#F58518")
    axes[1].set_title("店舗別 売上合計")
    axes[1].set_xlabel("")

    fig.tight_layout()
    out_path = os.path.join(OUTPUT_DIR, "店舗別集計.png")
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def main() -> None:
    logger.info("ETLパイプライン開始")

    raw_a = extract_system_a()
    raw_b = extract_system_b()
    customers = extract_customer_master()

    orders_a = transform_system_a(raw_a)
    orders_b = transform_system_b(raw_b)
    fact_orders = pd.concat([orders_a, orders_b], ignore_index=True)
    fact_orders = enrich_with_customer_master(fact_orders, customers)

    load_to_sqlite(fact_orders, customers)

    stats = {
        "システムA 抽出行数": len(raw_a),
        "システムB 抽出行数": len(raw_b),
        "統合後の注文件数": len(fact_orders),
        "返品件数": int(fact_orders["is_refund"].sum()),
        "顧客ID不明件数": int((fact_orders["customer_id"] == "UNKNOWN").sum()),
    }
    report_path = save_quality_report(fact_orders, stats)
    chart_path = save_chart(fact_orders)

    logger.info(f"データ品質サマリー: {stats}")
    logger.info(f"レポート出力: {report_path}")
    logger.info(f"グラフ出力: {chart_path}")
    logger.info("ETLパイプライン完了")


if __name__ == "__main__":
    main()
