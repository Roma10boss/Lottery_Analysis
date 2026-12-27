#!/usr/bin/env python3
"""
plot_progress.py — produce walk-forward progress charts from an audit
results JSON (as written by honest_audit.py).

Figures produced (all written to ./charts/):
  cumulative_matches.png   running mean of digit-set match per model
  rolling_matches.png      50-draw rolling mean of digit-set match per model
  cumulative_box_wins.png  cumulative box wins per model
  final_comparison.png     bar chart of final aggregate metrics
  draw_scatter.png         per-draw digit-set scatter, v7 vs v9
  summary_dashboard.png    4-panel hero figure combining the above

Usage:
    python3 plot_progress.py                              # data/audit_results.json
    python3 plot_progress.py data/audit_feb_dec_2026.json
    python3 plot_progress.py <path> --outdir custom_dir --dpi 200
"""

import argparse
import json
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np


MODELS = [
    ('v7_set_avg', 'v7.0 (Pure Recency)', '#1f77b4'),
    ('v9_set_avg', 'v9.0 (Frequency-Gap)', '#d62728'),
    ('rand_set_avg', 'Random baseline', '#7f7f7f'),
]
BOX_KEYS = [
    ('v7_box', 'v7.0', '#1f77b4'),
    ('v9_box', 'v9.0', '#d62728'),
    ('rand_box', 'Random', '#7f7f7f'),
]

# Expected digit-set overlap from chance alone (exact values):
#   ticket with 4 distinct digits (v7.0, v9.0):  4 * (1 - 0.9**4)
#   ticket with 4 i.i.d. digits (random):       10 * (1 - 0.9**4)**2
P_DIGIT_IN_DRAW = 1 - 0.9 ** 4
CHANCE_DISTINCT = 4 * P_DIGIT_IN_DRAW
CHANCE_IID = 10 * P_DIGIT_IN_DRAW ** 2

DPI = 160  # overwritten at runtime by --dpi
plt.rcParams.update({
    'font.size': 10,
    'axes.titlesize': 11,
    'axes.titleweight': 'bold',
    'axes.labelsize': 10,
    'legend.fontsize': 9,
    'figure.facecolor': 'white',
})


def load_audit(path):
    with open(path) as f:
        data = json.load(f)
    draws = data['draws']
    if not draws:
        print(f'No draws in {path}', file=sys.stderr)
        sys.exit(1)
    return data, draws


def running_mean(xs):
    xs = np.asarray(xs, dtype=float)
    return np.cumsum(xs) / np.arange(1, len(xs) + 1)


def rolling_mean(xs, window):
    xs = np.asarray(xs, dtype=float)
    if len(xs) < window:
        return xs.copy()
    pad = np.full(window - 1, np.nan)
    conv = np.convolve(xs, np.ones(window) / window, mode='valid')
    return np.concatenate([pad, conv])


def plot_cumulative(draws, outpath):
    n = np.arange(1, len(draws) + 1)
    plt.figure(figsize=(10, 5))
    for key, label, color in MODELS:
        series = running_mean([d[key] for d in draws])
        plt.plot(n, series, label=label, color=color, linewidth=1.8)
    plt.axhline(CHANCE_DISTINCT, color='k', linestyle=':', linewidth=1.2,
                label=f'chance, 4 distinct digits ({CHANCE_DISTINCT:.2f})')
    plt.axhline(CHANCE_IID, color='k', linestyle='--', linewidth=1,
                label=f'chance, random digits ({CHANCE_IID:.2f})')
    plt.xlabel('Draw number (walk-forward order)')
    plt.ylabel('Cumulative mean digit-set matches')
    plt.title('Walk-forward progress: cumulative mean digit-set matches')
    plt.legend(loc='upper right', fontsize=9)
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(outpath, dpi=DPI)
    plt.close()


def plot_rolling(draws, outpath, window=50):
    n = np.arange(1, len(draws) + 1)
    plt.figure(figsize=(10, 5))
    for key, label, color in MODELS:
        series = rolling_mean([d[key] for d in draws], window)
        plt.plot(n, series, label=label, color=color, linewidth=1.5)
    plt.xlabel('Draw number')
    plt.ylabel(f'{window}-draw rolling mean digit-set matches')
    plt.title(f'Rolling window performance ({window}-draw window)')
    plt.legend(loc='lower right', fontsize=9)
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(outpath, dpi=DPI)
    plt.close()


def plot_cumulative_box(draws, outpath):
    n = np.arange(1, len(draws) + 1)
    plt.figure(figsize=(10, 5))
    for key, label, color in BOX_KEYS:
        cum = np.cumsum([1 if d[key] else 0 for d in draws])
        plt.step(n, cum, where='post', label=label, color=color, linewidth=1.8)
    plt.xlabel('Draw number')
    plt.ylabel('Cumulative box wins')
    plt.title('Cumulative box wins over walk-forward')
    plt.legend(loc='upper left', fontsize=9)
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(outpath, dpi=DPI)
    plt.close()


def plot_final_comparison(draws, outpath):
    n = len(draws)
    labels = ['Avg set match', 'Avg best exact-pos', 'Box win %', 'Straight win %']

    def row(prefix):
        return [
            float(np.mean([d[f'{prefix}_set_avg'] for d in draws])),
            float(np.mean([d[f'{prefix}_exact'] for d in draws])),
            100.0 * sum(d[f'{prefix}_box'] for d in draws) / n,
            100.0 * sum(d[f'{prefix}_straight'] for d in draws) / n,
        ]

    v7 = row('v7')
    v9 = row('v9')
    rnd = row('rand')

    x = np.arange(len(labels))
    width = 0.27
    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(x - width, v7, width, label='v7.0', color='#1f77b4')
    ax.bar(x,         v9, width, label='v9.0', color='#d62728')
    ax.bar(x + width, rnd, width, label='Random', color='#7f7f7f')
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_title(f'Aggregate metrics over {n} draws')
    ax.legend(fontsize=9)
    ax.grid(axis='y', alpha=0.3)
    for i, group in enumerate([v7, v9, rnd]):
        for j, val in enumerate(group):
            ax.text(x[j] + (i - 1) * width, val, f'{val:.2f}',
                    ha='center', va='bottom', fontsize=8)
    plt.tight_layout()
    plt.savefig(outpath, dpi=DPI)
    plt.close()


def plot_draw_scatter(draws, outpath):
    v7 = np.array([d['v7_set_avg'] for d in draws])
    v9 = np.array([d['v9_set_avg'] for d in draws])
    jitter = 0.05
    rng = np.random.default_rng(0)
    plt.figure(figsize=(7, 7))
    plt.scatter(v7 + rng.normal(0, jitter, size=len(v7)),
                v9 + rng.normal(0, jitter, size=len(v9)),
                s=12, alpha=0.5, color='#333333')
    lo, hi = 0, 4
    plt.plot([lo, hi], [lo, hi], color='#888', linestyle='--', linewidth=1)
    plt.xlim(lo - 0.1, hi + 0.1)
    plt.ylim(lo - 0.1, hi + 0.1)
    plt.xlabel('v7.0 digit-set match (per draw)')
    plt.ylabel('v9.0 digit-set match (per draw)')
    plt.title('Per-draw comparison: v7.0 vs v9.0')
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(outpath, dpi=DPI)
    plt.close()


def plot_summary_dashboard(draws, outpath, meta):
    """4-panel hero figure: convergence, rolling, cumulative box wins, bar chart."""
    n_draws = len(draws)
    n = np.arange(1, n_draws + 1)

    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    (ax_cum, ax_roll), (ax_box, ax_bar) = axes

    # (a) cumulative digit-set match
    for key, label, color in MODELS:
        ax_cum.plot(n, running_mean([d[key] for d in draws]),
                    label=label, color=color, linewidth=1.8)
    ax_cum.axhline(CHANCE_DISTINCT, color='k', linestyle=':', linewidth=1.2,
                   label=f'chance, 4 distinct digits ({CHANCE_DISTINCT:.2f})')
    ax_cum.axhline(CHANCE_IID, color='k', linestyle='--', linewidth=1,
                   label=f'chance, random digits ({CHANCE_IID:.2f})')
    ax_cum.set_xlabel('Draw number')
    ax_cum.set_ylabel('Cumulative mean digit-set matches')
    ax_cum.set_title('(a) Convergence of digit-set metric')
    ax_cum.legend(loc='upper right')
    ax_cum.grid(alpha=0.3)

    # (b) rolling 50-draw mean
    for key, label, color in MODELS:
        ax_roll.plot(n, rolling_mean([d[key] for d in draws], 50),
                     label=label, color=color, linewidth=1.3)
    ax_roll.set_xlabel('Draw number')
    ax_roll.set_ylabel('50-draw rolling mean')
    ax_roll.set_title('(b) Rolling-window performance')
    ax_roll.legend(loc='lower right')
    ax_roll.grid(alpha=0.3)

    # (c) cumulative box wins
    for key, label, color in BOX_KEYS:
        cum = np.cumsum([1 if d[key] else 0 for d in draws])
        ax_box.step(n, cum, where='post', label=label, color=color, linewidth=1.8)
    ax_box.set_xlabel('Draw number')
    ax_box.set_ylabel('Cumulative box wins')
    ax_box.set_title('(c) Cumulative box wins')
    ax_box.legend(loc='upper left')
    ax_box.grid(alpha=0.3)

    # (d) aggregate bar chart
    def row(prefix):
        return [
            float(np.mean([d[f'{prefix}_set_avg'] for d in draws])),
            float(np.mean([d[f'{prefix}_exact'] for d in draws])),
            100.0 * sum(d[f'{prefix}_box'] for d in draws) / n_draws,
            100.0 * sum(d[f'{prefix}_straight'] for d in draws) / n_draws,
        ]
    labels = ['Set match', 'Best exact-pos', 'Box win %', 'Straight win %']
    v7, v9, rnd = row('v7'), row('v9'), row('rand')
    x = np.arange(len(labels)); width = 0.27
    ax_bar.bar(x - width, v7, width, label='v7.0', color='#1f77b4')
    ax_bar.bar(x,         v9, width, label='v9.0', color='#d62728')
    ax_bar.bar(x + width, rnd, width, label='Random', color='#7f7f7f')
    ax_bar.set_xticks(x)
    ax_bar.set_xticklabels(labels, fontsize=9)
    ax_bar.set_title('(d) Aggregate metrics')
    ax_bar.legend(loc='upper right')
    ax_bar.grid(axis='y', alpha=0.3)
    for i, group in enumerate([v7, v9, rnd]):
        for j, val in enumerate(group):
            ax_bar.text(x[j] + (i - 1) * width, val, f'{val:.2f}',
                        ha='center', va='bottom', fontsize=7.5)

    window = f"{meta.get('start_date', '?')} to {meta.get('end_date', '?')}"
    fig.suptitle(
        f'NY Win 4 walk-forward audit: {n_draws} draws ({window})',
        fontsize=13, fontweight='bold', y=0.995,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(outpath, dpi=DPI)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('audit_path', nargs='?', default='data/audit_results.json',
                        help='Path to audit JSON from honest_audit.py.')
    parser.add_argument('--outdir', default='charts',
                        help='Directory to write PNGs into.')
    parser.add_argument('--dpi', type=int, default=160,
                        help='Output DPI (default: 160).')
    args = parser.parse_args()

    global DPI
    DPI = args.dpi

    data, draws = load_audit(args.audit_path)
    os.makedirs(args.outdir, exist_ok=True)

    simple_plots = [
        (plot_cumulative,        'cumulative_matches.png'),
        (plot_rolling,           'rolling_matches.png'),
        (plot_cumulative_box,    'cumulative_box_wins.png'),
        (plot_final_comparison,  'final_comparison.png'),
        (plot_draw_scatter,      'draw_scatter.png'),
    ]

    print(f'Input:   {args.audit_path}')
    print(f'Draws:   {len(draws)}  ({data.get("start_date", "?")} to {data.get("end_date", "?")})')
    print(f'Output:  {args.outdir}/  (dpi={DPI})')
    for fn, name in simple_plots:
        out = os.path.join(args.outdir, name)
        fn(draws, out)
        print(f'  wrote  {out}')

    dashboard_out = os.path.join(args.outdir, 'summary_dashboard.png')
    plot_summary_dashboard(draws, dashboard_out, data)
    print(f'  wrote  {dashboard_out}')


if __name__ == '__main__':
    main()
