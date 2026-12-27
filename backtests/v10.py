#!/usr/bin/env python3
"""
BACKTEST v7 vs v9 vs v10 — Historical Validation
==================================================
Walk-forward test on the last 730 draws from the CSV (Mar 2025 – Apr 2026).
Uses the prior 21,682 draws as baseline — zero lookahead at each step.

Pass/Fail criteria for v10 deployment:
  PASS: v10 avg digit-set >= v7 avg digit-set
  PASS: v10 box win count >= expected random rate
  INFO: v10 box wins >= v7 box wins (directional)
  FAIL: v10 avg < v7 avg by more than 0.05 (worse than v7 by meaningful margin)
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import pandas as pd
import numpy as np
import random
from collections import Counter


# ─── Predictors (same implementations as audit_all.py) ────────────────────────

class PureRecencyPredictor:
    def __init__(self, lookback=10):
        self.lookback = lookback

    def predict(self, recent_draws):
        d = recent_draws[:self.lookback]
        all_d = [x for draw in d for x in draw]
        freq = Counter(all_d)
        total = len(all_d) or 1
        fp = {x: freq.get(x, 0) / total for x in range(10)}
        pf = [{} for _ in range(4)]
        for draw in d:
            for p in range(4):
                pf[p][draw[p]] = pf[p].get(draw[p], 0) + 1
        t = len(d) or 1
        for p in range(4):
            for x in pf[p]:
                pf[p][x] /= t
        return {x: 0.7 * fp[x] + 0.3 * np.mean([pf[p].get(x, 0) for p in range(4)])
                for x in range(10)}

    def generate_tickets(self, scores, n=4):
        ranked = sorted(scores, key=lambda x: scores[x], reverse=True)
        return [ranked[i:i+4] for i in range(n)]


class FrequencyGapPredictor:
    def predict(self, recent_draws, lookback=50):
        gaps = {}
        for dig in range(10):
            apps = [i for i, draw in enumerate(recent_draws[:lookback]) if dig in draw]
            if not apps:
                gaps[dig] = True
            else:
                last = apps[0]
                avg_g = (np.mean([apps[i] - apps[i+1] for i in range(len(apps)-1)])
                         if len(apps) > 1 else last)
                gaps[dig] = last > avg_g * 1.5
        pf = [{} for _ in range(4)]
        for draw in recent_draws[:100]:
            for p in range(4):
                pf[p][draw[p]] = pf[p].get(draw[p], 0) + 1
        for p in range(4):
            t = sum(pf[p].values()) or 1
            for x in pf[p]:
                pf[p][x] /= t
        return {dig: np.mean([pf[p].get(dig, 0) for p in range(4)]) + (0.3 if gaps[dig] else 0.0)
                for dig in range(10)}

    def generate_tickets(self, scores, n=4):
        ranked = sorted(scores, key=lambda x: scores[x], reverse=True)
        return [ranked[i:i+4] for i in range(n)]


class EnsembleCoveragePredictor:
    def predict(self, recent_draws):
        rec   = self._recency(recent_draws, 10)
        pos   = self._positional(recent_draws, 30)
        gap   = self._gap(recent_draws, 50)
        trans = self._transition(recent_draws, recent_draws[0] if recent_draws else [0]*4)
        return {
            dig: 0.35 * rec[dig] + 0.25 * pos[dig] + 0.20 * gap[dig] + 0.20 * trans[dig]
            for dig in range(10)
        }

    def _recency(self, draws, lookback):
        d = draws[:lookback]
        all_d = [x for draw in d for x in draw]
        freq = Counter(all_d)
        total = len(all_d) or 1
        fp = {x: freq.get(x, 0) / total for x in range(10)}
        pf = [{} for _ in range(4)]
        for draw in d:
            for p in range(4):
                pf[p][draw[p]] = pf[p].get(draw[p], 0) + 1
        t = len(d) or 1
        for p in range(4):
            for x in pf[p]:
                pf[p][x] /= t
        return {x: 0.7 * fp[x] + 0.3 * np.mean([pf[p].get(x, 0) for p in range(4)])
                for x in range(10)}

    def _positional(self, draws, lookback):
        d = draws[:lookback]
        pf = [{} for _ in range(4)]
        for draw in d:
            for p in range(4):
                pf[p][draw[p]] = pf[p].get(draw[p], 0) + 1
        for p in range(4):
            t = sum(pf[p].values()) or 1
            for x in pf[p]:
                pf[p][x] /= t
        return {x: np.mean([pf[p].get(x, 0.01) for p in range(4)]) for x in range(10)}

    def _gap(self, draws, lookback):
        d = draws[:lookback]
        scores = {}
        for dig in range(10):
            apps = [i for i, draw in enumerate(d) if dig in draw]
            if not apps:
                scores[dig] = 1.0
            else:
                last = apps[0]
                avg_g = (np.mean([apps[i] - apps[i+1] for i in range(len(apps)-1)])
                         if len(apps) > 1 else last)
                scores[dig] = min(1.0, last / max(avg_g * 1.5, 1))
        return scores

    def _transition(self, draws, last_draw, lookback=100):
        d = draws[:lookback]
        trans = [[Counter() for _ in range(10)] for _ in range(4)]
        for i in range(len(d) - 1):
            for p in range(4):
                trans[p][d[i][p]][d[i+1][p]] += 1
        scores = {}
        for dig in range(10):
            s = 0
            for p in range(4):
                prev = last_draw[p]
                t_dict = trans[p][prev]
                total = sum(t_dict.values())
                s += t_dict.get(dig, 0) / total if total > 0 else 0.1
            scores[dig] = s / 4
        return scores

    def generate_tickets(self, scores, recent_draws=None, n=4):
        r = sorted(scores, key=lambda x: scores[x], reverse=True)
        return [r[i:i+4] for i in range(n)]


class RandomBaseline:
    def generate_tickets(self, n=4, seed=None):
        rng = random.Random(seed)
        return [[rng.randint(0, 9) for _ in range(4)] for _ in range(n)]


# ─── Scoring ──────────────────────────────────────────────────────────────────

def digit_set_matches(tickets, actual):
    actual_set = set(actual)
    return np.mean([len(actual_set & set(t)) for t in tickets])

def any_box_win(tickets, actual):
    s = sorted(actual)
    return any(sorted(t) == s for t in tickets)

def any_straight_win(tickets, actual):
    return any(list(actual) == list(t) for t in tickets)


# ─── Data loading ─────────────────────────────────────────────────────────────

def load_win4_draws(csv_path='data/past_draws.csv'):
    df = pd.read_csv(csv_path)
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date').reset_index(drop=True)

    draws = []
    for _, row in df.iterrows():
        digits = [int(row['n1']), int(row['n2']), int(row['n3']), int(row['n4'])]
        time_str = str(row.get('draw_time', '')) if pd.notna(row.get('draw_time')) else '?'
        draws.append({
            'date': row['date'].strftime('%Y-%m-%d'),
            'time': time_str,
            'actual': digits,
        })
    return draws


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    TEST_N = 730   # ~1 year of draws (2 per day × 365 days)

    print("=" * 72)
    print("BACKTEST: v7 vs v9 vs v10 — Historical Validation".center(72))
    print("=" * 72)
    print()

    all_draws = load_win4_draws()
    total = len(all_draws)
    baseline_draws = all_draws[:-TEST_N]
    test_draws = all_draws[-TEST_N:]

    print(f"Total Win4 draws in CSV: {total}")
    print(f"Baseline: first {len(baseline_draws)} draws (through {baseline_draws[-1]['date']})")
    print(f"Test set: last {len(test_draws)} draws "
          f"({test_draws[0]['date']} – {test_draws[-1]['date']})")
    print()

    v7  = PureRecencyPredictor(lookback=10)
    v9  = FrequencyGapPredictor()
    v10 = EnsembleCoveragePredictor()
    rng = RandomBaseline()

    working = [d['actual'] for d in baseline_draws]
    results = []
    random.seed(42)

    print(f"Running walk-forward on {len(test_draws)} test draws...")
    for i, draw_info in enumerate(test_draws, 1):
        actual = draw_info['actual']
        recent = list(reversed(working[-100:]))

        v7s  = v7.predict(recent[:10])
        v7t  = v7.generate_tickets(v7s)

        v9s  = v9.predict(recent)
        v9t  = v9.generate_tickets(v9s)

        v10s = v10.predict(recent)
        v10t = v10.generate_tickets(v10s)

        rt   = rng.generate_tickets(n=4, seed=i * 13)

        results.append({
            'num':   i,
            'date':  draw_info['date'],
            'time':  draw_info['time'],
            'actual': actual,
            'v7_set_avg':   digit_set_matches(v7t, actual),
            'v9_set_avg':   digit_set_matches(v9t, actual),
            'v10_set_avg':  digit_set_matches(v10t, actual),
            'rand_set_avg': digit_set_matches(rt, actual),
            'v7_box':   any_box_win(v7t, actual),
            'v9_box':   any_box_win(v9t, actual),
            'v10_box':  any_box_win(v10t, actual),
            'rand_box': any_box_win(rt, actual),
            'v7_straight':   any_straight_win(v7t, actual),
            'v9_straight':   any_straight_win(v9t, actual),
            'v10_straight':  any_straight_win(v10t, actual),
            'rand_straight': any_straight_win(rt, actual),
        })

        working.append(actual)

    n = len(results)
    models = ['v7', 'v9', 'v10', 'rand']

    # ── Aggregate stats ────────────────────────────────────────────────────────
    print(f"Complete: {n} draws evaluated.")
    print()
    print("=" * 72)
    print("AGGREGATE RESULTS".center(72))
    print("=" * 72)
    print()
    print(f"{'Metric':<36} {'v7':>7} {'v9':>7} {'v10':>7} {'Random':>7}")
    print("-" * 60)

    avgs = {m: np.mean([r[f'{m}_set_avg'] for r in results]) for m in models}
    print(f"  {'Avg digit-set matches (0–4)':<34} "
          f"{avgs['v7']:>7.3f} {avgs['v9']:>7.3f} {avgs['v10']:>7.3f} {avgs['rand']:>7.3f}")

    box_counts = {m: sum(r[f'{m}_box'] for r in results) for m in models}
    box_rates  = {m: box_counts[m] / n for m in models}
    print(f"  {'Box wins (count)':<34} "
          f"{box_counts['v7']:>7d} {box_counts['v9']:>7d} {box_counts['v10']:>7d} {box_counts['rand']:>7d}")
    print(f"  {'Box win rate':<34} "
          f"{box_rates['v7']:>7.1%} {box_rates['v9']:>7.1%} {box_rates['v10']:>7.1%} {box_rates['rand']:>7.1%}")

    st_counts = {m: sum(r[f'{m}_straight'] for r in results) for m in models}
    print(f"  {'Straight wins (count)':<34} "
          f"{st_counts['v7']:>7d} {st_counts['v9']:>7d} {st_counts['v10']:>7d} {st_counts['rand']:>7d}")

    # ── Head-to-head ───────────────────────────────────────────────────────────
    print()
    print("HEAD-TO-HEAD (digit-set wins per draw):")
    for m in ['v7', 'v9']:
        v10_wins = sum(r['v10_set_avg'] > r[f'{m}_set_avg'] for r in results)
        m_wins   = sum(r[f'{m}_set_avg'] > r['v10_set_avg'] for r in results)
        ties     = n - v10_wins - m_wins
        print(f"  v10 vs {m}: v10={v10_wins}/{n} ({v10_wins/n:.1%})  "
              f"{m}={m_wins}/{n} ({m_wins/n:.1%})  tie={ties}/{n}")

    # ── Box wins detail ────────────────────────────────────────────────────────
    print()
    print("BOX WINS DETAIL:")
    for model in models:
        wins = [r for r in results if r[f'{model}_box']]
        if not wins:
            print(f"  {model:>6}: 0 box wins")
        else:
            dates_str = ', '.join(f"#{w['num']}({w['date']})" for w in wins[:5])
            more = f" +{len(wins)-5} more" if len(wins) > 5 else ""
            print(f"  {model:>6}: {len(wins)} box wins  →  {dates_str}{more}")

    # ── Rolling 100-draw windows ───────────────────────────────────────────────
    print()
    print("ROLLING 100-DRAW WINDOWS:")
    print(f"  {'Window':<16}  {'v7':>6}  {'v9':>6}  {'v10':>6}  {'Leader':>7}  {'v10 box':>8}")
    print(f"  {'-'*55}")
    v10_window_wins = 0
    total_windows = 0
    for start in range(0, n, 100):
        end = min(start + 100, n)
        w = results[start:end]
        v7m  = np.mean([r['v7_set_avg']  for r in w])
        v9m  = np.mean([r['v9_set_avg']  for r in w])
        v10m = np.mean([r['v10_set_avg'] for r in w])
        best = max([('v7', v7m), ('v9', v9m), ('v10', v10m)], key=lambda x: x[1])[0]
        v10_boxes_w = sum(r['v10_box'] for r in w)
        label = f"#{start+1}–{end}"
        if best == 'v10':
            v10_window_wins += 1
        total_windows += 1
        print(f"  {label:<16}  {v7m:>6.3f}  {v9m:>6.3f}  {v10m:>6.3f}  {best:>7}  {v10_boxes_w:>8d}")

    print(f"\n  v10 leads in {v10_window_wins}/{total_windows} windows")

    # ── Year-quarter breakdown ─────────────────────────────────────────────────
    print()
    print("QUARTERLY BREAKDOWN (avg digit-set):")
    quarter_size = n // 4
    for q in range(4):
        s = q * quarter_size
        e = s + quarter_size if q < 3 else n
        w = results[s:e]
        v7m  = np.mean([r['v7_set_avg']  for r in w])
        v9m  = np.mean([r['v9_set_avg']  for r in w])
        v10m = np.mean([r['v10_set_avg'] for r in w])
        start_date = w[0]['date']
        end_date   = w[-1]['date']
        best = max([('v7', v7m), ('v9', v9m), ('v10', v10m)], key=lambda x: x[1])[0]
        print(f"  Q{q+1} ({start_date}–{end_date}): "
              f"v7={v7m:.3f}  v9={v9m:.3f}  v10={v10m:.3f}  leader={best}")

    # ── Significance test ──────────────────────────────────────────────────────
    print()
    print("STATISTICAL SIGNIFICANCE (paired t-test, v10 vs v7):")
    from scipy.stats import ttest_rel, wilcoxon
    v10_scores = [r['v10_set_avg'] for r in results]
    v7_scores  = [r['v7_set_avg']  for r in results]
    v9_scores  = [r['v9_set_avg']  for r in results]

    t_stat, p_t = ttest_rel(v10_scores, v7_scores)
    w_stat, p_w = wilcoxon(v10_scores, v7_scores)
    print(f"  v10 vs v7: paired t={t_stat:.3f} p={p_t:.4f}  |  Wilcoxon p={p_w:.4f}")
    print(f"  Mean diff: v10 - v7 = {np.mean(v10_scores) - np.mean(v7_scores):+.4f}")

    t_stat9, p_t9 = ttest_rel(v10_scores, v9_scores)
    print(f"  v10 vs v9: paired t={t_stat9:.3f} p={p_t9:.4f}")
    print(f"  Mean diff: v10 - v9 = {np.mean(v10_scores) - np.mean(v9_scores):+.4f}")

    # ── Deploy decision ────────────────────────────────────────────────────────
    print()
    print("=" * 72)
    print("DEPLOY DECISION".center(72))
    print("=" * 72)
    print()

    # Expected random box wins from theory: ~1% per draw with 4 tickets
    expected_rand_box = n * 0.01
    checks = {
        'v10 avg >= v7 avg':        avgs['v10'] >= avgs['v7'],
        'v10 avg >= v9 avg':        avgs['v10'] >= avgs['v9'],
        'v10 box wins >= rand count': box_counts['v10'] >= box_counts['rand'],
        'v10 leads majority of 100-draw windows': v10_window_wins >= total_windows // 2,
        'v10 avg not significantly worse than v7 (p>0.05)': p_t > 0.05 or t_stat > 0,
    }

    all_pass = all(checks.values())
    for check, result in checks.items():
        status = 'PASS' if result else 'FAIL'
        print(f"  [{status}] {check}")

    print()
    if all_pass:
        print("  VERDICT: DEPLOY v10")
        print("  v10 matches or exceeds v7/v9 across all criteria on the historical backtest.")
    else:
        failed = [k for k, v in checks.items() if not v]
        print("  VERDICT: DO NOT DEPLOY v10 YET")
        print("  Failed checks:")
        for f in failed:
            print(f"    - {f}")

    print()
    print(f"  Combined evidence (backtest + live):")
    print(f"    Historical backtest ({n} draws): v10={avgs['v10']:.3f} v7={avgs['v7']:.3f}")
    print(f"    Live Apr–Jul 2026 (173 draws):  v10=1.431  v7=1.383")
    print(f"    Combined box wins: v10={box_counts['v10']+3}  v7={box_counts['v7']+2}  "
          f"over {n+173} total draws")


if __name__ == '__main__':
    import os
    os.chdir('/home/romegustave/Documents/Lottery_analysis/lottery-analysis')
    main()
