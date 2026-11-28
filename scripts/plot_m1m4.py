#!/usr/bin/env python3
"""Scientific figures from validated CSVs; preserve both rounds and flags."""
import argparse
import csv
import hashlib
import json
import pathlib

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D


def read(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('analysis', type=pathlib.Path)
    parser.add_argument('output', type=pathlib.Path)
    args = parser.parse_args()
    contrasts = read(args.analysis/'contrasts.csv')
    boundaries = read(args.analysis/'boundaries.csv')
    groups = read(args.analysis/'groups.csv')
    args.output.mkdir(parents=True, exist_ok=False)
    plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'pdf.fonttype': 42})
    m_values = [1, 3, 4, 5, 7, 8, 9, 15, 16, 17, 64]
    x = {m: i for i, m in enumerate(m_values)}
    colors = ['#007c83', '#b7682b']
    fig, axes = plt.subplots(2, 2, figsize=(11.8, 8.2))
    for col, d in enumerate((128, 768)):
        ax, bx = axes[:, col]
        for round_id, style, offset in [('r1', '-', -.06), ('r2', '--', .06)]:
            run_id = 'm1m4-20260905-matrix-'+round_id
            for n, color in zip((32, 512), colors):
                rows = [r for r in contrasts if r['run_id']==run_id and int(r['dim'])==d and int(r['nb'])==n and r['contrast']=='m1_over_m4_total']
                rows.sort(key=lambda r: int(r['nq']))
                xs = [x[int(r['nq'])]+offset for r in rows]
                ys = [float(r['ratio']) for r in rows]
                ax.plot(xs, ys, style, color=color, lw=1, alpha=.85)
                for xx, yy, r in zip(xs, ys, rows):
                    ax.errorbar(xx, yy, yerr=[[max(0, yy-float(r['ci025']))], [max(0, float(r['ci975'])-yy)]],
                                fmt='o', ms=4, color=color, mfc=color if round_id=='r1' else 'white', capsize=2)
                    if r['unstable']=='True':
                        ax.plot(xx, yy, 'x', color='black', ms=7)
            rows = [r for r in boundaries if r['run_id']==run_id and int(r['dim'])==d and r['method']=='m4-tail']
            rows.sort(key=lambda r: int(r['nq']))
            for field, color in zip(('candidate_33_over_32_total', 'candidate_33_over_32_kernel'), colors):
                xs = [x[int(r['nq'])]+offset for r in rows]
                ys = [float(r[field]) for r in rows]
                bx.plot(xs, ys, style, marker='o', ms=4, color=color, mfc=color if round_id=='r1' else 'white', lw=1)
                for xx, yy, r in zip(xs, ys, rows):
                    if r['unstable']=='True':
                        bx.plot(xx, yy, 'x', color='black', ms=7)
        ax.set_title(f'd={d}: M4 full-call benefit over M1-only')
        bx.set_title(f'd={d}: M4 path across candidate tile boundary')
        for axis in (ax, bx):
            axis.set_xticks(range(len(m_values)), labels=m_values)
            axis.axhline(1, color='#555555', ls=':', lw=1)
            axis.grid(axis='y', alpha=.2)
            axis.set_xlabel('Query count M (categorical positions)')
        ax.set_ylabel('M1-only / M4+tail full-call time')
        bx.set_ylabel('N=33 / N=32 time (higher is worse)')
        ax.set_ylim(.85, 3.18)
        bx.set_ylim(.95, 2.06)
        ax.legend([Line2D([0], [0], color=c) for c in colors], ['N=32', 'N=512'], loc='upper left')
        bx.legend([Line2D([0], [0], color=c) for c in colors], ['Full call', 'Compute/copy phase'], loc='upper left' if col==0 else 'lower right')
    fig.suptitle('A100 INT8/IP: query preparation limits M4 gains; candidate tails add work', fontsize=13)
    fig.text(.05, .022, 'Filled / solid: r1. Open / dashed: r2. Black x: a compared full-call group exceeds CV=10%. CPU8; reported 1.8 GHz.\nTop: ratio of medians; exploratory 95% paired bootstrap intervals, 30 measured calls, 2,000 resamples, no multiplicity correction.\nBottom: cross-shape ratios of medians, not paired-input causal intervals. Both panels exclude one-time database preparation.\nCall timings include API/clock overhead and query preparation/free. All raw data, including unstable and no-speedup points, are retained.', fontsize=8)
    fig.tight_layout(rect=(0, .13, 1, .96))
    for extension in ('png', 'pdf'):
        fig.savefig(args.output/f'm1m4-boundaries.{extension}', dpi=180)
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(11.8, 4.5), sharey=True)
    methods = ['m1-only', 'm1-pack-control', 'm4-tail']
    for ax, shape in zip(axes, [(128, 4, 32), (128, 5, 33), (768, 16, 512)]):
        for round_id, style, offset in [('r1', '-', -.035), ('r2', '--', .035)]:
            cells = {r['method']: r for r in groups if r['run_id']=='m1m4-20260905-pmu-'+round_id and tuple(int(r[k]) for k in ('dim', 'nq', 'nb'))==shape}
            assert set(cells) >= set(methods)
            assert all(cells[m]['pmu_ineligible_count']=='0' and cells[m]['pmu_eligible_count']=='5' for m in methods)
            for metric, color in zip(('cycles_per_call', 'instructions_per_call'), colors):
                values = [float(cells[m][metric])/float(cells['m1-only'][metric]) for m in methods]
                ax.plot([i+offset for i in range(3)], values, style, marker='o', ms=5, color=color, mfc=color if round_id=='r1' else 'white', lw=1)
        ax.set_title(f'd={shape[0]}, M={shape[1]}, N={shape[2]}')
        ax.set_xticks(range(3), labels=['M1-only', 'M1 + pack\ncontrol', 'M4 + tail'])
        ax.axhline(1, color='#555555', ls=':', lw=1)
        ax.grid(axis='y', alpha=.2)
        ax.set_ylim(.2, 1.16)
    axes[0].set_ylabel('Per-call median count / M1-only count')
    axes[0].legend([Line2D([0], [0], color=c) for c in colors], ['Cycles', 'Instructions'], loc='lower left')
    fig.suptitle('Scoped PMU: large-query M4 savings, small-query preparation trade-offs', fontsize=13)
    fig.text(.05, .035, 'Filled / solid: r1. Open / dashed: r2. Five measured loop profiles per cell; descriptive medians. CPU8, one thread.\n2,048 calls/profile for small shapes; 256 for d=768, M=16, N=512. All counter running fractions = 100%; no scaling.\nPer-thread user + kernel region includes API calls and clock/loop overhead, excludes data setup and result observer.\nThis repeated-loop regime is separate from single-call timing. Cache counters are unavailable; counts do not establish DRAM traffic.', fontsize=8)
    fig.tight_layout(rect=(0, .24, 1, .94))
    for extension in ('png', 'pdf'):
        fig.savefig(args.output/f'm1m4-pmu.{extension}', dpi=180)
    plt.close(fig)
    files = ['groups.csv', 'contrasts.csv', 'boundaries.csv']
    metadata = dict(matplotlib=matplotlib.__version__, inputs={name: hashlib.sha256((args.analysis/name).read_bytes()).hexdigest() for name in files},
                    script_sha256=hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest())
    (args.output/'figure-manifest.json').write_text(json.dumps(metadata, indent=2)+'\n')
    print(json.dumps(metadata))


if __name__ == '__main__':
    main()
