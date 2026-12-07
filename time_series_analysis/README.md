# TMDB time-series analysis

Both scripts use the reviewed workbook `tmdb_movies_filtered(1).xlsx`, which contains 3,719 films with release years from 1916 to 2023. They include all workbook records.

- [Time-series figure](tmdb_time_series.png) shows annual median budgets, annual median box office by budget group, annual film counts, and box office by release month relative to the same year's median.
- [Sensitivity figure](tmdb_time_series_sensitivity.png) compares the full sample (3,719 films) with minimum box-office cutoffs of 50,000 (3,696 films) and 100,000 (3,683 films).

## Reproduce the figures

Run these commands from this directory with your local data paths. Both scripts write 300 DPI PNGs.

```sh
python -m pip install "matplotlib>=3.6" openpyxl
python plot_time_series.py "path/to/tmdb_movies_filtered(1).xlsx" "path/to/tmdb_6000_movies.csv"
python plot_time_series_sensitivity.py "path/to/tmdb_movies_filtered(1).xlsx"
```

The original movie CSV provides the pre-filter counts in the main figure. Budget groups are computed within each release year and each sample. The budget-group ranking uses the 73 years in which all three groups contain films.
