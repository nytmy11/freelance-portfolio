"""
Excel自動集計ツール（ポートフォリオ作品 #1）

input/ にある複数のExcel（店舗別・月別にバラバラ）を読み込み、
1つの集計レポート output/集計レポート.xlsx にまとめる。

出力シート:
  - 明細      : 全ファイルを縦結合した生データ（店舗・月の列を付与）
  - 商品別集計 : 商品ごとの売上・数量の合計
  - 店舗別月次 : 店舗 × 月 のクロス集計（ピボット）
さらに、店舗別売上の棒グラフを output/店舗別売上.png に保存する。

実行:
  .venv/Scripts/python.exe consolidate.py

このツールが解決する課題（発注者向けの価値）:
  毎月手作業でコピペ集計していた作業を、1コマンドで再現可能にする。
  ファイルが増えても追加設定は不要（input/ に置くだけ）。
"""

import glob
import os
import re

import matplotlib
import pandas as pd

matplotlib.use("Agg")  # GUI不要のバックエンド
import matplotlib.pyplot as plt

matplotlib.rcParams["font.family"] = ["Yu Gothic", "MS Gothic", "sans-serif"]
matplotlib.rcParams["axes.unicode_minus"] = False

BASE_DIR = os.path.dirname(__file__)
INPUT_DIR = os.path.join(BASE_DIR, "input")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

# ファイル名「売上_<店舗>_<YYYY-MM>.xlsx」から店舗名と月を取り出す
FILENAME_RE = re.compile(r"売上_(?P<store>.+?)_(?P<month>\d{4}-\d{2})")


def load_all_files() -> pd.DataFrame:
    """input/ の全Excelを読み込み、店舗・月の列を付けて縦結合する。"""
    paths = sorted(glob.glob(os.path.join(INPUT_DIR, "*.xlsx")))
    if not paths:
        raise FileNotFoundError(
            f"{INPUT_DIR} にExcelがありません。先に generate_sample_data.py を実行してください。"
        )

    frames = []
    for path in paths:
        m = FILENAME_RE.search(os.path.basename(path))
        store = m.group("store") if m else "不明"
        month = m.group("month") if m else "不明"
        df = pd.read_excel(path)
        df.insert(0, "店舗", store)
        df.insert(1, "月", month)
        frames.append(df)
        print(f"  読込: {os.path.basename(path)} ({len(df)}行)")

    combined = pd.concat(frames, ignore_index=True)
    print(f"  → 合計 {len(combined)}行 / {len(paths)}ファイル")
    return combined


def build_summaries(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """商品別・店舗別月次のサマリーを作る。"""
    by_product = (
        df.groupby("商品名", as_index=False)
        .agg(数量合計=("数量", "sum"), 売上合計=("売上", "sum"))
        .sort_values("売上合計", ascending=False)
    )
    by_store_month = df.pivot_table(
        index="店舗", columns="月", values="売上", aggfunc="sum", fill_value=0
    ).reset_index()
    return {"商品別集計": by_product, "店舗別月次": by_store_month}


def save_report(df: pd.DataFrame, summaries: dict[str, pd.DataFrame]) -> str:
    """1つのExcelに複数シートで書き出す。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(OUTPUT_DIR, "集計レポート.xlsx")
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="明細", index=False)
        for name, table in summaries.items():
            table.to_excel(writer, sheet_name=name, index=False)
    return out_path


def save_chart(df: pd.DataFrame) -> str:
    """店舗別売上の棒グラフを保存する。"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    by_store = df.groupby("店舗")["売上"].sum().sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(7, 4))
    by_store.plot(kind="bar", ax=ax, color="#4C78A8")
    ax.set_title("店舗別 売上合計")
    ax.set_ylabel("売上（円）")
    ax.set_xlabel("")
    plt.xticks(rotation=0)
    fig.tight_layout()
    out_path = os.path.join(OUTPUT_DIR, "店舗別売上.png")
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def main() -> None:
    print("Excelを集計中...")
    df = load_all_files()
    summaries = build_summaries(df)
    report_path = save_report(df, summaries)
    chart_path = save_chart(df)
    total = df["売上"].sum()
    print("完了:")
    print(f"  レポート : {report_path}")
    print(f"  グラフ   : {chart_path}")
    print(f"  総売上   : {total:,} 円")


if __name__ == "__main__":
    main()
