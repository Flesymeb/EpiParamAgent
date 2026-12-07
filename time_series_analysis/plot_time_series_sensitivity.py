"""Compare TMDB time-series results across minimum box-office thresholds."""
import argparse
import calendar
from collections import defaultdict
from datetime import date
from math import isfinite
from pathlib import Path
from statistics import median, quantiles

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import PercentFormatter
from openpyxl import load_workbook

SCENARIOS = (
    (0, "All retained films", "#4C72B0", "o"),
    (50_000, "Box office ≥ 50k", "#DD8452", "s"),
    (100_000, "Box office ≥ 100k", "#C44E52", "D"),
)


def read_movies(path):
    movies = []
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook.active.values
        header = next(rows)
        for values in rows:
            if all(value is None for value in values):
                continue
            row = dict(zip(header, values))
            released = date.fromisoformat(str(row["release_date"])[:10])
            budget, revenue = float(row["budget"]), float(row["revenue"])
            if not (isfinite(budget) and isfinite(revenue) and budget > 0 and revenue > 0):
                raise ValueError(f"Invalid budget or box office for movie ID {row['id']}.")
            movies.append((released.year, released.month, budget, revenue))
    finally:
        workbook.close()
    if not movies:
        raise ValueError("The baseline workbook contains no movies.")
    return movies


def summarize(movies, threshold):
    annual = defaultdict(list)
    for year, month, budget, revenue in movies:
        if revenue >= threshold:
            annual[year].append((month, budget, revenue))
    if not annual:
        raise ValueError(f"No films at threshold {threshold:,}.")

    annual_median, groups, monthly = {}, {}, defaultdict(list)
    for year, films in annual.items():
        typical = median(revenue for _, _, revenue in films)
        annual_median[year] = typical
        for month, _, revenue in films:
            monthly[month].append(revenue / typical)
        if len(films) < 3:
            continue
        lower, upper = quantiles([budget for _, budget, _ in films],
                                 n=3, method="inclusive")
        by_budget = [[], [], []]
        for _, budget, revenue in films:
            group = 0 if budget <= lower else 1 if budget <= upper else 2
            by_budget[group].append(revenue)
        if all(by_budget):
            groups[year] = tuple(median(group) for group in by_budget)

    return (
        {year: len(films) for year, films in annual.items()},
        annual_median,
        groups,
        {month: median(values) for month, values in monthly.items()},
    )


def plot(movies, output):
    results = [summarize(movies, threshold) for threshold, *_ in SCENARIOS]
    base_counts, base_median, base_groups, base_monthly = results[0]
    years = range(min(base_counts), max(base_counts) + 1)
    months = range(1, 13)
    common_years = set.intersection(*(set(groups) for _, _, groups, _ in results))
    nan = float("nan")

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10,
        "figure.facecolor": "white", "axes.facecolor": "#EAEFF5",
        "axes.titlecolor": "#233147", "axes.labelcolor": "#28364A",
        "xtick.color": "#36445A", "ytick.color": "#36445A",
        "axes.grid": True, "grid.color": "white", "grid.linewidth": 1.1,
        "axes.axisbelow": True,
    })
    fig, axes = plt.subplots(2, 2, figsize=(12.4, 7.8))
    fig.subplots_adjust(left=.095, right=.975, top=.82, bottom=.09,
                        wspace=.25, hspace=.5)
    fig.suptitle("Do time-series findings hold at higher box-office cutoffs?",
                 x=.095, y=.975, ha="left", fontsize=17, fontweight="bold",
                 color="#233147")
    totals = "  |  ".join(f"{sum(counts.values()):,} films" for counts, *_ in results)
    fig.text(.095, .92, f"TMDB 6000  |  {years.start}–{years.stop - 1}  |  {totals}",
             color="#46566C")
    fig.legend(handles=[
        Line2D([], [], color=color, marker=marker, ms=4, lw=1.8, label=label)
        for _, label, color, marker in SCENARIOS
    ], loc="upper left", bbox_to_anchor=(.088, .903), ncol=3, frameon=False)

    styles = ("-", "--", ":")
    for (threshold, label, color, marker), style, result in zip(SCENARIOS, styles, results):
        counts, medians, groups, monthly = result
        kwargs = dict(color=color, marker=marker, ms=3, lw=1.8, linestyle=style)
        axes[0, 0].plot(years, [base_counts.get(y, 0) - counts.get(y, 0) for y in years],
                        **kwargs, markevery=6)
        changes = {y: medians[y] / base_median[y] - 1 for y in medians}
        axes[0, 1].plot(years, [changes.get(y, nan) for y in years], **kwargs, markevery=6)
        axes[1, 0].plot(years, [groups[y][2] / groups[y][0] if y in common_years else nan
                              for y in years], **kwargs, markevery=5)
        axes[1, 1].plot(months, [monthly.get(m, nan) for m in months], **kwargs)

        higher = sum(high > max(low, middle) for low, middle, high in groups.values())
        ordered = sum(low < middle < high for low, middle, high in groups.values())
        shared_higher = sum(groups[y][2] > max(groups[y][:2]) for y in common_years)
        largest_year = max(changes, key=lambda y: abs(changes[y]))
        peak_month = max(monthly, key=monthly.get)
        low_month = min(monthly, key=monthly.get)
        print(f"{label}: n={sum(counts.values())}; highest={higher}/{len(groups)}; "
              f"ordered={ordered}/{len(groups)}; highest in common years={shared_higher}/{len(common_years)}")
        print(f"  max annual median change: {largest_year} {changes[largest_year]:+.2%}; "
              f"peak={calendar.month_abbr[peak_month]} {monthly[peak_month]:.4f}; "
              f"low={calendar.month_abbr[low_month]} {monthly[low_month]:.4f}; "
              f"same-month max shift={max(abs(monthly[m]-base_monthly[m]) for m in monthly):.4f}")

    titles = (
        "Films excluded by release year",
        "Annual median box office vs. baseline",
        "High- vs. low-budget median box office",
        "Year-relative box office by release month",
    )
    ylabels = (
        "Films excluded",
        "Change vs. baseline",
        "High / low median ratio (log scale)",
        "Median year-relative box office",
    )
    for ax, letter, title, ylabel in zip(axes.flat, "abcd", titles, ylabels):
        ax.set_title(f"{letter}   {title}", loc="left", fontweight="bold", pad=9)
        ax.set_ylabel(ylabel)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0)
    for ax in (*axes[0], axes[1, 0]):
        ax.set_xlabel("Release year")
        ax.set_xlim(years.start - 1, years.stop)
        ax.set_xticks(range(((years.start + 9) // 10) * 10, years.stop, 20))
    axes[0, 0].set_ylim(bottom=-.2)
    axes[0, 1].yaxis.set_major_formatter(PercentFormatter(1))
    axes[1, 0].set_yscale("log")
    axes[1, 0].axhline(1, color="#67768A", linestyle="--", linewidth=1)
    axes[1, 1].axhline(1, color="#67768A", linestyle="--", linewidth=1)
    axes[1, 1].set_xlabel("Release month")
    axes[1, 1].set_xticks(list(months), [calendar.month_abbr[m] for m in months])

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline_xlsx", type=Path)
    parser.add_argument("--out", type=Path,
                        default=Path(__file__).with_name("tmdb_time_series_sensitivity.png"))
    args = parser.parse_args()
    if args.out.suffix.lower() != ".png":
        parser.error("--out must name a PNG file.")
    plot(read_movies(args.baseline_xlsx), args.out)
