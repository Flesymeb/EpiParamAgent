# TMDB data filtering

The script combines the two stages of the movie data preparation workflow. Run these commands from this directory and replace the example paths with your local paths.

```sh
python -m pip install pandas openpyxl
python filter.py split "path/to/data"
python filter.py finalize "path/to/reviewed.xlsx" "path/to/data/tmdb_6000_merged_remaining.csv"
```

1. **Split.** Place `tmdb_6000_movies.csv` and `tmdb_6000_credits.csv` in the input directory. The script left-joins by movie ID and writes `tmdb_6000_merged_budget_under_100000.csv` for rows with `0 < budget < 100000`, plus `tmdb_6000_merged_remaining.csv` for the other rows.
2. **Review.** Review the low-budget records and save the rows you want to add back as an XLSX with the original column names. The script reads every row in this workbook. If you mark rows with cell colors, save only the selected rows in the review workbook.
3. **Finalize.** The script appends the workbook rows to the remaining CSV, keeps only rows with `status == "Released"`, and removes rows with `budget == 0` or `revenue < 10000`. The output defaults to `tmdb_6000_combined_filtered.csv` beside the remaining CSV. Pass `--out` to choose a different location.

With the project's split CSV and review workbook, this workflow produces 3,720 released-film rows. The time-series analysis uses a separately reviewed 3,719-row workbook.
