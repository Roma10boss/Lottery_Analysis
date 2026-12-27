#!/usr/bin/env python3
"""
AUDIT ALL MODELS — v7, v9, v10 + Random
=========================================
Walk-forward comparison of all prediction approaches on live API data.
Generates fresh predictions for the next draw from all three models.

Usage:
    python3 audit_all.py          # run audit + print today's predictions
    python3 audit_all.py predict  # print latest predictions only (skip re-fetch)
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import urllib.request
import csv
import io
import json
import random
import sys
import numpy as np
from datetime import datetime, timedelta
from collections import Counter


# ─── Predictors ───────────────────────────────────────────────────────────────

class PureRecencyPredictor:
    """v7.0 — 70% overall frequency + 30% positional over last 10 draws."""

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
    """v9.0 — positional frequency over 100 draws + overdue bonus."""

    def predict(self, recent_draws, lookback=50):
        gaps = {}
        for dig in range(10):
            apps = [i for i, draw in enumerate(recent_draws[:lookback]) if dig in draw]
            if not apps:
                gaps[dig] = True
            else:
                last = apps[0]
                avg_g = (np.mean([apps[i]-apps[i+1] for i in range(len(apps)-1)])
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
    """v10 — ensemble of 4 signals + block-design ticket coverage."""

    def predict(self, recent_draws):
        rec = self._recency(recent_draws, 10)
        pos = self._positional(recent_draws, 30)
        gap = self._gap(recent_draws, 50)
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
                avg_g = (np.mean([apps[i]-apps[i+1] for i in range(len(apps)-1)])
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
        """Sliding-window tickets over top-ranked digits (backtest showed block-design hurt by -0.045)."""
        r = sorted(scores, key=lambda x: scores[x], reverse=True)
        return [r[i:i+4] for i in range(n)]


class RandomBaseline:
    def generate_tickets(self, n=4, seed=None):
        rng = random.Random(seed)
        return [[rng.randint(0, 9) for _ in range(4)] for _ in range(n)]


# ─── Data fetching ─────────────────────────────────────────────────────────────

def fetch_all_win4_draws():
    print("Fetching Win4 data from NY State API...")
    url = 'https://data.ny.gov/api/views/hj4u-8nyt/rows.csv?accessType=DOWNLOAD'
    with urllib.request.urlopen(url, timeout=60) as resp:
        content = resp.read().decode('utf-8')
    reader = csv.DictReader(io.StringIO(content))
    rows = list(reader)
    print(f"  API returned {len(rows)} rows")

    cutoff = datetime(2026, 4, 20)
    draws = []
    for r in rows:
        try:
            date = datetime.strptime(r['Draw Date'], '%m/%d/%Y')
            if date < cutoff:
                continue
            for time_label, field in [('midday', 'Midday Win 4 #'), ('evening', 'Evening Win 4 #')]:
                val = r.get(field, '').strip().zfill(4)
                if len(val) == 4 and val.isdigit():
                    if date == cutoff and time_label == 'midday':
                        continue
                    draws.append({
                        'date': date.strftime('%Y-%m-%d'),
                        'time': time_label,
                        'actual': [int(val[i]) for i in range(4)]
                    })
        except Exception:
            continue

    draws.sort(key=lambda x: (x['date'], 0 if x['time'] == 'midday' else 1))
    print(f"  Found {len(draws)} draws from Apr 20 evening onwards")
    return draws


def load_pre_apr20_history(csv_path='data/past_draws.csv'):
    import pandas as pd
    df = pd.read_csv(csv_path)
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df[df['date'] <= '2026-04-20'].sort_values('date')
    rows = [[int(row['n1']), int(row['n2']), int(row['n3']), int(row['n4'])]
            for _, row in df.iterrows()]
    print(f"  Loaded {len(rows)} pre-Apr-20 draws as baseline")
    return rows


# ─── Scoring helpers ───────────────────────────────────────────────────────────

def digit_set_matches(tickets, actual):
    actual_set = set(actual)
    return np.mean([len(actual_set & set(t)) for t in tickets])


def exact_position_matches(tickets, actual):
    return max(sum(1 for a, b in zip(actual, t) if a == b) for t in tickets)


def any_box_win(tickets, actual):
    s = sorted(actual)
    return any(sorted(t) == s for t in tickets)


def any_straight_win(tickets, actual):
    return any(list(actual) == list(t) for t in tickets)


def top_straight_win(tickets, actual):
    """Check only the top-ranked ticket (tickets[0]) for a straight win."""
    return bool(tickets) and list(actual) == list(tickets[0])


# ─── Walk-forward ──────────────────────────────────────────────────────────────

def run_walkforward(new_draws, baseline_history):
    v7 = PureRecencyPredictor(lookback=10)
    v9 = FrequencyGapPredictor()
    v10 = EnsembleCoveragePredictor()
    rng = RandomBaseline()

    working = list(baseline_history)
    results = []
    random.seed(42)

    for i, draw_info in enumerate(new_draws, 1):
        actual = draw_info['actual']
        recent = list(reversed(working[-100:]))

        v7s = v7.predict(recent[:10])
        v7t = v7.generate_tickets(v7s)

        v9s = v9.predict(recent)
        v9t = v9.generate_tickets(v9s)

        v10s = v10.predict(recent)
        v10t = v10.generate_tickets(v10s)

        rt = rng.generate_tickets(n=4, seed=i * 7)

        results.append({
            'num': i,
            'date': draw_info['date'],
            'time': draw_info['time'],
            'actual': actual,
            'v7_tickets': v7t,
            'v9_tickets': v9t,
            'v10_tickets': v10t,
            'rand_tickets': rt,
            'v7_set_avg':   digit_set_matches(v7t, actual),
            'v9_set_avg':   digit_set_matches(v9t, actual),
            'v10_set_avg':  digit_set_matches(v10t, actual),
            'rand_set_avg': digit_set_matches(rt, actual),
            'v7_box':    any_box_win(v7t, actual),
            'v9_box':    any_box_win(v9t, actual),
            'v10_box':   any_box_win(v10t, actual),
            'rand_box':  any_box_win(rt, actual),
            'v7_straight':    any_straight_win(v7t, actual),
            'v9_straight':    any_straight_win(v9t, actual),
            'v10_straight':   any_straight_win(v10t, actual),
            'rand_straight':  any_straight_win(rt, actual),
            'v7_top_straight':    top_straight_win(v7t, actual),
            'v9_top_straight':    top_straight_win(v9t, actual),
            'v10_top_straight':   top_straight_win(v10t, actual),
            'rand_top_straight':  top_straight_win(rt, actual),
            'v7_exact':   exact_position_matches(v7t, actual),
            'v9_exact':   exact_position_matches(v9t, actual),
            'v10_exact':  exact_position_matches(v10t, actual),
            'rand_exact': exact_position_matches(rt, actual),
        })

        working.append(actual)

    return results, working


# ─── Reporting ─────────────────────────────────────────────────────────────────

def print_results(results):
    n = len(results)
    models = ['v7', 'v9', 'v10', 'rand']

    print()
    print("=" * 72)
    print("AGGREGATE RESULTS".center(72))
    print("=" * 72)
    print()
    print(f"{'Metric':<36} {'v7':>7} {'v9':>7} {'v10':>7} {'Random':>7}")
    print("-" * 60)

    # Avg digit-set
    avgs = {m: np.mean([r[f'{m}_set_avg'] for r in results]) for m in models}
    print(f"  {'Avg digit-set matches (0–4)':<34} "
          f"{avgs['v7']:>7.3f} {avgs['v9']:>7.3f} {avgs['v10']:>7.3f} {avgs['rand']:>7.3f}")

    # Avg best exact-position
    exacts = {m: np.mean([r[f'{m}_exact'] for r in results]) for m in models}
    print(f"  {'Avg best exact-pos matches (0–4)':<34} "
          f"{exacts['v7']:>7.3f} {exacts['v9']:>7.3f} {exacts['v10']:>7.3f} {exacts['rand']:>7.3f}")

    # Box win rate
    box = {m: sum(r[f'{m}_box'] for r in results) / n for m in models}
    print(f"  {'Box win rate':<34} "
          f"{box['v7']:>7.1%} {box['v9']:>7.1%} {box['v10']:>7.1%} {box['rand']:>7.1%}")

    # Straight win rate
    st = {m: sum(r[f'{m}_straight'] for r in results) / n for m in models}
    print(f"  {'Straight win rate':<34} "
          f"{st['v7']:>7.1%} {st['v9']:>7.1%} {st['v10']:>7.1%} {st['rand']:>7.1%}")

    print()
    print("HEAD-TO-HEAD (digit-set wins per draw):")
    for m in ['v7', 'v9']:
        v10_wins = sum(r['v10_set_avg'] > r[f'{m}_set_avg'] for r in results)
        m_wins   = sum(r[f'{m}_set_avg'] > r['v10_set_avg'] for r in results)
        ties     = n - v10_wins - m_wins
        print(f"  v10 vs {m}: v10={v10_wins}/{n}  {m}={m_wins}/{n}  tie={ties}/{n}")

    print()
    print("BOX WINS:")
    for model in models:
        wins = [r for r in results if r[f'{model}_box']]
        if not wins:
            print(f"  {model:>6}: 0 box wins")
        else:
            for w in wins:
                key = f'{model}_tickets'
                matching = [t for t in w[key] if sorted(t) == sorted(w['actual'])]
                ticket_str = str(matching[0]) if matching else '?'
                print(f"  {model:>6}: Draw #{w['num']:3d} {w['date']} {w['time'][0].upper()}  "
                      f"actual={w['actual']}  ticket={ticket_str}")

    print()
    print("ROLLING 20-DRAW WINDOWS (v10 vs v7):")
    print(f"  {'Window':<16}  {'v7':>6}  {'v9':>6}  {'v10':>6}  {'Leader':>7}")
    print(f"  {'-'*45}")
    for start in range(0, n, 20):
        end = min(start + 20, n)
        w = results[start:end]
        v7m  = np.mean([r['v7_set_avg']  for r in w])
        v9m  = np.mean([r['v9_set_avg']  for r in w])
        v10m = np.mean([r['v10_set_avg'] for r in w])
        best = max([('v7', v7m), ('v9', v9m), ('v10', v10m)], key=lambda x: x[1])[0]
        label = f"#{start+1}–{end}"
        print(f"  {label:<16}  {v7m:>6.3f}  {v9m:>6.3f}  {v10m:>6.3f}  {best:>7}")


def print_predictions(new_draws, working_rows):
    v7  = PureRecencyPredictor(lookback=10)
    v9  = FrequencyGapPredictor()
    v10 = EnsembleCoveragePredictor()

    recent = list(reversed(working_rows[-100:]))
    last   = new_draws[-1]
    last_dt = datetime.strptime(last['date'], '%Y-%m-%d')

    if last['time'] == 'midday':
        next_label = f"{last['date']} EVENING"
    else:
        next_label = f"{(last_dt + timedelta(days=1)).strftime('%Y-%m-%d')} MIDDAY"

    v7s  = v7.predict(recent[:10])
    v7t  = v7.generate_tickets(v7s)

    v9s  = v9.predict(recent)
    v9t  = v9.generate_tickets(v9s)

    v10s = v10.predict(recent)
    v10t = v10.generate_tickets(v10s)

    print("=" * 72)
    print("PREDICTIONS FOR NEXT DRAW".center(72))
    print("=" * 72)
    print()
    print(f"Last draw:  {last['date']} {last['time'].upper()} → {last['actual']}")
    print(f"Next draw:  {next_label}")
    print()
    print(f"  v7.0  tickets: {v7t}")
    print(f"  v9.0  tickets: {v9t}")
    print(f"  v10   tickets: {v10t}  (ensemble scoring + sliding window)")
    print()
    print("  Digit scores for next draw (v10 ensemble):")
    ranked = sorted(v10s, key=lambda x: v10s[x], reverse=True)
    for i, d in enumerate(ranked):
        bar = '█' * int(v10s[d] * 60)
        print(f"    Digit {d}: {v10s[d]:.4f}  {bar}{'  ← top-8' if i < 8 else ''}")
    print()
    print("  No statistical edge over random. Certified RNG.")

    return {
        'generated_at': datetime.now().isoformat(),
        'last_draw': last,
        'next_draw_label': next_label,
        'v7_tickets': v7t,
        'v9_tickets': v9t,
        'v10_tickets': v10t,
        'v10_digit_scores': {str(k): float(v) for k, v in v10s.items()},
    }


# ─── P&L simulation ───────────────────────────────────────────────────────────

def print_pnl(results):
    """
    Compare three bet strategies on actual walk-forward results.

    A) 4-ticket box      $0.50/ticket × 4 = $2/draw   → $100 payout (24-way box)
    B) Full expansion    $0.50 × 96 perms = $48/draw  → $2,500 payout (straight wins)
    C) Single straight   $1 on top ticket  = $1/draw   → $5,000 payout

    Win condition for A & B: any_box_win (sorted digits match any ticket).
    Win condition for C    : exact order match on ticket[0] only.

    Long-run EV per dollar:
      A (box):        -52%  (NY Win 4 box payout slightly penalizes vs straight)
      B (full exp):   -50%
      C (straight):   -50%
    Strategies B and C are identical EV per dollar; C just costs less to participate.
    """
    n = len(results)
    models = ['v7', 'v9', 'v10']

    print()
    print("=" * 72)
    print("P&L SIMULATION — 3 BET STRATEGIES".center(72))
    print("=" * 72)
    print()
    print("  A) 4-ticket box    $0.50/ticket × 4 = $2/draw    → $100 per win (24-way)")
    print("  B) Full expansion  $0.50 × 96 perms = $48/draw   → $2,500 per win (straight)")
    print("  C) Single straight $1 on top ticket  = $1/draw   → $5,000 per win (straight)")
    print()
    print(f"  {'Model':<6}  {'Strategy':<18}  {'Spent':>8}  {'Won':>8}  {'Net P&L':>9}  {'ROI':>8}  Wins")
    print(f"  {'-'*68}")

    for m in models:
        box_wins    = sum(1 for r in results if r[f'{m}_box'])
        top_st_wins = sum(1 for r in results if r.get(f'{m}_top_straight', False))

        rows = [
            ('A (box)',       n * 2.0,  box_wins * 100.0,     box_wins),
            ('B (full exp)',  n * 48.0, box_wins * 2500.0,    box_wins),
            ('C (straight)',  n * 1.0,  top_st_wins * 5000.0, top_st_wins),
        ]
        for label, spent, won, wins in rows:
            net = won - spent
            roi = net / spent
            print(f"  {m:<6}  {label:<18}  ${spent:>7.0f}  ${won:>7.0f}  ${net:>+8.0f}  {roi:>+7.1%}  {wins}")
        print()

    print(f"  Long-run expected ROI: -52% (box bets) / -50% (straight bets)")
    print(f"  {n} draws = small sample; results will vary significantly from long-run EV.")
    print()
    print("  KEY INSIGHT: Strategy B (full expansion) costs 24× more than Strategy C")
    print("  for the identical EV per dollar. Fewer tickets = same edge, less risk.")


# ─── Main ──────────────────────────────────────────────────────────────────────

def main():
    print("=" * 72)
    print("AUDIT ALL MODELS: v7.0 vs v9.0 vs v10".center(72))
    print(f"Run date: {datetime.now().strftime('%Y-%m-%d %H:%M')}".center(72))
    print("=" * 72)
    print()

    baseline = load_pre_apr20_history()
    new_draws = fetch_all_win4_draws()
    print()

    if not new_draws:
        print("ERROR: No draws fetched. Check internet / API.")
        return

    print(f"Running walk-forward on {len(new_draws)} draws (all three models)...")
    results, working_rows = run_walkforward(new_draws, baseline)
    print(f"Complete: {len(results)} draws evaluated.")

    print_results(results)
    print_pnl(results)

    preds = print_predictions(new_draws, working_rows)

    # Save full results
    n = len(results)
    out = {
        'run_date': datetime.now().isoformat(),
        'total_draws': n,
        'aggregate': {
            m: {
                'set_avg': float(np.mean([r[f'{m}_set_avg'] for r in results])),
                'box_rate': float(sum(r[f'{m}_box'] for r in results) / n),
                'straight_rate': float(sum(r[f'{m}_straight'] for r in results) / n),
                'top_straight_wins': int(sum(r.get(f'{m}_top_straight', False) for r in results)),
            }
            for m in ['v7', 'v9', 'v10', 'rand']
        },
        'pnl': {
            m: {
                'strategy_A': {
                    'cost': n * 2.0,
                    'won': sum(r[f'{m}_box'] for r in results) * 100.0,
                    'net': sum(r[f'{m}_box'] for r in results) * 100.0 - n * 2.0,
                },
                'strategy_B': {
                    'cost': n * 48.0,
                    'won': sum(r[f'{m}_box'] for r in results) * 2500.0,
                    'net': sum(r[f'{m}_box'] for r in results) * 2500.0 - n * 48.0,
                },
                'strategy_C': {
                    'cost': n * 1.0,
                    'won': sum(r.get(f'{m}_top_straight', False) for r in results) * 5000.0,
                    'net': sum(r.get(f'{m}_top_straight', False) for r in results) * 5000.0 - n * 1.0,
                },
            }
            for m in ['v7', 'v9', 'v10', 'rand']
        },
        'predictions': preds,
        'results': results,
    }
    with open('data/audit_v10.json', 'w') as f:
        json.dump(out, f, indent=2, default=str)
    print(f"\nFull results saved to data/audit_v10.json")


if __name__ == '__main__':
    import os
    os.chdir('/home/romegustave/Documents/Lottery_analysis/lottery-analysis')
    main()
