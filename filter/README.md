# TMDB data filtering

`filter.py` combines the two stages of the movie data preparation workflow. Run the commands from this directory and replace the example paths with your local paths.

```sh
python -m pip install pandas openpyxl
python filter.py split "path/to/data"
python filter.py finalize "path/to/reviewed.xlsx" "path/to/data/tmdb_6000_merged_remaining.csv"
```

1. **Split.** Place `tmdb_6000_movies.csv` and `tmdb_6000_credits.csv` in the input directory. The script left-joins by movie ID and writes `tmdb_6000_merged_budget_under_100000.csv` for rows with `0 < budget < 100000`, plus `tmdb_6000_merged_remaining.csv` for the other rows.
2. **Review.** Review the low-budget records and save the rows you want to add back as an XLSX with the original column names. The script reads every row in this workbook. If you are using cell colors to mark rows, save only the selected rows in the review workbook.
3. **Finalize.** The script appends the workbook rows to the remaining CSV and removes records with `budget == 0` or `revenue < 10000`. The output defaults to `tmdb_6000_combined_filtered.csv` beside the remaining CSV. Pass `--out` to choose a different location.

The course inputs and the reviewed workbook are required to reproduce the project's 3,721-row output.
