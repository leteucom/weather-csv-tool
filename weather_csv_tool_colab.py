# ============================================================
# WeatherAI Lab | 気象庁CSV分析ツール
# Google Colab 版
# 気象庁「過去の気象データ・ダウンロード」のCSVを読み込み、
# 地点・年を選んで気温グラフと分析レポート（Excel/CSV/JSON）を出力します。
# 出典: 気象庁
# ============================================================

# !pip install -q japanize-matplotlib openpyxl

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import japanize_matplotlib
import json
import io
import os
import zipfile
from datetime import datetime
from google.colab import files
from IPython.display import display

OUTPUT_DIR = "weather_analysis_result"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 気象庁CSVの品質情報
quality_dict = {
    8: "正常値",
    5: "準正常値",
    4: "資料不足値",
    2: "疑問値",
    1: "欠測",
    0: "対象外",
}

print("気象庁からダウンロードしたCSVをアップロードしてください。")
uploaded = files.upload()
if not uploaded:
    raise ValueError("CSVファイルがアップロードされていません。")
filename = next(iter(uploaded))

df = pd.read_csv(
    io.BytesIO(uploaded[filename]),
    encoding="cp932",
    skiprows=2,
    header=None,
    low_memory=False,
)
if df.shape[0] < 5:
    raise ValueError("CSVの行数が不足しています。")
if df.shape[1] < 2:
    raise ValueError("CSVの列数が不足しています。")

print("\n読み込み完了")
print("ファイル名:", filename)
print("データ形状:", df.shape)

# 観測地点を取得（0行目の地点名から重複・欠損を除く）
directions = df.iloc[0, 1:].dropna().astype(str).unique().tolist()
dates = pd.to_datetime(df.iloc[4:, 0], errors="coerce")
years = sorted(dates.dropna().dt.year.unique().tolist())
if not directions:
    raise ValueError("観測地点を取得できませんでした。")
if not years:
    raise ValueError("分析可能な年月日を取得できませんでした。")

print("\n選択できる観測地点")
for i, direction_name in enumerate(directions, 1):
    print(i, direction_name)
direction_input = input("\n観測地点の番号を入力してください（空欄の場合は 1 ）：").strip()
if direction_input == "":
    direction_number = 1
    print(f"-> 未入力のため、1 ({directions[0]}) を選択しました。")
else:
    direction_number = int(direction_input)
if not 1 <= direction_number <= len(directions):
    raise ValueError("観測地点の番号が正しくありません。")
direction = directions[direction_number - 1]

print("\n選択できる年")
print(years)
year_input = input(f"\n分析したい年を入力してください（空欄の場合は最新の {years[-1]} 年）：").strip()
if year_input == "":
    year = years[-1]
    print(f"-> 未入力のため、最新の {year} 年を選択しました。")
else:
    year = int(year_input)
if year not in years:
    raise ValueError("指定した年のデータがありません。")

column = [0]  # 0列目（年月日）は必ず含める
index = [3]
for i, value in enumerate(df.iloc[0]):
    if value == direction:
        column.append(i)
for i, value in enumerate(df.iloc[:, 0]):
    parsed = pd.to_datetime(value, errors="coerce")
    if pd.notna(parsed) and parsed.year == year:
        index.append(i)

df1 = df.iloc[index, column].copy()
df1.columns = df.iloc[1, column]
df1 = df1.reset_index(drop=True)
display(df1.head())

# 品質情報チェック（正常値以外を列挙）
quality = []
for i in range(df1.shape[1]):
    if df1.iloc[0, i] == "品質情報":
        for j in range(1, df1.shape[0]):
            val = pd.to_numeric(df1.iloc[j, i], errors="coerce")
            if pd.notna(val) and int(val) in quality_dict and int(val) != 8:
                a = f"{df.iloc[0, column[i]]}の{df1.iloc[j, 0]} {df1.columns[i]}は{quality_dict[int(val)]}"
                quality.append(a)
                print(a)
if not quality:
    a = "この集計に使った値はすべて正常値です"
    quality.append(a)
    print(a)

# 均質番号チェック
num = []
for i in range(df1.shape[1]):
    if df1.iloc[0, i] == "均質番号":
        numbers = pd.to_numeric(df1.iloc[1:, i], errors="coerce").dropna().unique().astype(int)
        if len(numbers) == 1:
            b = f"{df.iloc[0, column[i]]}の均質番号はすべて{int(numbers[0])}です。"
            num.append(b)
            print(b)
        elif len(numbers) > 1:
            b = f"{df1.columns[i]}では、均質番号{numbers}が確認されました。"
            num.append(b)
            print(b)
            main_number = pd.to_numeric(df1.iloc[1:, i], errors="coerce").value_counts().idxmax()
            for number in numbers:
                if number != main_number:
                    c = f"少数派の均質番号は{int(number)}です。\n均質番号{int(number)}が出現した日付と項目："
                    num.append(c)
                    print(c)
                    rows = df1.index[pd.to_numeric(df1.iloc[:, i], errors="coerce") == number]
                    for j in rows:
                        c = f"{df1.iloc[j, 0]} {df1.columns[i]}"
                        num.append(c)
                        print(c)

average = high = low = None
for i, name in enumerate(df1.columns):
    if name == "平均気温(℃)" and average is None:
        average = i
    elif name == "最高気温(℃)" and high is None:
        high = i
    elif name == "最低気温(℃)" and low is None:
        low = i
if average is None or high is None or low is None:
    raise ValueError("平均気温・最高気温・最低気温の列が見つかりません。CSVの項目を確認してください。")

plot_df = df1.iloc[1:].copy()
x_data = pd.to_datetime(plot_df.iloc[:, 0])
y_data1 = pd.to_numeric(plot_df.iloc[:, average], errors="coerce")
y_data2 = pd.to_numeric(plot_df.iloc[:, high], errors="coerce")
y_data3 = pd.to_numeric(plot_df.iloc[:, low], errors="coerce")

plt.figure(figsize=(14, 5))
print("\n選択できる項目")
print(f"1. {df1.columns[average]}")
print(f"2. {df1.columns[high]}")
print(f"3. {df1.columns[low]}")
kind_input_str = input("\n分析したい項目を入力してください（空欄の場合はすべての項目を出力します）：").strip()
if kind_input_str == "":
    plt.plot(x_data, y_data1, label="平均気温")
    plt.plot(x_data, y_data2, label="最高気温")
    plt.plot(x_data, y_data3, label="最低気温")
else:
    kind_input = int(kind_input_str)
    if kind_input == 1:
        plt.plot(x_data, y_data1, label="平均気温")
    elif kind_input == 2:
        plt.plot(x_data, y_data2, label="最高気温")
    elif kind_input == 3:
        plt.plot(x_data, y_data3, label="最低気温")
    else:
        raise ValueError("指定した番号の選択肢がありません。")

plt.title(f"{direction} {year}年 気温変化")
plt.xlabel("日付")
plt.ylabel("気温 (℃)")
plt.grid()
plt.legend()
plt.xticks(rotation=45)
plt.tight_layout()
graph_path = os.path.join(OUTPUT_DIR, "analysis_graph.png")
plt.savefig(graph_path, dpi=300, bbox_inches="tight")
plt.show()
plt.close()

analysis_df = pd.DataFrame({"年月日": plot_df.iloc[:, 0]})
analysis_df["平均気温(℃)"] = y_data1.values
analysis_df["最高気温(℃)"] = y_data2.values
analysis_df["最低気温(℃)"] = y_data3.values

missing_results = []
for item in ["平均気温(℃)", "最高気温(℃)", "最低気温(℃)"]:
    missing_count = int(analysis_df[item].isna().sum())
    total_count = len(analysis_df)
    missing_rate = (missing_count / total_count * 100) if total_count > 0 else 0
    missing_results.append({
        "項目": item,
        "全データ数": total_count,
        "欠損数": missing_count,
        "有効データ数": total_count - missing_count,
        "欠損率(%)": round(missing_rate, 2),
    })
missing_df = pd.DataFrame(missing_results)

analysis_info = {
    "ツール名": "WeatherAI Lab 気象CSV分析ツール",
    "出典": "気象庁",
    "元ファイル": filename,
    "地点": direction,
    "分析年": year,
    "分析項目": "平均気温、最高気温、最低気温",
    "欠損処理": "欠損値を補完せずに保持",
    "分析方法": "年別時系列分析・折れ線グラフ",
    "品質情報処理": "品質番号ごとに集計",
    "均質番号処理": "番号ごとに集計",
    "欠損数": missing_df.to_dict(orient="records"),
    "品質情報": quality,
    "均質番号情報": num,
    "分析日": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
}
info_df = pd.DataFrame(list(analysis_info.items()), columns=["項目", "内容"])

csv_path = os.path.join(OUTPUT_DIR, "analysis_result.csv")
analysis_df.to_csv(csv_path, index=False, encoding="utf-8-sig")
json_path = os.path.join(OUTPUT_DIR, "analysis_info.json")
with open(json_path, "w", encoding="utf-8") as f:
    json.dump(analysis_info, f, ensure_ascii=False, indent=4)
excel_path = os.path.join(OUTPUT_DIR, "analysis_report.xlsx")
with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
    analysis_df.to_excel(writer, sheet_name="分析結果", index=False)
    info_df.to_excel(writer, sheet_name="分析条件", index=False)
    missing_df.to_excel(writer, sheet_name="欠損情報", index=False)
    from openpyxl.drawing.image import Image
    worksheet = writer.book.create_sheet("グラフ")
    worksheet.add_image(Image(graph_path), "A1")

zip_path = "WeatherAI_Lab_分析結果.zip"
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
    for path in [csv_path, json_path, graph_path, excel_path]:
        zipf.write(path, arcname=os.path.basename(path))

print("\n===============================")
print("気象データ分析が完了しました")
print("===============================")
print("分析地点:", direction)
print("分析年:", year)
print("欠損数", missing_df.to_dict(orient="records"))
print("品質情報", quality)
print("均質番号情報", num)
print("\nExcel・CSV・JSON・グラフをZIPにまとめました。")
files.download(zip_path)
