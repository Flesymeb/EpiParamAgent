"""Compact regression exploration using the updated 3,720-movie sample.

Run: python regression.py
Or:  python regression.py --input PATH.csv --output OUTPUT_FOLDER
Dependencies: numpy pandas openpyxl scipy statsmodels matplotlib

Only three English-language PNG figures are written. Numerical results,
including cross-validation, are printed to the terminal; no extra files.
"""
from pathlib import Path
import argparse
import hashlib
import json
import re

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.nonparametric.smoothers_lowess import lowess
from statsmodels.stats.diagnostic import het_breuschpagan
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

FORMS = ["Linear-Linear", "Log-Linear", "Linear-Log", "Log-Log"]
EXPECTED_IDS = "33486fde8b744686d844cd200c8e43b0cef8fe5e4c7ae76ec79f2f79f789c860"
BLUE, RED, GOLD = "#4C72B0", "#C44E52", "#D99A29"
COLORS = ["#4C72B0", "#DD8452", "#55A868", "#8172B3"]


def style():
    # Course reference: light plot background, white grid, clear data/fit contrast.
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10,
        "axes.titlesize": 11, "axes.labelsize": 10,
        "xtick.labelsize": 9, "ytick.labelsize": 9,
        "axes.facecolor": "#EDEFF5", "figure.facecolor": "white",
        "savefig.facecolor": "white", "axes.edgecolor": "white",
        "axes.grid": True, "grid.color": "white", "grid.linewidth": .9,
        "axes.axisbelow": True, "axes.spines.top": False,
        "axes.spines.right": False, "axes.spines.left": False,
        "axes.spines.bottom": False, "xtick.major.size": 0,
        "ytick.major.size": 0, "text.color": "#283443",
        "axes.labelcolor": "#364251", "xtick.color": "#526070",
        "ytick.color": "#526070", "mathtext.fontset": "dejavusans",
    })


def read_data(path):
    # Agreed sample: the original 3,719 IDs plus 48382; 50875 is not included.
    # Accept the supplied 3,721-row CSV or the exact agreed 3,720-row subset.
    d = pd.read_csv(path) if path.suffix.lower() == ".csv" else pd.read_excel(path, engine="openpyxl")
    if not d.id.is_unique or d.id.isna().any():
        raise ValueError("Movie IDs must be present and unique.")
    full_hash = hashlib.sha256(json.dumps(sorted(d.id.astype(int).tolist())).encode()).hexdigest()
    if len(d) == 3721 and full_hash == "be65e5357fbf869fcc75facbf25abc9e94bfd3ecb3f22c6c71969d63f4ba35e5":
        d = d.loc[d.id.ne(50875)].copy()
    ids_hash = hashlib.sha256(json.dumps(sorted(d.id.astype(int).tolist())).encode()).hexdigest()
    if len(d) != 3720 or ids_hash != EXPECTED_IDS:
        raise ValueError("Use the agreed 3,720 IDs or the supplied 3,721-row source CSV.")
    # Stable ordering makes seeded cross-validation reproducible across file orders.
    d = d.sort_values("id").reset_index(drop=True)
    if not (d.budget.gt(0).all() and d.revenue.gt(0).all()):
        raise ValueError("Budget and revenue must be present and positive; no rows are silently dropped.")
    return d.assign(B=d.budget / 1e6, R=d.revenue / 1e6)


def log_y(form):
    return form in ("Log-Linear", "Log-Log")


def xy(d, form):
    x = np.log(d.B.to_numpy()) if form in ("Linear-Log", "Log-Log") else d.B.to_numpy()
    y = np.log(d.R.to_numpy()) if log_y(form) else d.R.to_numpy()
    return x, y


def fit(d, form):
    x, y = xy(d, form)
    return sm.OLS(y, np.column_stack([np.ones(len(x)), x])).fit(cov_type="HC3", use_t=True)


def header(fig, title, subtitle):
    fig.text(.075, .972, title, fontsize=15, weight="bold", va="top")
    fig.text(.075, .929, subtitle, fontsize=9.2, color="#647080", va="top")


def save(fig, out, filename):
    # Protect the user's explicit requirement: no Chinese text in the figures.
    for artist in fig.findobj():
        if hasattr(artist, "get_text") and re.search(r"[\u4e00-\u9fff]", str(artist.get_text())):
            raise ValueError("Non-English figure text detected.")
    fig.savefig(out / filename, dpi=300)
    plt.close(fig)


def scatter_figure(d, models, out):
    fig, axs = plt.subplots(2, 2, figsize=(10, 7.6))
    fig.subplots_adjust(left=.075, right=.985, bottom=.095, top=.835, hspace=.37, wspace=.22)
    header(fig, "Transformations reveal different budget-revenue patterns",
           f"{len(d):,} movies  |  Each panel fits the same observations on a different scale")
    handles = [Line2D([], [], marker="o", ls="", color=BLUE, markersize=4, label="Movies"),
               Line2D([], [], color=RED, lw=2, label="OLS fit"),
               Line2D([], [], marker="o", ls="", color=GOLD, markersize=5, label="Binned means")]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(.53, .903), ncol=3, frameon=False, fontsize=9)
    for letter, form, ax in zip("abcd", FORMS, axs.flat):
        x, y = xy(d, form)
        ax.scatter(x, y, s=10, color=BLUE, alpha=.32, linewidths=0, zorder=2)
        grid = np.linspace(x.min(), x.max(), 250)
        ax.plot(grid, models[form].predict(np.column_stack([np.ones(len(grid)), grid])),
                color=RED, lw=1.9, zorder=4)
        # Equal-frequency bins reduce clutter and reveal mean structure, as in class.
        bins = pd.qcut(x, q=20, duplicates="drop")
        means = pd.DataFrame({"x":x, "y":y, "bin":bins}).groupby("bin", observed=True)[["x", "y"]].mean()
        ax.scatter(means.x, means.y, s=24, color=GOLD, edgecolors="white", linewidths=.6, zorder=5)
        ax.set_title(f"{letter}  {form}", loc="left", weight="bold", pad=8)
        ax.set_xlabel("ln(Budget / million)" if form in ("Linear-Log", "Log-Log") else "Budget (million)")
        ax.set_ylabel("ln(Revenue / million)" if log_y(form) else "Revenue (million)")
        # Data-driven limits retain every observation; no distant fit endpoint sets the scale.
        dx = x.max()-x.min(); dy = y.max()-y.min()
        ax.set_xlim(x.min()-.035*dx, x.max()+.035*dx)
        ax.set_ylim(y.min()-.06*dy, y.max()+.06*dy)
        ax.xaxis.set_major_locator(MaxNLocator(5)); ax.yaxis.set_major_locator(MaxNLocator(5))
    fig.text(.075, .025, "ln = natural log. Amounts use the source data's units. Binned means are descriptive, not additional observations.",
             fontsize=8, color="#647080")
    save(fig, out, "01_functional_forms.png")


def diagnostic_figure(d, models, out):
    fig, axs = plt.subplots(2, 2, figsize=(10, 7.3))
    fig.subplots_adjust(left=.075, right=.985, bottom=.10, top=.855, hspace=.38, wspace=.22)
    header(fig, "No functional form fully removes heteroscedasticity",
           f"{len(d):,} movies  |  Studentized residuals reveal changing spread and remaining curvature")
    handles = [Line2D([], [], marker="o", ls="", color=BLUE, markersize=4, label="Residuals"),
               Line2D([], [], color=RED, lw=2, label="LOWESS trend")]
    fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(.987, .938), ncol=2, frameon=False, fontsize=8.5)
    studentized = {f:models[f].get_influence().resid_studentized_internal for f in FORMS}
    lo = min(float(v.min()) for v in studentized.values())-1
    hi = max(float(v.max()) for v in studentized.values())+1
    diagnostic_rows = []
    for letter, form, ax in zip("abcd", FORMS, axs.flat):
        m = models[form]
        fitted = np.asarray(m.fittedvalues); residual = studentized[form]
        ax.scatter(fitted, residual, s=10, color=BLUE, alpha=.30, linewidths=0)
        smoothed = lowess(residual, fitted, frac=.35, it=1, return_sorted=True)
        ax.plot(smoothed[:, 0], smoothed[:, 1], color=RED, lw=1.8)
        ax.axhline(0, color="#778291", ls="--", lw=.8)
        ax.set_title(f"{letter}  {form}", loc="left", weight="bold", pad=8)
        ax.set_xlabel("Fitted ln(Revenue / million)" if log_y(form) else "Fitted revenue (million)")
        ax.set_ylabel("Studentized residual")
        ax.set_ylim(lo, hi)
        ax.xaxis.set_major_locator(MaxNLocator(5)); ax.yaxis.set_major_locator(MaxNLocator(5))
        bp = het_breuschpagan(m.resid, m.model.exog, robust=True)
        ax.text(.97, .95, "BP p < 0.001" if bp[1] < .001 else f"BP p = {bp[1]:.3f}",
                transform=ax.transAxes, ha="right", va="top", fontsize=8.3, color="#526070")
        diagnostic_rows.append({"form":form, "n":len(d), "intercept":float(m.params[0]),
                                "slope":float(m.params[1]), "R2_own_scale":float(m.rsquared), "BP_p":float(bp[1])})
    fig.text(.075, .025, "Common residual scale; BP = Koenker-Breusch-Pagan test. HC3 standard errors do not repair an incorrect functional form.",
             fontsize=8, color="#647080")
    save(fig, out, "02_residual_diagnostics.png")
    return diagnostic_rows


def doubling_change(model, form, budget):
    x = np.array([budget, 2*budget])
    if form in ("Linear-Log", "Log-Log"): x = np.log(x)
    p = model.predict(np.column_stack([np.ones(2), x]))
    if log_y(form): return float(100*np.expm1(p[1]-p[0]))
    return float(100*(p[1]/p[0]-1)) if p[0] > 0 else np.nan


def sensitivity_figure(d, out):
    samples = [d, d.loc[d.revenue.ge(50000)], d.loc[d.revenue.ge(100000)]]
    estimates = {(form,j):fit(sample, form) for j,sample in enumerate(samples) for form in FORMS}
    slopes = np.array([[estimates[f,j].params[1] for j in range(3)] for f in FORMS])
    relative = 100*(slopes/slopes[:, [0]]-1)
    budget = float(d.B.median())
    changes = np.array([[doubling_change(estimates[f,j], f, budget) for j in range(3)] for f in FORMS])
    fig, axs = plt.subplots(1, 2, figsize=(11, 5.1), gridspec_kw={"width_ratios":[1.1,1]})
    fig.subplots_adjust(left=.075, right=.985, bottom=.17, top=.80, wspace=.34)
    header(fig, "Low-revenue records affect magnitude, not direction",
           f"Full sample: {len(samples[0]):,} movies  |  Revenue >= 50k: {len(samples[1]):,}  |  Revenue >= 100k: {len(samples[2]):,}")
    labels = ["All", ">=50k", ">=100k"]
    for i, form in enumerate(FORMS):
        axs[0].plot(range(3), relative[i], marker="o", ms=5, lw=1.8, color=COLORS[i], label=form)
    axs[0].set_xticks(range(3), labels)
    axs[0].set_xlabel("Revenue retained")
    axs[0].set_ylabel("Change in slope vs. full sample (%)")
    axs[0].axhline(0, color="#A1A9B3", lw=.7)
    axs[0].set_title("a  Sensitivity of the budget coefficient", loc="left", weight="bold", pad=11)
    axs[0].legend(frameon=False, fontsize=8.2, loc="lower left")
    axs[0].set_xlim(-.12,2.12)
    image = axs[1].imshow(changes, cmap="viridis", aspect="auto", vmin=0, vmax=100)
    axs[1].grid(False)
    axs[1].set_xticks(range(3), labels)
    axs[1].set_yticks(range(4), FORMS)
    axs[1].set_xlabel("Revenue retained")
    axs[1].set_title(f"b  Budget {budget:g}M to {2*budget:g}M: fitted change", loc="left", weight="bold", pad=11)
    for row in range(4):
        for col in range(3):
            value = changes[row,col]
            axs[1].text(col,row,f"{value:.1f}%",ha="center",va="center",fontsize=11,
                        color="#202B36" if value>65 else "white",weight="bold")
    fig.text(.075, .045, "Thresholds are sensitivity checks, not proof of a data error. Changes are fitted associations, not causal effects.",
             fontsize=8.2, color="#647080")
    save(fig, out, "03_low_revenue_sensitivity.png")
    return {"sample_sizes":[len(s) for s in samples], "slopes":slopes.tolist(), "doubling_change_pct":changes.tolist()}


def cross_validation(d):
    # Same folds for all forms; log-model retransformation uses training residuals only.
    folds = np.array_split(np.random.default_rng(218).permutation(len(d)), 5)
    predictions = {form:np.full(len(d), np.nan) for form in FORMS}
    for test in folds:
        train = np.setdiff1d(np.arange(len(d)), test)
        for form in FORMS:
            m = fit(d.iloc[train], form)
            x, _ = xy(d.iloc[test], form)
            p = m.predict(np.column_stack([np.ones(len(x)), x]))
            if log_y(form): p = np.exp(p)*np.mean(np.exp(m.resid))
            predictions[form][test] = p
    rows = []
    for form,p in predictions.items():
        error = p-d.R.to_numpy()
        rows.append({"form":form, "CV_MAE_million":float(np.mean(np.abs(error))),
                     "CV_RMSE_million":float(np.sqrt(np.mean(error**2))),
                     "negative_predictions_pct":float(np.mean(p<0)*100)})
    return rows


def main(input_path, out):
    out.mkdir(parents=True, exist_ok=True)
    style()
    d = read_data(input_path)
    models = {f:fit(d,f) for f in FORMS}
    scatter_figure(d,models,out)
    diagnostics = diagnostic_figure(d,models,out)
    sensitivity = sensitivity_figure(d,out)
    result = {"n":len(d), "form_order":FORMS, "models":diagnostics,
              "sensitivity":sensitivity, "cross_validation":cross_validation(d)}
    print(json.dumps(result, indent=2))
    # Interpretation: compare R2 only within the same response scale. CV figures
    # depend on the prediction target and global smearing under heteroscedasticity.
    # No model here controls for year, genre, language, country, or release month.
    # Slope percentages in figure 3 compare each form with its own baseline;
    # raw slopes have different units and must not be ranked against one another.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path(__file__).resolve().parent.parent/"tmdb_6000_combined_filtered.csv")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    main(args.input.resolve(), args.output.resolve())
