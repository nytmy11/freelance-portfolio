"""
デモ用の日次売上データ（時系列）を生成するスクリプト。

実案件では顧客のPOS/受注データが渡される想定。ここでは
  - 緩やかな成長トレンド
  - 週内の曲線（週末に強い）
  - 年間の季節性（夏・年末に強い）
  - 月初・祝日的なスパイク
  - ランダムノイズ
を持つ約2年分のデータを再現し、forecast.py の効果を体感できるようにする。
"""

import os

import numpy as np
import pandas as pd

np.random.seed(42)

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "input")
os.makedirs(OUTPUT_DIR, exist_ok=True)

N_DAYS = 730  # 約2年分
START_DATE = "2024-01-01"


def main() -> None:
    dates = pd.date_range(START_DATE, periods=N_DAYS, freq="D")
    t = np.arange(N_DAYS)

    trend = 200 + t * 0.15  # 緩やかな成長
    weekly = 30 * (dates.dayofweek >= 5).astype(float)  # 週末に強い
    yearly = 40 * np.sin(2 * np.pi * (dates.dayofyear / 365.25) - np.pi / 2) + 40
    month_start_spike = np.where(dates.day <= 2, 25, 0)  # 月初セール想定
    noise = np.random.normal(0, 15, N_DAYS)

    sales = trend + weekly + yearly + month_start_spike + noise
    sales = np.clip(sales, 0, None).round().astype(int)

    df = pd.DataFrame({"日付": dates, "売上数量": sales})
    out_path = os.path.join(OUTPUT_DIR, "daily_sales.csv")
    df.to_csv(out_path, index=False, encoding="utf-8-sig")
    print(f"完了: {out_path} ({len(df)}行, {dates.min().date()}〜{dates.max().date()})")


if __name__ == "__main__":
    main()
