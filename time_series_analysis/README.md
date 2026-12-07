# TMDB time-series analysis

Both scripts use `tmdb_6000_combined_filtered_released_3720.csv`, the 3,720-film sample produced by the final filtering step under [filter/](../filter). It spans 1916–2023 and includes *The Book of Mormon Movie, Volume 1: The Journey* (TMDB ID 48382). All rows have `Released` status.

- [Time-series figure](tmdb_time_series.png) shows annual median budgets, annual median box office by budget group, annual film counts, and box office by release month relative to the same year's median.
- [Sensitivity figure](tmdb_time_series_sensitivity.png) compares the full sample (3,720 films) with minimum box-office cutoffs of 50,000 (3,697 films) and 100,000 (3,684 films).

## Reproduce the figures

Run these commands from this directory with your local data paths. Both scripts write 300 DPI PNGs.

```sh
python -m pip install "matplotlib>=3.6"
python plot_time_series.py "path/to/tmdb_6000_combined_filtered_released_3720.csv" "path/to/tmdb_6000_movies.csv"
python plot_time_series_sensitivity.py "path/to/tmdb_6000_combined_filtered_released_3720.csv"
```

The original movie CSV provides the pre-filter counts in the main figure. Budget groups are computed within each release year and each sample. The budget-group ranking uses the 73 years in which all three groups contain films.
