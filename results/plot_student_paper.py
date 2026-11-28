#!/usr/bin/env python3
"""Generate the six frozen student-paper figures from validated analysis CSVs."""
import csv
import hashlib
import json
import math
import pathlib
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm

ROOT = pathlib.Path(r"E:\学术论文")
MAP = ROOT / "k3-results/phase31/strong-rvv-formal-map-20260909-r1-analysis/map.csv"
CONFIRM = ROOT / "k3-results/phase31/strong-rvv-formal-confirm-20260909-r1-analysis/confirm-summary.csv"
M1_GROUPS = ROOT / "k3-results/phase29/m1m4-analysis-20260905-v1/groups.csv"
M1_BOUNDARIES = ROOT / "k3-results/phase29/m1m4-analysis-20260905-v1/boundaries.csv"
LAYOUT = ROOT / "k3-results/phase31/layout-20260909-r1-analysis/layout-effects.csv"
OUT = ROOT / "outputs/student-paper-figures-20260909"

COLORS = {"blue": "#2563a6", "orange": "#d97706", "green": "#16836b", "red": "#b53a3a", "gray": "#596273", "purple": "#7651a8"}


def rows(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def save(fig, stem):
    fig.savefig(OUT / f"{stem}.png", dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / f"{stem}.pdf", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def q(values, p):
    values = sorted(values)
    pos = (len(values) - 1) * p
    lo, hi = math.floor(pos), math.ceil(pos)
    return values[lo] if lo == hi else values[lo] * (hi - pos) + values[hi] * (pos - lo)


def figure1_heatmap(map_rows):
    dims = [32, 96, 128, 384, 768, 1024, 1536]
    ms = [1, 2, 4, 8, 16, 32, 64]
    ns = [8, 32, 128, 512, 2048, 8192]
    lookup = {(int(r["dim"]), int(r["nq"]), int(r["nb"])): float(r["ime_lifecycle_speedup"]) for r in map_rows}
    fig, axes = plt.subplots(2, 4, figsize=(12.4, 6.3), sharex=True, sharey=True)
    norm = TwoSlopeNorm(vmin=-2.0, vcenter=0.0, vmax=4.0)
    image = None
    for ax, d in zip(axes.flat, dims):
        matrix = [[math.log2(lookup[(d, m, n)]) for n in ns] for m in ms]
        image = ax.imshow(matrix, origin="lower", aspect="auto", cmap="RdBu_r", norm=norm)
        ax.set_title(f"d = {d}", weight="bold")
        ax.set_xticks(range(len(ns)), [str(n) for n in ns], rotation=45, ha="right")
        ax.set_yticks(range(len(ms)), [str(m) for m in ms])
        for i, m in enumerate(ms):
            for j, n in enumerate(ns):
                v = lookup[(d, m, n)]
                ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=6.2,
                        color="white" if abs(math.log2(v)) > 1.4 else "#172033")
    axes.flat[-1].axis("off")
    for ax in axes[:, 0]: ax.set_ylabel("Query batch M")
    for ax in axes[1, :3]: ax.set_xlabel("Candidates N")
    cbar = fig.colorbar(image, ax=list(axes.flat[:-1]), fraction=.025, pad=.02)
    cbar.set_label("log2 speedup: best native-layout RVV / IME lifecycle")
    fig.suptitle("Figure 1. Full-lifecycle IME/RVV crossover across 294 dense-grid shapes", weight="bold")
    fig.text(.5, .012, "Values above 1 favor IME. One process per shape; this map is descriptive, not inferential.", ha="center", fontsize=8)
    fig.subplots_adjust(left=.06, right=.91, bottom=.13, top=.9, wspace=.18, hspace=.3)
    save(fig, "fig1-crossover-heatmap")


def figure2_m_axis(map_rows):
    by_m = {}
    for r in map_rows:
        m = int(r["nq"])
        by_m.setdefault(m, []).append(float(r["ime_lifecycle_speedup"]))
    ms = sorted(by_m)
    med = [statistics.median(by_m[m]) for m in ms]
    lo = [q(by_m[m], .25) for m in ms]
    hi = [q(by_m[m], .75) for m in ms]
    win = [sum(v > 1 for v in by_m[m]) / len(by_m[m]) for m in ms]
    x = range(len(ms))
    fig, ax = plt.subplots(figsize=(8.2, 4.5))
    ax.fill_between(x, lo, hi, color=COLORS["blue"], alpha=.18, label="Interquartile range")
    ax.plot(x, med, marker="o", color=COLORS["blue"], lw=2, label="Median speedup")
    ax.axhline(1, color="#333333", ls="--", lw=1)
    ax.set_yscale("log", base=2)
    ax.set_xticks(list(x), [str(m) for m in ms])
    ax.set_xlabel("Query batch M")
    ax.set_ylabel("Full-lifecycle speedup (log2 scale)")
    ax.grid(axis="y", alpha=.22)
    bx = ax.twinx()
    bx.plot(x, win, marker="s", color=COLORS["orange"], lw=1.5, label="Fraction of shapes won")
    bx.set_ylim(0, 1.05)
    bx.set_ylabel("Fraction of shapes where IME wins")
    lines = ax.get_lines()[:1] + bx.get_lines()
    ax.legend(lines, [l.get_label() for l in lines], loc="lower right")
    ax.set_title("Figure 2. Reuse across queries drives the IME crossover", weight="bold")
    fig.text(.5, -.01, "318-shape descriptive map; each point aggregates dimensions and candidate counts available at that M.", ha="center", fontsize=8)
    fig.tight_layout()
    save(fig, "fig2-m-axis-crossover")


def figure3_tile(boundary_rows):
    selected = [r for r in boundary_rows if int(r["dim"]) == 768 and int(r["nq"]) == 64 and r["method"] in ("m4-tail", "rvv-accum")]
    methods = ["m4-tail", "rvv-accum"]
    labels = ["IME M4 + tail", "RVV accum"]
    total, kernel = [], []
    for method in methods:
        rs = [r for r in selected if r["method"] == method]
        total.append(statistics.median(float(r["candidate_33_over_32_total"]) for r in rs))
        kernel.append(statistics.median(float(r["candidate_33_over_32_kernel"]) for r in rs))
    x = [0, 1]; width = .34
    fig, ax = plt.subplots(figsize=(6.6, 4.4))
    ax.bar([v-width/2 for v in x], total, width, label="Full call", color=COLORS["blue"])
    ax.bar([v+width/2 for v in x], kernel, width, label="Compute/copy", color=COLORS["orange"])
    ax.axhline(33/32, color="#333333", ls="--", lw=1, label="Useful-work increase: 33/32")
    for i, values in enumerate((total, kernel)):
        for j, value in enumerate(values):
            ax.text(j + (-width/2 if i == 0 else width/2), value + .025, f"{value:.2f}x", ha="center", fontsize=9)
    ax.set_xticks(x, labels)
    ax.set_ylim(0.9, 2.15)
    ax.set_ylabel("N=33 time / N=32 time")
    ax.set_title("Figure 3. One extra candidate triggers a second N32 tile", weight="bold")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=.2)
    fig.text(.5, -.01, "d=768, M=64; medians across two independent processes. Ratios are cross-shape descriptive comparisons.", ha="center", fontsize=8)
    fig.tight_layout()
    save(fig, "fig3-tile-boundary")


def figure4_cost(confirm_rows):
    data = sorted(confirm_rows, key=lambda r: float(r["ime_lifecycle_speedup"]))
    labels = [f"{r['dim']}/{r['nq']}/{r['nb']}" for r in data]
    x = range(len(data))
    fig, ax = plt.subplots(figsize=(10.2, 4.8))
    for field, label, color, marker in (
        ("ime_online_speedup", "Online", COLORS["orange"], "o"),
        ("ime_prepacked_speedup", "Prepacked", COLORS["green"], "s"),
        ("ime_lifecycle_speedup", "Lifecycle", COLORS["blue"], "D")):
        ax.plot(x, [float(r[field]) for r in data], marker=marker, ms=4, lw=1.4, color=color, label=label)
    ax.axhline(1, color="#333333", ls="--", lw=1)
    ax.set_yscale("log", base=2)
    ax.set_xticks(list(x), labels, rotation=55, ha="right", fontsize=7)
    ax.set_ylabel("Speedup vs fastest native-layout RVV")
    ax.set_xlabel("Shape d/M/N, ordered by lifecycle speedup")
    ax.set_title("Figure 4. Cost scope changes the apparent IME advantage", weight="bold")
    ax.legend(ncol=3, frameon=False)
    ax.grid(axis="y", alpha=.2)
    fig.text(.5, -.04, "Median of five process-level ratios. Prepacked excludes database preparation; lifecycle includes amortized preparation.", ha="center", fontsize=8)
    fig.tight_layout()
    save(fig, "fig4-cost-scopes")


def figure5_pmu(group_rows):
    shapes = [(128, 4, 32), (128, 5, 33), (768, 16, 512)]
    labels = ["Small/boundary\n128/4/32", "Tail\n128/5/33", "Clear win\n768/16/512"]
    cycles, inst = [], []
    for shape in shapes:
        cr, ir = [], []
        for run in ("m1m4-20260905-pmu-r1", "m1m4-20260905-pmu-r2"):
            cells = {r["method"]: r for r in group_rows if r["run_id"] == run and tuple(int(r[k]) for k in ("dim", "nq", "nb")) == shape}
            cr.append(float(cells["m4-tail"]["cycles_per_call"]) / float(cells["m1-only"]["cycles_per_call"]))
            ir.append(float(cells["m4-tail"]["instructions_per_call"]) / float(cells["m1-only"]["instructions_per_call"]))
        cycles.append(statistics.median(cr)); inst.append(statistics.median(ir))
    x = [0,1,2]; width=.34
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    ax.bar([v-width/2 for v in x], cycles, width, color=COLORS["blue"], label="Cycles")
    ax.bar([v+width/2 for v in x], inst, width, color=COLORS["orange"], label="Instructions")
    ax.axhline(1, color="#333333", ls="--", lw=1)
    for vals, off in ((cycles,-width/2),(inst,width/2)):
        for xx, value in zip(x, vals): ax.text(xx+off, value+.025, f"{value:.2f}", ha="center", fontsize=9)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 1.18)
    ax.set_ylabel("M4 count / M1-only count")
    ax.set_title("Figure 5. PMU evidence separates overhead from execution savings", weight="bold")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=.2)
    fig.text(.5, -.015, "Median across two independent PMU runs; five loop profiles per cell. Cache events unavailable.", ha="center", fontsize=8)
    fig.tight_layout()
    save(fig, "fig5-m1m4-pmu")


def figure6_layout(layout_rows):
    methods = ["scalar", "rvv-ref", "rvv-accum", "rvv-auto", "ime-online", "ime-prepacked", "ime-lifecycle"]
    labels = ["Scalar", "RVV-ref", "RVV-accum", "RVV-auto", "IME-online", "IME-prepacked", "IME-life"]
    shapes = [(32,64,512), (32,64,8192), (768,16,8192)]
    fig, axes = plt.subplots(1, 3, figsize=(11.4, 4.1), sharey=True)
    for ax, shape in zip(axes, shapes):
        vals=[]; lows=[]; highs=[]
        for method in methods:
            rs=[r for r in layout_rows if tuple(int(r[k]) for k in ("dim","nq","nb"))==shape and r["guard"]=="word" and r["method"]==method]
            assert len(rs)==1
            r=rs[0]; vals.append(float(r["median_ratio"])); lows.append(float(r["ci_low"])); highs.append(float(r["ci_high"]))
        colors=[COLORS["gray"]]*4+[COLORS["blue"]]*3
        ax.bar(range(len(methods)), vals, color=colors)
        ax.errorbar(range(len(methods)), vals, yerr=[[max(0,v-l) for v,l in zip(vals,lows)],[max(0,h-v) for v,h in zip(vals,highs)]], fmt="none", ecolor="#222222", capsize=2, lw=.8)
        ax.axhline(1,color="#333333",ls="--",lw=1)
        ax.set_xticks(range(len(methods)), labels, rotation=58, ha="right", fontsize=7)
        ax.set_title(f"d/M/N = {shape[0]}/{shape[1]}/{shape[2]}")
        ax.grid(axis="y",alpha=.2)
    axes[0].set_ylabel("Compact time / padded32 time")
    axes[0].set_ylim(.96,1.13)
    fig.suptitle("Figure 6. Padded output helps IME, not scalar or native-layout RVV", weight="bold")
    fig.text(.5, -.04, "Word guard; median of five process ratios with exploratory hierarchical 95% intervals. No compacting copy-back is timed.", ha="center", fontsize=8)
    fig.tight_layout()
    save(fig, "fig6-output-layout")


def main():
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite {OUT}")
    OUT.mkdir(parents=True)
    plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":9, "axes.spines.top":False,
                         "axes.spines.right":False, "pdf.fonttype":42, "savefig.transparent":False})
    inputs = [MAP, CONFIRM, M1_GROUPS, M1_BOUNDARIES, LAYOUT]
    map_rows, confirm_rows = rows(MAP), rows(CONFIRM)
    group_rows, boundary_rows, layout_rows = rows(M1_GROUPS), rows(M1_BOUNDARIES), rows(LAYOUT)
    figure1_heatmap(map_rows)
    figure2_m_axis(map_rows)
    figure3_tile(boundary_rows)
    figure4_cost(confirm_rows)
    figure5_pmu(group_rows)
    figure6_layout(layout_rows)
    manifest = {
        "schema":"student-paper-figures-v1",
        "script_sha256":hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),
        "matplotlib":matplotlib.__version__,
        "inputs":{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
        "figures":[f"fig{i}-{name}" for i,name in enumerate(("crossover-heatmap","m-axis-crossover","tile-boundary","cost-scopes","m1m4-pmu","output-layout"),1)],
        "notes":["Figure 1 and Figure 2 use the one-process-per-shape descriptive map.",
                 "Figure 4 uses medians of five process-level ratios.",
                 "Figure 5 uses existing scoped PMU evidence; cache counters were unavailable.",
                 "Figure 6 is stride-only attribution and excludes compacting copy-back."]
    }
    (OUT/"figure-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(manifest))

if __name__ == "__main__":
    main()
