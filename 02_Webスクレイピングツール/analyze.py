"""
収集データの分析・可視化（ポートフォリオ作品 #2 後半）

scrape.py が出力した output/books.csv を読み込み、
  - 評価(星の数)別の件数・平均価格
  - 価格帯のヒストグラム
  - 評価 × 価格帯の関係（散布図）
をまとめて output/analysis.xlsx と output/価格分布.png に出力する。

データを集めるだけでなく「集めたデータから何が言えるか」まで
提供できることを示すための、データサイエンティスト向けの一手間。

実行:
  .venv/Scripts/python.exe analyze.py
"""

import os

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

matplotlib.rcParams["font.family"] = ["Yu Gothic", "MS Gothic", "sans-serif"]
matplotlib.rcParams["axes.unicode_minus"] = False

BASE_DIR = os.path.dirname(__file__)
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
CSV_PATH = os.path.join(OUTPUT_DIR, "books.csv")


def load_data() -> pd.DataFrame:
    if not os.path.exists(CSV_PATH):
        raise FileNotFoundError(
            f"{CSV_PATH} がありません。先に scrape.py を実行してください。"
        )
    return pd.read_csv(CSV_PATH, encoding="utf-8-sig")


def build_summary(df: pd.DataFrame) -> pd.DataFrame:
    summary = (
        df.groupby("評価", as_index=False)
        .agg(件数=("タイトル", "count"), 平均価格GBP=("価格(GBP)", "mean"))
        .sort_values("評価")
    )
    summary["平均価格GBP"] = summary["平均価格GBP"].round(2)
    return summary


def save_charts(df: pd.DataFrame) -> str:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))

    axes[0].hist(df["価格(GBP)"], bins=15, color="#4C78A8", edgecolor="white")
    axes[0].set_title("価格分布")
    axes[0].set_xlabel("価格（GBP）")
    axes[0].set_ylabel("件数")

    by_rating = df.groupby("評価")["価格(GBP)"].mean()
    axes[1].bar(by_rating.index.astype(str), by_rating.values, color="#F58518")
    axes[1].set_title("評価別 平均価格")
    axes[1].set_xlabel("評価（星の数）")
    axes[1].set_ylabel("平均価格（GBP）")

    fig.tight_layout()
    out_path = os.path.join(OUTPUT_DIR, "価格分布.png")
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def save_excel(df: pd.DataFrame, summary: pd.DataFrame) -> str:
    out_path = os.path.join(OUTPUT_DIR, "analysis.xlsx")
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="収集データ", index=False)
        summary.to_excel(writer, sheet_name="評価別サマリー", index=False)
    return out_path


def main() -> None:
    print("収集データを分析中...")
    df = load_data()
    summary = build_summary(df)
    excel_path = save_excel(df, summary)
    chart_path = save_charts(df)

    print("評価別サマリー:")
    print(summary.to_string(index=False))
    print("完了:")
    print(f"  Excel  : {excel_path}")
    print(f"  グラフ : {chart_path}")


if __name__ == "__main__":
    main()
