"""Plot TMDB budget and box-office patterns for the full filtered sample."""
import argparse
import calendar
import csv
from collections import Counter, defaultdict
from datetime import date
from math import isfinite
from pathlib import Path
from statistics import median, quantiles

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter
from openpyxl import load_workbook

BLUE, ORANGE, RED = "#4C72B0", "#DD8452", "#C44E52"
BUDGET_GROUPS = (
    ("Low budget", "#649398", "s"),
    ("Middle budget", BLUE, "o"),
    ("High budget", ORANGE, "D"),
)


def dated_rows(path):
    records = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file, strict=True):
            try:
                released = date.fromisoformat(row["release_date"][:10])
            except ValueError:
                continue
            movie_id = row["id"].strip()
            if not movie_id or movie_id in records:
                raise ValueError(f"{path.name}: missing or duplicate ID {movie_id!r}")
            records[movie_id] = (released, row)
    return records


def reviewed_rows(path):
    records = {}
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook.active.values
        header = next(rows)
        for values in rows:
            if all(value is None for value in values):
                continue
            row = dict(zip(header, values))
            movie_id = str(row["id"]).strip() if row["id"] is not None else ""
            if not movie_id or movie_id in records:
                raise ValueError(f"Missing or duplicate ID {movie_id!r}")
            released = date.fromisoformat(str(row["release_date"])[:10])
            records[movie_id] = released, row
    finally:
        workbook.close()
    return records


def plot(filtered_path, original_path, output):
    csv.field_size_limit(10_000_000)
    filtered = reviewed_rows(filtered_path)
    original = dated_rows(original_path)
    for movie_id, (released, _) in filtered.items():
        if movie_id not in original or original[movie_id][0] != released:
            raise ValueError(f"ID or release date does not match the original: {movie_id}")

    budgets, revenues = defaultdict(list), defaultdict(list)
    eligible = []
    for released, row in filtered.values():
        budget, revenue = float(row["budget"]), float(row["revenue"])
        if not (isfinite(budget) and isfinite(revenue) and budget > 0 and revenue > 0):
            raise ValueError(f"Invalid monetary value for ID {row['id']}")
        budgets[released.year].append(budget)
        revenues[released.year].append(revenue)
        eligible.append((released, revenue))
    if not eligible:
        raise ValueError("The filtered input has no films.")
    years = list(range(min(budgets), max(budgets) + 1))

    group_medians = {}
    group_sizes = {}
    for year, annual_budgets in budgets.items():
        if len(annual_budgets) < 3:
            continue
        lower, upper = quantiles(annual_budgets, n=3, method="inclusive")
        groups = [[], [], []]
        for budget, revenue in zip(annual_budgets, revenues[year]):
            group = 0 if budget <= lower else 1 if budget <= upper else 2
            groups[group].append(revenue)
        group_sizes[year] = [len(group) for group in groups]
        group_medians[year] = [median(group) if group else float("nan") for group in groups]

    yearly_revenue = {year: median(values) for year, values in revenues.items()}
    ratios = defaultdict(list)
    for released, revenue in eligible:
        ratios[released.month].append(revenue / yearly_revenue[released.year])

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10,
        "figure.facecolor": "white", "axes.facecolor": "#EAEFF5",
        "axes.edgecolor": "#EAEFF5", "axes.labelcolor": "#28364A",
        "axes.titlecolor": "#233147", "xtick.color": "#36445A",
        "ytick.color": "#36445A", "grid.color": "white", "grid.linewidth": 1.1,
        "axes.grid": True, "axes.axisbelow": True,
    })
    fig, axes = plt.subplots(2, 2, figsize=(12.4, 7.8))
    fig.subplots_adjust(left=.095, right=.975, top=.805, bottom=.085,
                        wspace=.25, hspace=.49)
    fig.suptitle("Film budgets and box office over time", x=.095, y=.975,
                 ha="left", fontsize=19, fontweight="bold", color="#233147")
    fig.text(.095, .923, f"TMDB 6000  |  {years[0]}–{years[-1]}  |  {len(eligible):,} retained films",
             color="#46566C", fontsize=10)
    fig.legend(handles=[
        Line2D([], [], color=BLUE, lw=1.8, marker="o", markersize=3, label="Retained sample"),
        Line2D([], [], color=ORANGE, lw=1.8, marker="o", markersize=3, label="Before filtering"),
        Line2D([], [], color=RED, lw=1.8, label="Trailing 3-year median"),
        *[Line2D([], [], color=color, lw=1.8, marker=marker, markersize=3, label=label)
          for label, color, marker in BUDGET_GROUPS],
    ], loc="upper left", bbox_to_anchor=(.088, .91), ncol=3, frameon=False)

    annual_budget = [median(budgets[y]) if budgets.get(y) else float("nan") for y in years]
    ax = axes[0, 0]
    ax.plot(years, annual_budget, color=BLUE, lw=1.8, marker="o", ms=3.2)
    trailing = [
        median(annual_budget[i - 2:i + 1]) if all(map(isfinite, annual_budget[i - 2:i + 1]))
        else float("nan") for i in range(2, len(annual_budget))
    ]
    ax.plot(years[2:], trailing, color=RED, lw=1.8)

    bounds = [value for value in annual_budget if isfinite(value)]
    ax = axes[0, 1]
    for index, (_, color, marker) in enumerate(BUDGET_GROUPS):
        values = [group_medians[y][index] if y in group_medians else float("nan") for y in years]
        ax.plot(years, values, color=color, lw=1.8, marker=marker, ms=3.2)
        bounds.extend(value for value in values if isfinite(value))

    for ax, label in zip(axes[0], ("Budget", "Box office")):
        ax.set_yscale("log")
        ax.set_ylim(min(bounds) / 1.22, max(bounds) * 1.22)
        ax.set_yticks([value * 1e6 for value in (0.01, 0.1, 1, 10, 100, 1000)
                       if ax.get_ylim()[0] <= value * 1e6 <= ax.get_ylim()[1]])
        ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x / 1e6:g}"))
        ax.tick_params(axis="y", which="minor", length=0)
        ax.set_ylabel(f"{label} (million, nominal; log scale)")

    before = Counter(released.year for released, _ in original.values())
    after = Counter(released.year for released, _ in eligible)
    ax = axes[1, 0]
    for counts, color in ((before, ORANGE), (after, BLUE)):
        ax.plot(years, [counts[y] for y in years], color=color, lw=1.8, marker="o", ms=3.2)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("Films per release year")
    for ax in (*axes[0], axes[1, 0]):
        tick_start = ((years[0] + 9) // 10) * 10
        ax.set_xticks(list(range(tick_start, years[-1] + 1, 10)))
        ax.set_xlim(years[0] - 1, years[-1] + 1)
        ax.set_xlabel("Release year")

    ax = axes[1, 1]
    months = list(range(1, 13))
    monthly = [median(ratios[m]) if ratios.get(m) else float("nan") for m in months]
    ax.axhline(1, color="#67768A", linestyle="--", linewidth=1)
    ax.plot(months, monthly, color=BLUE, linewidth=1.8, marker="o", markersize=4)
    ax.set_xticks(months, [calendar.month_abbr[m] for m in months])
    ax.set_xlim(.65, 12.35)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:.1f}×"))
    ax.set_xlabel("Release month")
    ax.set_ylabel("Median year-relative box office")
    ax.grid(axis="x", visible=False)

    peak_month = max((m for m in months if ratios.get(m)), key=lambda m: monthly[m - 1])
    titles = (
        "Annual median production budget",
        "Annual median box office by budget group",
        "Dated films before and after filtering",
        f"{calendar.month_name[peak_month]} leads on year-relative box office",
    )
    for ax, panel, title in zip(axes.flat, "abcd", titles):
        ax.set_title(f"{panel}   {title}", loc="left", fontweight="bold", pad=9)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0)

    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=300)
    plt.close(fig)
    print(f"Retained films: {len(eligible):,}; original dated films: {sum(before.values()):,}")
    for year in (2000, 2009, 2019, 2020, 2021, 2022):
        if budgets.get(year):
            print(f"{year}: n={after[year]}/{before[year]}, budget median={median(budgets[year]):,.0f}, "
                  f"box office median={yearly_revenue[year]:,.0f}")
    comparable = {year: values for year, values in group_medians.items()
                  if all(map(isfinite, values))}
    print(f"Years with retained films: {len(budgets)}; years with all 3 budget groups: {len(comparable)}")
    print(f"Films in budget-group panel: {sum(map(sum, group_sizes.values()))}")
    highest = sum(high > max(low, middle) for low, middle, high in comparable.values())
    ordered = sum(low < middle < high for low, middle, high in comparable.values())
    print(f"High budget strictly highest: {highest}/{len(comparable)}; "
          f"strict low < middle < high: {ordered}/{len(comparable)}")
    for year, values in sorted(comparable.items()):
        amounts = ", ".join(f"{value:,.0f}" for value in values)
        print(f"  {year}: group n={group_sizes[year]}; median box office={amounts}")
    for month, value in zip(months, monthly):
        print(f"{calendar.month_abbr[month]}: n={len(ratios[month])}, ratio={value:.3f}")
    print(f"Saved {output.resolve()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filtered", type=Path, help="Reviewed movie XLSX")
    parser.add_argument("original", type=Path, help="Original movie CSV")
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("tmdb_time_series.png"))
    args = parser.parse_args()
    if args.out.suffix.lower() != ".png":
        parser.error("--out must name a PNG file.")
    plot(args.filtered, args.original, args.out)
