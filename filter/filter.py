"""Split TMDB records for review, then assemble the final analysis CSV."""
import argparse
from pathlib import Path

import pandas as pd


def split_for_review(data_dir):
    movies = pd.read_csv(data_dir / "tmdb_6000_movies.csv", dtype={"id": "string"})
    credits = pd.read_csv(data_dir / "tmdb_6000_credits.csv", dtype={"id": "string"})
    merged = movies.merge(credits, on="id", how="left", validate="one_to_one", indicator=True)
    unmatched = merged.pop("_merge").eq("left_only").sum()
    budget = pd.to_numeric(merged["budget"], errors="coerce")
    low_budget = (budget.gt(0) & budget.lt(100_000)).fillna(False)
    print(f"Matched movie table: {len(merged):,} rows ({unmatched:,} without credits).")

    for rows, name in (
        (merged.loc[low_budget], "tmdb_6000_merged_budget_under_100000.csv"),
        (merged.loc[~low_budget], "tmdb_6000_merged_remaining.csv"),
    ):
        path = data_dir / name
        rows.to_csv(path, index=False, encoding="utf-8-sig")
        print(f"Saved {len(rows):,} rows to {path}")


def finalize(reviewed_path, remaining_path, output_path):
    reviewed = pd.read_excel(reviewed_path, dtype={"id": "string"})
    remaining = pd.read_csv(remaining_path, dtype={"id": "string"})
    combined = pd.concat([reviewed, remaining], ignore_index=True)
    budget = pd.to_numeric(combined["budget"], errors="coerce")
    revenue = pd.to_numeric(combined["revenue"], errors="coerce")
    released = combined["status"].eq("Released").fillna(False)
    remove = ~released | budget.eq(0).fillna(False) | revenue.lt(10_000).fillna(False)
    final = combined.loc[~remove]
    final.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"Combined {len(combined):,} rows and removed {remove.sum():,}.")
    print(f"Saved {len(final):,} rows to {output_path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    split = commands.add_parser("split", help="Merge by ID and split records for review.")
    split.add_argument("data_dir", type=Path)
    finish = commands.add_parser("finalize", help="Append reviewed rows and filter the result.")
    finish.add_argument("reviewed_xlsx", type=Path)
    finish.add_argument("remaining_csv", type=Path)
    finish.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.command == "split":
        split_for_review(args.data_dir)
    else:
        output_path = args.out or args.remaining_csv.with_name("tmdb_6000_combined_filtered.csv")
        if output_path.resolve() in {args.reviewed_xlsx.resolve(), args.remaining_csv.resolve()}:
            parser.error("Choose an output path different from the input files.")
        finalize(args.reviewed_xlsx, args.remaining_csv, output_path)


if __name__ == "__main__":
    main()
