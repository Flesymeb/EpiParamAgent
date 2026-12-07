# TMDB time-series analysis

This analysis uses all 3,721 rows in the cleaned movie CSV, spanning release years 1916–2023. The baseline applies no additional year or release-status restriction.

- [Time-series figure](tmdb_time_series.png): annual median budget, annual box office by budget group, yearly film counts, and box office by release month relative to the same year's median.
- [Sensitivity figure](tmdb_time_series_sensitivity.png): compares the full baseline (3,721 films) with minimum box-office cutoffs of 50,000 (3,698 films) and 100,000 (3,685 films).

## Reproduce the figures

Run these commands from this directory. Replace the input paths with the locations of your local course data. Both scripts produce 300 DPI PNGs.

```sh
python -m pip install "matplotlib>=3.6"
python plot_time_series.py "path/to/tmdb_6000_combined_filtered.csv" "path/to/tmdb_6000_movies.csv"
python plot_time_series_sensitivity.py "path/to/tmdb_6000_combined_filtered.csv"
```

The original movie CSV provides the pre-filter film counts in the main figure. Budget groups are recalculated within each release year and sample. Comparisons across all three budget groups require each group to contain at least one film.
