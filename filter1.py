from pathlib import Path

import pandas as pd

# 把两个 CSV 放在同一个目录，并将这里改为该目录的路径
data_dir = Path(r"C:\Users\14352\Downloads")

movies = pd.read_csv(data_dir / "tmdb_6000_movies.csv", dtype={"id": "string"})
credits = pd.read_csv(data_dir / "tmdb_6000_credits.csv", dtype={"id": "string"})

merged = movies.merge(
    credits,
    on="id",
    how="left",
    validate="one_to_one",
    indicator=True,
)

unmatched = merged["_merge"].eq("left_only").sum()
print(f"合并后共 {len(merged)} 部电影，其中 {unmatched} 部没有匹配的演职员记录。")

# 转成数值，空白或无法解析的预算会被排除
budget = pd.to_numeric(merged["budget"], errors="coerce")
mask = (budget > 0) & (budget < 100_000)

filtered = merged.loc[mask].drop(columns="_merge")
remaining = merged.loc[~mask].drop(columns="_merge")

filtered_path = data_dir / "tmdb_6000_merged_budget_under_100000.csv"
remaining_path = data_dir / "tmdb_6000_merged_remaining.csv"

filtered.to_csv(filtered_path, index=False, encoding="utf-8-sig")
remaining.to_csv(remaining_path, index=False, encoding="utf-8-sig")

print(f"预算大于 0 且小于 100,000：{len(filtered)} 部，已保存到 {filtered_path}")
print(f"剩余记录：{len(remaining)} 部，已保存到 {remaining_path}")