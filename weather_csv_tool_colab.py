# =============================================================
# WeatherAI Lab | 気象庁CSV分析ツール
# Google Colab
# =============================================================

!pip install -q japanize-matplotlib openpyxl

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

quality_dict = {
    8: "正常値",
    5: "準正常値",
    4: "資料不足値",
    2: "疑問値",
    1: "欠測",
    0: "対象外"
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
    low_memory=False
)

if df.shape[0] < 5:
    raise ValueError("CSVの行数が不足しています。")

if df.shape[1] < 2:
    raise ValueError("CSVの列数が不足しています。")

print("\n読み込み完了")
print("ファイル名:", filename)
print("データ形状:", df.shape)

# 観測地点を取得（0行目の都市名から重複・欠損を除く）
directions = df.iloc[0, 1:].dropna().astype(str).str.strip()
directions = directions[directions != ""].unique().tolist()

date_series = pd.to_datetime(df.iloc[4:, 0], errors="coerce")
years = sorted(date_series.dropna().dt.year.unique().tolist())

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

column = [0] # 0列目（年月日）は必ず含める
index_rows = [3]  # 列ヘッダー用

# 観測地点に該当する列番号（位置）を取得
for i, value in enumerate(df.iloc[0]):
    if pd.notna(value) and str(value).strip() == direction:
        if i != 0:
            column.append(i)

# 指定した年に該当する行番号（位置）を取得
for i, value in enumerate(df.iloc[:, 0]):
    if pd.to_datetime(value, errors="coerce").year == year:
        index_rows.append(i)

# iloc を使用して、行番号 and 列番号でデータを抽出
df1 = df.iloc[index_rows, column].copy()

# 1行目にある「年月日」「平均気温(℃)」などのヘッダーを列名として設定
df1.columns = df.iloc[1, column]
df1 = df1.reset_index(drop=True)

display(df1.head())

n = 0
quality = []
quality_records = []
for i in range(df1.shape[1]):
    if str(df1.iloc[0, i]).strip() == "品質情報":
      item_name = df1.columns[i]
      for j in range(df1.shape[0]):
        val = pd.to_numeric(df1.iloc[j, i], errors="coerce")
        if pd.isna(val):
            continue
        code = int(val)
        description = quality_dict.get(code, "未定義の品質番号")
        date = df1.iloc[j, 0]

        # 全品質情報を保存
        quality_records.append({
            "年月日": date,
            "項目": item_name,
            "品質番号": code,
            "品質内容": description
        })

        # 正常値以外を文章で記録
        if code != 8:
            n += 1
            a = f"{direction}の{date}の{item_name}は{description}"
            quality.append(a)

quality_df = pd.DataFrame(quality_records)

if n == 0:
  a = '品質情報に異常値は確認されませんでした。'
  quality.append(a)

num = []
homogeneity_records = []
for i in range(df1.shape[1]):
    if df1.iloc[0, i] == "均質番号":
        item_name = df1.columns[i]
        values = pd.to_numeric(df1.iloc[1:, i], errors="coerce")
        numbers = sorted(values.dropna().unique().astype(int).tolist())
        if len(numbers) == 1:
            b = f'{df.iloc[0, column[i]]}の均質番号はすべて{int(numbers[0])}です。'
            num.append(b)
        else:
            b = f"{df1.columns[i]}では、均質番号{numbers}が確認されました。"
            num.append(b)

            if not numbers:
                 continue

            # 少数派の均質番号の日付を表示
            for number in numbers:
                if number != numbers[-1]:
                    c = f"少数派の均質番号は{int(number)}です。\n均質番号{int(number)}が出現した日付と項目："
                    num.append(c)
                    rows = df1.index[pd.to_numeric(df1.iloc[:, i], errors="coerce") == number]
                    for j in rows:
                        date = df1.iloc[j, 0]
                        c = f"{date} {df1.columns[i]}"
                        num.append(c)

        for j, value in enumerate(values, start=1):
            if pd.isna(value):
                continue
            homogeneity_records.append({
                "年月日": df1.iloc[j, 0],
                "項目": item_name,
                "均質番号": int(value)
            })

homogeneity_df = pd.DataFrame(homogeneity_records)

average = None
high = None
low = None

# 各項目名に合致する列インデックスを検索
for i, name in enumerate(df1.columns):
    if name == "平均気温(℃)" and average is None:
        average = i
    elif name == "最高気温(℃)" and high is None:
        high = i
    elif name == "最低気温(℃)" and low is None:
        low = i

required_columns = {
    "平均気温(℃)": average,
    "最高気温(℃)": high,
    "最低気温(℃)": low
}

missing_columns = []
for name, idx in required_columns.items():
    if idx is None:
        missing_columns.append(name)

if missing_columns:
    raise ValueError(f"必要な気温データがありません：{', '.join(missing_columns)}")

# メタデータ(0行目)を除いたデータ部分をプロット対象とする
plot_df = df1.iloc[1:].copy()

x_data = pd.to_datetime(plot_df.iloc[:, 0])
y_data1 = pd.to_numeric(plot_df.iloc[:, average], errors='coerce')
y_data2 = pd.to_numeric(plot_df.iloc[:, high], errors='coerce')
y_data3 = pd.to_numeric(plot_df.iloc[:, low], errors='coerce')

plt.figure(figsize=(14, 5))

print("\n選択できる項目")
print(f"1. {df1.columns[average]}")
print(f"2. {df1.columns[high]}")
print(f"3. {df1.columns[low]}")

kind_input_str = input(f"\n分析したい項目を入力してください（空欄の場合はすべての項目を出力します）：").strip()
analysis_items = "平均気温、最高気温、最低気温"
if kind_input_str == "":
      plt.plot(x_data, y_data1, label="平均気温")
      plt.plot(x_data, y_data2, label="最高気温")
      plt.plot(x_data, y_data3, label="最低気温")
else:
    kind_input = int(kind_input_str)
    if kind_input == 1:
          plt.plot(x_data, y_data1, label="平均気温")
          analysis_items = "平均気温"
    elif kind_input == 2:
          plt.plot(x_data, y_data2, label="最高気温")
          analysis_items = "最高気温"
    elif kind_input == 3:
          plt.plot(x_data, y_data3, label="最低気温")
          analysis_items = "最低気温"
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

# 分析対象データの定義
analysis_df = pd.DataFrame({
    "年月日": x_data,
    "平均気温(℃)": y_data1,
    "最高気温(℃)": y_data2,
    "最低気温(℃)": y_data3
})

# 欠損数の計算
missing_results = []
for item in ["平均気温(℃)", "最高気温(℃)", "最低気温(℃)"]:
    missing_count = int(analysis_df[item].isna().sum())
    total_count = len(analysis_df)
    if total_count <= 0:
        missing_rate = 0
    else:
        missing_rate = (missing_count / total_count * 100)
    missing_results.append({
        "項目": item,
        "全データ数": total_count,
        "欠損数": missing_count,
        "有効データ数": total_count - missing_count,
        "欠損率(%)": round(missing_rate, 2)
    })

missing_df = pd.DataFrame(missing_results)

# 連続日数の算出関数 (シンプルなロジックへリファクタリング)
def get_max_consecutive_days(series_bool):
    return int(series_bool.groupby((~series_bool).cumsum()).sum().max())

# 月平均気温を用いた最暖月・最寒月気温の差（気温の年較差）の算出
monthly_avg = analysis_df.groupby(analysis_df["年月日"].dt.month)["平均気温(℃)"].mean()
annual_range_of_temp = monthly_avg.max() - monthly_avg.min() if not monthly_avg.empty else np.nan

annual_results = {
    "年": year,
    "年平均気温": analysis_df["平均気温(℃)"].mean(),
    "最高気温の年間最高値": analysis_df["最高気温(℃)"].max(),
    "最低気温の年間最低値": analysis_df["最低気温(℃)"].min(),
    "夏日の日数": int((analysis_df["最高気温(℃)"] >= 25).sum()),
    "真夏日の日数": int((analysis_df["最高気温(℃)"] >= 30).sum()),
    "猛暑日の日数": int((analysis_df["最高気温(℃)"] >= 35).sum()),
    "酷暑日の日数": int((analysis_df["最高気温(℃)"] >= 40).sum()),
    "熱帯夜相当の日数": int((analysis_df["最低気温(℃)"] >= 25).sum()),
    "冬日の日数": int((analysis_df["最低気温(℃)"] < 0).sum()),
    "真冬日の日数": int((analysis_df["最高気温(℃)"] < 0).sum()),
    "平均気温日較差": analysis_df["最高気温(℃)"].mean() - analysis_df["最低気温(℃)"].mean(),
    "最大気温日較差": (analysis_df["最高気温(℃)"] - analysis_df["最低気温(℃)"]).max(),
    "気温の年較差": annual_range_of_temp,
    "連続猛暑日": get_max_consecutive_days(analysis_df["最高気温(℃)"] >= 35),
    "連続真夏日": get_max_consecutive_days(analysis_df["最高気温(℃)"] >= 30),
    "連続冬日": get_max_consecutive_days(analysis_df["最低気温(℃)"] < 0),
    "気温の標準偏差": analysis_df["平均気温(℃)"].std(ddof=0)
}

# DataFrameに変換
annual_df = pd.DataFrame(list(annual_results.items()), columns=["項目", "値"])

# 品質情報と均質番号情報
quality_text = "\n".join(quality)
homogeneity_text = "\n".join(num)

# 分析条件
analysis_info = {
    "ツール名": "WeatherAI Lab 気象CSV分析ツール",
    "出典": "気象庁",
    "元ファイル": filename,
    "地点": direction,
    "分析年": year,
    "分析項目": analysis_items,
    "欠損処理": "欠損値を補完せずに保持",
    "分析方法": "年別時系列分析・折れ線グラフ",
    "品質情報処理": "品質番号ごとに集計",
    "均質番号処理": "番号ごとに集計",
    "品質情報": quality_text,
    "均質番号情報": homogeneity_text,
    "分析日": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
}

info_df = pd.DataFrame(
    list(analysis_info.items()),
    columns=["項目", "内容"]
)

csv_path = os.path.join(OUTPUT_DIR, "analysis_result.csv")
analysis_df.to_csv(csv_path, index=False, encoding="utf-8-sig")

json_path = os.path.join(OUTPUT_DIR, "analysis_info.json")
with open(json_path, "w", encoding="utf-8") as f:
    json.dump(analysis_info, f, ensure_ascii=False, indent=4, default=str)
    json.dump(missing_df.to_dict(orient="records"), f, ensure_ascii=False, indent=4, default=str)
    json.dump(annual_df.to_dict(orient="records"), f, ensure_ascii=False, indent=4, default=str)

excel_path = os.path.join(OUTPUT_DIR, "analysis_report.xlsx")
with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
    analysis_df.to_excel(writer, sheet_name="分析結果", index=False)
    info_df.to_excel(writer, sheet_name="分析条件", index=False)
    missing_df.to_excel(writer, sheet_name="欠損情報", index=False)
    quality_df.to_excel(writer, sheet_name="品質情報", index=False)
    homogeneity_df.to_excel(writer, sheet_name="均質番号情報", index=False)

    # グラフをExcelに挿入
    from openpyxl.drawing.image import Image
    workbook = writer.book
    worksheet = workbook.create_sheet("グラフ")
    img = Image(graph_path)
    worksheet.add_image(img, "A1")

zip_path = "WeatherAI_Lab_分析結果.zip"
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
    for path in [csv_path, json_path, graph_path, excel_path]:
        zipf.write(path, arcname=os.path.basename(path))

print("\n===============================")
print("気象データ分析が完了しました")

pd.set_option("display.max_rows", None)
pd.set_option("display.max_columns", None)
pd.set_option("display.max_colwidth", None)
pd.set_option("display.width", None)

styled_info_df = info_df.style.set_properties(**{
    'white-space': 'pre-wrap',
    'text-align': 'left'
})


display(missing_df)
display(styled_info_df)
display(annual_df.style.format("{:g}", subset=["値"]))

print("\nExcel・CSV・JSON・グラフをZIPにまとめました。")
files.download(zip_path)
