from pathlib import Path

import pandas as pd

excel_path = Path(
    r"C:\Users\14352\Downloads\tmdb_6000_merged_budget_under_10000.xlsx"
)
csv_path = Path(
    r"C:\Users\14352\Downloads\tmdb_6000_merged_remaining.csv"
)
output_path = csv_path.with_name("tmdb_6000_combined_filtered.csv")

excel_data = pd.read_excel(excel_path, dtype={"id": "string"})
csv_data = pd.read_csv(csv_path, dtype={"id": "string"})

combined = pd.concat([excel_data, csv_data], ignore_index=True)

budget = pd.to_numeric(combined["budget"], errors="coerce")
revenue = pd.to_numeric(combined["revenue"], errors="coerce")

remove = budget.eq(0).fillna(False) | revenue.lt(10_000).fillna(False)
filtered = combined.loc[~remove].copy()

filtered.to_csv(output_path, index=False, encoding="utf-8-sig")

print(f"合并前：Excel {len(excel_data)} 行 + CSV {len(csv_data)} 行")
print(f"合并后：{len(combined)} 行，删除 {remove.sum()} 行，保留 {len(filtered)} 行")
print(f"已保存到 {output_path}")