"""Render publication figures (Fig1, Fig2, Fig3, and FigS1) at 600 dpi and vector EPS/PDF.

Conforms to Integrating Materials and Manufacturing Innovation (Springer) artwork
guidelines: 174 mm full-width layout, sans-serif (Arial) 10-11 pt lettering,
TrueType font embedding (type 42), 600-dpi PNG/TIFF, and vector EPS/PDF.
"""
from __future__ import annotations

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
SOURCES = ROOT / "sources"
ART = ROOT / "artwork"
ART.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 10,
    "axes.labelsize": 10.5,
    "axes.titlesize": 11,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})

NAVY = "#195B76"
ORANGE = "#B85B28"
GRAY = "#64717B"
LIGHT_GRID = "#E3E8EC"
FULL_W_IN = 174 / 25.4  # 174 mm recommended full-page width in Springer IMMI


MANUSCRIPT_TITLE = "Source-Level Verification of Record Linkage, Specimen Weighting, and Contact-Mechanics Metadata in Archived Nanoindentation Data"


def read_csv(name: str) -> list[dict]:
    with (RESULTS / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def save_all(fig: plt.Figure, stem: str, make_eps: bool = False) -> None:
    pdf_p = ART / f"{stem}.pdf"
    png_p = ART / f"{stem}.png"
    tif_p = ART / f"{stem}.tif"
    fig.savefig(pdf_p, metadata={"Title": MANUSCRIPT_TITLE, "Subject": stem})
    if make_eps:
        fig.savefig(ART / f"{stem}.eps")
    fig.savefig(png_p, dpi=600, metadata={"Title": MANUSCRIPT_TITLE, "Description": stem})
    plt.close(fig)
    with Image.open(png_p) as im:
        im.convert("RGB").save(tif_p, compression="tiff_lzw", dpi=(600, 600))


def plot_fig1_vsib() -> None:
    links = read_csv("vsib_links.csv")
    summary = read_csv("vsib_comparison.csv")
    fig, axes = plt.subplots(2, 2, figsize=(FULL_W_IN, 4.75), sharey="row", layout="constrained")
    for ax, s, letter in zip(axes.flat, summary, "abcd"):
        sub = [r for r in links if r["alloy"] == s["alloy"] and r["join"] == s["join"]]
        x = np.array([float(r["gray_mean"]) for r in sub])
        y = np.array([float(r["hardness_GPa"]) for r in sub])
        # Opaque vector markers preserve the positions in PDF and EPS.
        ax.scatter(x, y, s=7, color="#87ACBC", linewidths=0)
        edges = np.unique(np.quantile(x, np.linspace(0, 1, 11)))
        bins = np.digitize(x, edges[1:-1])
        med_pts = [(np.median(x[bins == b]), np.median(y[bins == b])) for b in np.unique(bins)]
        ax.plot(*zip(*med_pts), color=ORANGE, lw=1.6, marker="o", ms=3.4, zorder=4)
        alloy_disp = s["alloy"].replace("-", "–")
        ax.set_title(f"({letter}) {alloy_disp}   {s['join']}", loc="left", fontweight="normal")
        rho_val = float(s["spearman_rho"])
        mae_val = float(s["ols_mae_GPa"])
        rho_str = f"ρ = {rho_val:.3f}".replace("-", "−")
        mae_str = f"MAE = {mae_val:.2f} GPa"
        ax.text(
            0.97, 0.95, f"{rho_str}\n{mae_str}",
            ha="right", va="top", transform=ax.transAxes, fontsize=10,
            bbox=dict(facecolor="white", edgecolor="none", pad=2.0),
        )
    axes[0, 0].set_ylim(3.0, 26.0)
    axes[1, 0].set_ylim(2.4, 26.0)
    for ax in axes[:, 0]:
        ax.set_ylabel("Measured hardness (GPa)")
    for ax in axes[-1]:
        ax.set_xlabel("Mean crop intensity (0–255)")
    save_all(fig, "Fig1", make_eps=True)


def plot_fig2_steel() -> None:
    cells = read_csv("steel_block_load.csv")
    mixes = read_csv("steel_load_mixtures.csv")
    fig, (a, b) = plt.subplots(1, 2, figsize=(FULL_W_IN, 2.95), layout="constrained")

    specs = [
        ("e212", GRAY, "o", "-"),
        ("e426", NAVY, "s", "-"),
        ("e841", ORANGE, "^", "-"),
    ]
    for block, col, marker, ls in specs:
        sub = [r for r in cells if r["block"] == block]
        x = np.array([float(r["load_mN"]) for r in sub])
        y = np.array([float(r["median_GPa"]) for r in sub])
        lo = np.array([float(r["q1_GPa"]) for r in sub])
        hi = np.array([float(r["q3_GPa"]) for r in sub])
        a.errorbar(
            x, y, yerr=[y - lo, hi - y],
            label=block.upper(), marker=marker, linestyle=ls,
            ms=4.2, color=col, capsize=2.2, lw=1.35,
        )

    loads = [int(r["load_mN"]) for r in mixes]
    b.plot(
        loads, [float(r["pooled_mean_GPa"]) for r in mixes],
        color=ORANGE, marker="s", linestyle="--", lw=1.5, ms=4.2, label="Pooled indents",
    )
    b.plot(
        loads, [float(r["equal_block_mean_GPa"]) for r in mixes],
        color=NAVY, marker="o", linestyle="-", lw=1.5, ms=4.2, label="Equal block weight",
    )

    for ax in (a, b):
        ax.set_xscale("log")
        ax.set_xticks(loads, labels=[str(v) for v in loads])
        ax.minorticks_off()
        ax.set_xlabel("Nominal load (mN)")
        ax.legend(frameon=False, fontsize=10)

    a.set_ylim(top=12.2)
    a.set_title("(a) Within each reference block", loc="left")
    b.set_title("(b) Pooled vs. equal-block mean", loc="left")
    a.set_ylabel("Median hardness (GPa)")
    b.set_ylabel("Mean hardness (GPa)")
    save_all(fig, "Fig2", make_eps=True)


def plot_fig3_mpea() -> None:
    specs = [r for r in read_csv("mpea_specimens.csv") if r["partition"] == "holdout"]
    specs.sort(key=lambda r: float(r["low_fraction_pct"]))  # bottom-to-top ascending -> top is highest

    t1 = {r["condition"]: r for r in read_csv("mpea_table1_audit.csv")}
    eq_mean = float(t1["Reference (all hardness)"]["mean_pct_exact"])
    pool_mean = float(t1["Pooled rows (unweighted)"]["mean_pct_exact"])

    fig, ax = plt.subplots(figsize=(FULL_W_IN, 3.65), layout="constrained")
    y_pos = np.arange(len(specs))
    vals = np.array([float(r["low_fraction_pct"]) for r in specs])
    names = [r["specimen"] for r in specs]

    ax.xaxis.grid(True, color=LIGHT_GRID, lw=0.7, zorder=0)
    ax.set_axisbelow(True)

    ax.hlines(y_pos, 0, vals, color="#8FA7B5", lw=1.35, zorder=2)
    ax.scatter(vals, y_pos, color=NAVY, s=34, zorder=3)

    ax.axvline(eq_mean, color=NAVY, ls="--", lw=1.35, zorder=2, label=f"Equal-specimen mean ({eq_mean:.2f}%)")
    ax.axvline(pool_mean, color=ORANGE, ls=":", lw=1.55, zorder=2, label=f"Pooled rows ({pool_mean:.2f}%)")

    ax.set_yticks(y_pos, labels=names)
    ax.set_ylim(-0.65, len(specs) + 0.25)
    ax.set_xlim(0, 58.5)
    ax.set_xticks([0, 10, 20, 30, 40, 50])
    ax.set_xlabel("Holdout hardness records below 3.7912 GPa (%)")

    # Right-hand count column inside axes coordinates for clean alignment
    ax.text(57.5, len(specs) - 0.15, "Low / eligible", ha="right", va="bottom", fontweight="bold", fontsize=10, color="#222222")
    for idx, r in enumerate(specs):
        sp = r["specimen"]
        suffix = "*" if sp == "EP3088C" else ("†" if sp == "EP3077A" else "")
        txt = f"{int(r['low_rows'])} / {int(r['eligible_rows'])}{suffix}"
        ax.text(57.5, idx, txt, ha="right", va="center", fontsize=10, color="#222222")

    ax.legend(
        loc="lower center", bbox_to_anchor=(0.48, 1.04),
        ncol=2, frameon=False, fontsize=10, handlelength=2.2,
    )
    save_all(fig, "Fig3", make_eps=True)


def plot_figs1_previews() -> None:
    pre_im = Image.open(SOURCES / "mpea/thumbs_cache/cache_candidate_pre_256x182.png").convert("L")
    post_im = Image.open(SOURCES / "mpea/thumbs_cache/cache_matched_post_256x182.png").convert("L")

    fig, (a, b) = plt.subplots(1, 2, figsize=(FULL_W_IN, 2.55), layout="constrained")
    a.imshow(np.asarray(pre_im), cmap="gray", vmin=0, vmax=255)
    b.imshow(np.asarray(post_im), cmap="gray", vmin=0, vmax=255)

    a.set_title("(a) Cached pre-indentation preview", loc="left", fontsize=10.5)
    b.set_title("(b) Cached post-indentation preview", loc="left", fontsize=10.5)
    for ax in (a, b):
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_visible(True)
            sp.set_edgecolor("#CCCCCC")
            sp.set_linewidth(0.7)

    save_all(fig, "FigS1")


if __name__ == "__main__":
    plot_fig1_vsib()
    plot_fig2_steel()
    plot_fig3_mpea()
    plot_figs1_previews()
    print("Rendered Fig1, Fig2, Fig3, and FigS1 (.pdf, .eps, .png, .tif at 600 dpi).")
