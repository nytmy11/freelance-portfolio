"""
需要予測モデル（ポートフォリオ作品 #3）

input/daily_sales.csv（日付・売上数量）を学習データとして、
  1. 特徴量設計（曜日・月・移動平均・ラグ特徴量）
  2. 時系列を考慮した学習/検証分割（直近60日をホールドアウト）
  3. ベースライン（7日前の値で予測する単純予測）とモデルの比較評価
  4. 直近30日先までの将来予測
を行う。

「当てっぽうの感覚」ではなく「過去データから根拠を持って先を読む」ことが
できる、というのが本ツールの訴求ポイント。発注者向けには
  - 欠品・過剰在庫の削減
  - 発注・シフト計画の精度向上
に直結する、という説明をする。

実行:
  .venv/Scripts/python.exe forecast.py
"""

import os

import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_absolute_percentage_error, root_mean_squared_error

matplotlib.use("Agg")
import matplotlib.pyplot as plt

matplotlib.rcParams["font.family"] = ["Yu Gothic", "MS Gothic", "sans-serif"]
matplotlib.rcParams["axes.unicode_minus"] = False

BASE_DIR = os.path.dirname(__file__)
INPUT_PATH = os.path.join(BASE_DIR, "input", "daily_sales.csv")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

TEST_DAYS = 60       # 直近60日をホールドアウト（評価用）
FUTURE_DAYS = 30      # 将来予測する日数
LAG_DAYS = (1, 7, 14, 28)
ROLLING_WINDOWS = (7, 28)

FEATURE_COLS = (
    ["曜日", "月", "月初フラグ"]
    + [f"lag_{d}" for d in LAG_DAYS]
    + [f"rolling_mean_{w}" for w in ROLLING_WINDOWS]
)
TARGET_COL = "売上数量"


def load_data() -> pd.DataFrame:
    if not os.path.exists(INPUT_PATH):
        raise FileNotFoundError(
            f"{INPUT_PATH} がありません。先に generate_sample_data.py を実行してください。"
        )
    df = pd.read_csv(INPUT_PATH, parse_dates=["日付"])
    return df.sort_values("日付").reset_index(drop=True)


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    """日付特徴量・ラグ特徴量・移動平均特徴量を付与する。"""
    df = df.copy()
    df["曜日"] = df["日付"].dt.dayofweek
    df["月"] = df["日付"].dt.month
    df["月初フラグ"] = (df["日付"].dt.day <= 2).astype(int)

    for d in LAG_DAYS:
        df[f"lag_{d}"] = df[TARGET_COL].shift(d)
    for w in ROLLING_WINDOWS:
        df[f"rolling_mean_{w}"] = df[TARGET_COL].shift(1).rolling(w).mean()

    return df


def time_based_split(df: pd.DataFrame, test_days: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = df.dropna(subset=FEATURE_COLS).reset_index(drop=True)
    train = df.iloc[:-test_days]
    test = df.iloc[-test_days:]
    return train, test


def evaluate(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    return {
        "MAE": mean_absolute_error(y_true, y_pred),
        "RMSE": root_mean_squared_error(y_true, y_pred),
        "MAPE(%)": mean_absolute_percentage_error(y_true, y_pred) * 100,
    }


def run_backtest(df_featured: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """直近60日をホールドアウトし、ベースラインとモデルを比較する。"""
    train, test = time_based_split(df_featured, TEST_DAYS)

    model = RandomForestRegressor(n_estimators=300, max_depth=8, random_state=42)
    model.fit(train[FEATURE_COLS], train[TARGET_COL])

    test = test.copy()
    test["モデル予測"] = model.predict(test[FEATURE_COLS])
    test["ベースライン予測"] = test["lag_7"]  # 「7日前と同じ」という単純予測

    metrics = {
        "ベースライン（7日前と同値）": evaluate(test[TARGET_COL], test["ベースライン予測"]),
        "モデル（RandomForest）": evaluate(test[TARGET_COL], test["モデル予測"]),
    }
    return test, metrics


def forecast_future(df_featured: pd.DataFrame, days: int) -> pd.DataFrame:
    """全データで再学習し、未来 N 日を1日ずつ逐次予測する。"""
    full = df_featured.dropna(subset=FEATURE_COLS).reset_index(drop=True)
    model = RandomForestRegressor(n_estimators=300, max_depth=8, random_state=42)
    model.fit(full[FEATURE_COLS], full[TARGET_COL])

    history = df_featured[["日付", TARGET_COL]].copy()
    future_rows = []
    last_date = history["日付"].max()

    for i in range(1, days + 1):
        next_date = last_date + pd.Timedelta(days=i)
        row = {
            "日付": next_date,
            "曜日": next_date.dayofweek,
            "月": next_date.month,
            "月初フラグ": int(next_date.day <= 2),
        }
        for d in LAG_DAYS:
            ref_date = next_date - pd.Timedelta(days=d)
            row[f"lag_{d}"] = history.loc[history["日付"] == ref_date, TARGET_COL].squeeze()
        for w in ROLLING_WINDOWS:
            window_vals = history[history["日付"] < next_date].tail(w)[TARGET_COL]
            row[f"rolling_mean_{w}"] = window_vals.mean()

        x = pd.DataFrame([row])[FEATURE_COLS]
        pred = float(model.predict(x)[0])
        row[TARGET_COL] = pred
        future_rows.append(row)
        history = pd.concat([history, pd.DataFrame([{"日付": next_date, TARGET_COL: pred}])],
                             ignore_index=True)

    future_df = pd.DataFrame(future_rows)[["日付", TARGET_COL]]
    future_df = future_df.rename(columns={TARGET_COL: "予測売上数量"})
    return future_df


def save_report(test: pd.DataFrame, metrics: dict, future_df: pd.DataFrame) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(OUTPUT_DIR, "forecast_report.xlsx")

    metrics_df = pd.DataFrame(metrics).T.round(2)
    metrics_df.index.name = "手法"

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        metrics_df.to_excel(writer, sheet_name="評価指標")
        test[["日付", TARGET_COL, "ベースライン予測", "モデル予測"]].to_excel(
            writer, sheet_name="検証期間の予測詳細", index=False
        )
        future_df.to_excel(writer, sheet_name="将来30日予測", index=False)

    return out_path


def save_charts(df_history: pd.DataFrame, test: pd.DataFrame, future_df: pd.DataFrame) -> list[str]:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    paths = []

    # 検証期間: 実績 vs ベースライン vs モデル
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(test["日付"], test[TARGET_COL], label="実績", color="black", linewidth=1.5)
    ax.plot(test["日付"], test["ベースライン予測"], label="ベースライン", linestyle="--", color="#999999")
    ax.plot(test["日付"], test["モデル予測"], label="モデル予測", color="#4C78A8")
    ax.set_title(f"検証期間（直近{TEST_DAYS}日）: 実績 vs 予測")
    ax.set_ylabel("売上数量")
    ax.legend()
    fig.tight_layout()
    p1 = os.path.join(OUTPUT_DIR, "検証期間_実績vs予測.png")
    fig.savefig(p1, dpi=120)
    plt.close(fig)
    paths.append(p1)

    # 直近90日の実績 + 将来30日予測
    recent = df_history.tail(90)
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(recent["日付"], recent[TARGET_COL], label="実績", color="black", linewidth=1.5)
    ax.plot(future_df["日付"], future_df["予測売上数量"], label=f"将来{FUTURE_DAYS}日予測",
             color="#F58518", linestyle="--")
    ax.axvline(df_history["日付"].max(), color="gray", linewidth=0.8)
    ax.set_title("直近の実績と将来予測")
    ax.set_ylabel("売上数量")
    ax.legend()
    fig.tight_layout()
    p2 = os.path.join(OUTPUT_DIR, "将来予測.png")
    fig.savefig(p2, dpi=120)
    plt.close(fig)
    paths.append(p2)

    return paths


def main() -> None:
    print("データを読み込み、特徴量を作成中...")
    df = load_data()
    df_featured = add_features(df)

    print(f"検証用バックテストを実行中（直近{TEST_DAYS}日をホールドアウト）...")
    test, metrics = run_backtest(df_featured)

    print("評価指標:")
    for method, m in metrics.items():
        print(f"  {method}: MAE={m['MAE']:.2f}  RMSE={m['RMSE']:.2f}  MAPE={m['MAPE(%)']:.1f}%")

    print(f"将来{FUTURE_DAYS}日の予測を作成中...")
    future_df = forecast_future(df_featured, FUTURE_DAYS)

    report_path = save_report(test, metrics, future_df)
    chart_paths = save_charts(df, test, future_df)

    print("完了:")
    print(f"  レポート: {report_path}")
    for p in chart_paths:
        print(f"  グラフ  : {p}")


if __name__ == "__main__":
    main()
