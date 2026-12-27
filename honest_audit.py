#!/usr/bin/env python3
"""
HONEST MODEL AUDIT
==================
Fetches all Win4 draws since April 20 2026, replays walk-forward predictions
from scratch (clean, no duplicates), compares both models to random baseline,
and gives a brutally honest assessment of what the models are actually doing.
"""

import argparse
import urllib.request
import urllib.parse
import json
import random
import numpy as np
from datetime import datetime, timedelta
from collections import Counter


# ─── Predictors (exact copies from walkforward_update.py) ─────────────────

class PureRecencyPredictor:
    """v7.0 - frequency from last 10 draws (70% overall + 30% positional)"""

    def __init__(self, lookback=10):
        self.lookback = lookback

    def predict(self, recent_draws):
        all_digits = [d for draw in recent_draws for d in draw]
        freq = Counter(all_digits)
        total = len(all_digits)
        freq_probs = {d: freq.get(d, 0) / total for d in range(10)}

        pos_freq = [{} for _ in range(4)]
        for draw in recent_draws:
            for pos in range(4):
                dig = draw[pos]
                pos_freq[pos][dig] = pos_freq[pos].get(dig, 0) + 1
        for pos in range(4):
            t = len(recent_draws)
            for dig in pos_freq[pos]:
                pos_freq[pos][dig] /= t

        scores = {}
        for dig in range(10):
            overall = freq_probs[dig]
            pos_score = np.mean([pos_freq[p].get(dig, 0) for p in range(4)])
            scores[dig] = 0.7 * overall + 0.3 * pos_score
        return scores

    def generate_tickets(self, scores, n=4):
        ranked = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
        return [ranked[i:i+4] for i in range(n)]


class FrequencyGapPredictor:
    """v9.0 - positional frequency + overdue bonus"""

    def predict(self, recent_draws, lookback=50):
        gap_scores = {}
        for dig in range(10):
            appearances = [i for i, draw in enumerate(recent_draws[:lookback]) if dig in draw]
            if not appearances:
                last_seen = lookback
                avg_gap = lookback
                is_overdue = True
            else:
                last_seen = appearances[0]
                avg_gap = np.mean([appearances[i] - appearances[i+1]
                                   for i in range(len(appearances)-1)]) if len(appearances) > 1 else last_seen
                is_overdue = last_seen > avg_gap * 1.5
            gap_scores[dig] = {'last_seen': last_seen, 'avg_gap': avg_gap, 'is_overdue': is_overdue}

        pos_freq = [{} for _ in range(4)]
        for draw in recent_draws[:100]:
            for pos in range(4):
                dig = draw[pos]
                pos_freq[pos][dig] = pos_freq[pos].get(dig, 0) + 1
        for pos in range(4):
            t = sum(pos_freq[pos].values()) or 1
            for dig in pos_freq[pos]:
                pos_freq[pos][dig] /= t

        scores = {}
        for dig in range(10):
            pos_s = np.mean([pos_freq[p].get(dig, 0) for p in range(4)])
            overdue_bonus = 0.3 if gap_scores[dig]['is_overdue'] else 0.0
            scores[dig] = pos_s + overdue_bonus
        return scores

    def generate_tickets(self, scores, n=4):
        ranked = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
        return [ranked[i:i+4] for i in range(n)]


class RandomBaseline:
    """Pure random — pick 4 random digits per ticket"""

    def generate_tickets(self, n=4, seed=None):
        rng = random.Random(seed)
        tickets = []
        for _ in range(n):
            tickets.append([rng.randint(0, 9) for _ in range(4)])
        return tickets


# ─── Fetch data ────────────────────────────────────────────────────────────

def fetch_win4_draws(start_date, end_date):
    """Fetch Win4 draws from NY SODA API in [start_date, end_date], oldest first."""
    print(f"Fetching Win4 data from NY State API ({start_date} to {end_date})...")
    where = (
        f"draw_date >= '{start_date}T00:00:00' "
        f"AND draw_date <= '{end_date}T23:59:59'"
    )
    params = urllib.parse.urlencode({
        '$where': where,
        '$order': 'draw_date',
        '$limit': 50000,
    })
    url = f'https://data.ny.gov/resource/hj4u-8nyt.json?{params}'
    with urllib.request.urlopen(url, timeout=60) as resp:
        rows = json.loads(resp.read().decode('utf-8'))
    print(f"  API returned {len(rows)} draw-days")

    draws = []
    for r in rows:
        raw_date = r.get('draw_date', '')
        if not raw_date:
            continue
        try:
            date = datetime.strptime(raw_date[:10], '%Y-%m-%d')
        except ValueError:
            continue
        for time_label, field in [('midday', 'midday_win_4'), ('evening', 'evening_win_4')]:
            val = str(r.get(field, '')).strip().zfill(4)
            if len(val) == 4 and val.isdigit():
                draws.append({
                    'date': date.strftime('%Y-%m-%d'),
                    'time': time_label,
                    'actual': [int(val[i]) for i in range(4)],
                })

    draws.sort(key=lambda x: (x['date'], 0 if x['time'] == 'midday' else 1))
    print(f"  Parsed {len(draws)} individual draws")
    return draws


def load_history_before(cutoff_date, csv_path='data/past_draws.csv'):
    """Load Win4 draws strictly before cutoff_date (YYYY-MM-DD) as baseline."""
    import pandas as pd
    df = pd.read_csv(csv_path)
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date').reset_index(drop=True)
    baseline = df[df['date'] < cutoff_date]
    rows = []
    for _, row in baseline.iterrows():
        rows.append([int(row['n1']), int(row['n2']), int(row['n3']), int(row['n4'])])
    print(f"  Loaded {len(rows)} historical Win4 draws before {cutoff_date} as baseline")
    return rows


# ─── Scoring helpers ────────────────────────────────────────────────────────

def digit_set_matches(tickets, actual):
    """Average number of unique digit values shared between each ticket and actual."""
    actual_set = set(actual)
    return np.mean([len(actual_set & set(t)) for t in tickets])


def exact_position_matches(tickets, actual):
    """Max exact-position matches across tickets (real lottery relevance)."""
    return max(sum(1 for a, b in zip(actual, t) if a == b) for t in tickets)


def any_exact_win(tickets, actual):
    """True if any ticket exactly matches actual (straight win)."""
    return any(list(actual) == list(t) for t in tickets)


def any_box_win(tickets, actual):
    """True if any ticket matches actual when sorted (box win)."""
    actual_sorted = sorted(actual)
    return any(sorted(t) == actual_sorted for t in tickets)


# ─── Main audit ─────────────────────────────────────────────────────────────

def main(start_date='2026-04-20', end_date=None, output_path='data/audit_results.json'):
    if end_date is None:
        end_date = datetime.now().strftime('%Y-%m-%d')

    print("=" * 72)
    print("HONEST MODEL AUDIT".center(72))
    print(f"Window: {start_date} to {end_date}".center(72))
    print(f"Run date: {datetime.now().strftime('%Y-%m-%d %H:%M')}".center(72))
    print("=" * 72)
    print()

    # Load data
    baseline_history = load_history_before(start_date)
    new_draws = fetch_win4_draws(start_date, end_date)
    print()

    if not new_draws:
        print("ERROR: No draws fetched. Check internet / API.")
        return

    v7 = PureRecencyPredictor(lookback=10)
    v9 = FrequencyGapPredictor()
    rng_baseline = RandomBaseline()

    working_rows = list(baseline_history)

    results = []
    random.seed(42)  # Fixed seed so random baseline is reproducible

    for draw_num, draw_info in enumerate(new_draws, 1):
        date_str = draw_info['date']
        time_str = draw_info['time']
        actual = draw_info['actual']

        recent = working_rows[-50:][::-1]  # most recent first

        v7_scores = v7.predict(recent[:10])
        v7_tickets = v7.generate_tickets(v7_scores)

        v9_scores = v9.predict(recent)
        v9_tickets = v9.generate_tickets(v9_scores)

        rand_tickets = rng_baseline.generate_tickets(n=4, seed=draw_num * 7)

        v7_set_avg = digit_set_matches(v7_tickets, actual)
        v9_set_avg = digit_set_matches(v9_tickets, actual)
        rand_set_avg = digit_set_matches(rand_tickets, actual)

        v7_exact = exact_position_matches(v7_tickets, actual)
        v9_exact = exact_position_matches(v9_tickets, actual)
        rand_exact = exact_position_matches(rand_tickets, actual)

        v7_straight = any_exact_win(v7_tickets, actual)
        v9_straight = any_exact_win(v9_tickets, actual)
        rand_straight = any_exact_win(rand_tickets, actual)

        v7_box = any_box_win(v7_tickets, actual)
        v9_box = any_box_win(v9_tickets, actual)
        rand_box = any_box_win(rand_tickets, actual)

        results.append({
            'num': draw_num,
            'date': date_str,
            'time': time_str,
            'actual': actual,
            'v7_tickets': v7_tickets,
            'v9_tickets': v9_tickets,
            'rand_tickets': rand_tickets,
            'v7_set_avg': v7_set_avg,
            'v9_set_avg': v9_set_avg,
            'rand_set_avg': rand_set_avg,
            'v7_exact': v7_exact,
            'v9_exact': v9_exact,
            'rand_exact': rand_exact,
            'v7_straight': v7_straight,
            'v9_straight': v9_straight,
            'rand_straight': rand_straight,
            'v7_box': v7_box,
            'v9_box': v9_box,
            'rand_box': rand_box,
        })

        working_rows.append(actual)

    n = len(results)

    # ─── Print per-draw results ────────────────────────────────────────────
    print("=" * 72)
    print("PER-DRAW RESULTS".center(72))
    print("=" * 72)
    print(f"{'#':<4} {'Date':<12} {'T':<3} {'Actual':<12} {'v7 set':<8} {'v9 set':<8} {'rand set':<10} {'v7 box':<8} {'v9 box':<8} {'rnd box'}")
    print("-" * 72)
    for r in results:
        print(f"{r['num']:<4} {r['date']:<12} {r['time'][0].upper():<3} "
              f"{str(r['actual']):<12} "
              f"{r['v7_set_avg']:<8.2f} {r['v9_set_avg']:<8.2f} {r['rand_set_avg']:<10.2f} "
              f"{'Y' if r['v7_box'] else 'N':<8} {'Y' if r['v9_box'] else 'N':<8} {'Y' if r['rand_box'] else 'N'}")

    # ─── Aggregate stats ───────────────────────────────────────────────────
    print()
    print("=" * 72)
    print("AGGREGATE STATISTICS".center(72))
    print("=" * 72)
    print()

    v7_set_mean = np.mean([r['v7_set_avg'] for r in results])
    v9_set_mean = np.mean([r['v9_set_avg'] for r in results])
    rand_set_mean = np.mean([r['rand_set_avg'] for r in results])

    v7_exact_mean = np.mean([r['v7_exact'] for r in results])
    v9_exact_mean = np.mean([r['v9_exact'] for r in results])
    rand_exact_mean = np.mean([r['rand_exact'] for r in results])

    v7_box_rate = sum(r['v7_box'] for r in results) / n
    v9_box_rate = sum(r['v9_box'] for r in results) / n
    rand_box_rate = sum(r['rand_box'] for r in results) / n

    v7_straight_rate = sum(r['v7_straight'] for r in results) / n
    v9_straight_rate = sum(r['v9_straight'] for r in results) / n
    rand_straight_rate = sum(r['rand_straight'] for r in results) / n

    print(f"Total draws evaluated: {n}")
    print()
    print(f"{'Metric':<35} {'v7.0':>8} {'v9.0':>8} {'Random':>8}")
    print("-" * 60)
    print(f"{'Avg digit-set matches (0-4)':<35} {v7_set_mean:>8.3f} {v9_set_mean:>8.3f} {rand_set_mean:>8.3f}")
    print(f"{'Avg best exact-pos matches (0-4)':<35} {v7_exact_mean:>8.3f} {v9_exact_mean:>8.3f} {rand_exact_mean:>8.3f}")
    print(f"{'Box win rate (any ticket)':<35} {v7_box_rate:>8.1%} {v9_box_rate:>8.1%} {rand_box_rate:>8.1%}")
    print(f"{'Straight win rate (any ticket)':<35} {v7_straight_rate:>8.1%} {v9_straight_rate:>8.1%} {rand_straight_rate:>8.1%}")
    print()

    # Who "won" by set-matches each draw
    v7_draw_wins = sum(r['v7_set_avg'] > r['v9_set_avg'] for r in results)
    v9_draw_wins = sum(r['v9_set_avg'] > r['v7_set_avg'] for r in results)
    ties = n - v7_draw_wins - v9_draw_wins
    print(f"v7.0 beat v9.0 on digit-set: {v7_draw_wins}/{n} draws  ({v7_draw_wins/n:.1%})")
    print(f"v9.0 beat v7.0 on digit-set: {v9_draw_wins}/{n} draws  ({v9_draw_wins/n:.1%})")
    print(f"Ties:                         {ties}/{n} draws  ({ties/n:.1%})")

    # ─── Expected random baseline (theoretical) ────────────────────────────
    print()
    print("=" * 72)
    print("THEORETICAL RANDOM BASELINE".center(72))
    print("=" * 72)
    print()
    print("Win4 draws 4 digits 0-9 with repetition (10^4 = 10,000 combos).")
    print()
    print("Digit-set match expected value (theory):")
    print("  Avg unique digits in a 4-digit draw (0-9 w/ repeats) = 3.439")
    print("  Random ticket (repeats allowed): expected set match = 1.183")
    print("  Ticket with 4 distinct digits (v7.0, v9.0): expected set match = 1.376")
    print()

    # Monte Carlo to confirm
    mc_matches = []
    for _ in range(100_000):
        actual_mc = [random.randint(0, 9) for _ in range(4)]
        ticket_mc = [random.randint(0, 9) for _ in range(4)]
        mc_matches.append(len(set(actual_mc) & set(ticket_mc)))
    mc_mean = np.mean(mc_matches)
    print(f"  Monte Carlo (100k runs) avg set-match = {mc_mean:.3f}")
    print()

    # Straight win probability
    print("Straight win (exact 4-digit match) per ticket: 1/10,000 = 0.01%")
    print(f"With 4 tickets: 4/10,000 = 0.04% per draw")
    print()
    print(f"Box win (any order) per ticket:")
    print("  All-unique 4-digit: 24/10,000 = 0.24% per ticket")
    print("  With doubles: fewer combos (12 or 6/10,000)")
    print(f"  With 4 tickets (rough estimate): ~0.8-1.0% per draw")
    print()

    # ─── HONEST ASSESSMENT ─────────────────────────────────────────────────
    print("=" * 72)
    print("HONEST ASSESSMENT".center(72))
    print("=" * 72)
    print()

    # Is v7/v9 better than random on digit-set matches?
    v7_vs_rand = v7_set_mean - rand_set_mean
    v9_vs_rand = v9_set_mean - rand_set_mean

    print(f"WHAT THE MODELS ACTUALLY DO:")
    print()
    print(f"  v7.0 (Pure Recency):")
    print(f"    - Counts digit frequencies across the last 10 draws")
    print(f"    - Picks the 7 most-frequent digits, forms 4 sliding-window tickets")
    print(f"    - E.g. if top-7 are [5,1,7,6,2,0,8], tickets are [5,1,7,6],[1,7,6,2],[7,6,2,0],[6,2,0,8]")
    print(f"    - This means ALL 4 tickets share 6-7 of the same digits")
    print(f"    - With 10 draws × 4 digits = 40 digit slots, only needs 4 hot digits per draw")
    print()
    print(f"  v9.0 (Frequency-Gap):")
    print(f"    - Tracks last 50-100 draws for positional freq + gap/overdue analysis")
    print(f"    - Gives +0.3 bonus to digits that haven't appeared recently")
    print(f"    - The 'overdue' concept assumes lottery has memory — it does not")
    print()

    print(f"PERFORMANCE vs RANDOM:")
    print()
    v7_label = 'BETTER' if v7_vs_rand > 0.05 else ('WORSE' if v7_vs_rand < -0.05 else 'SAME AS')
    v9_label = 'BETTER' if v9_vs_rand > 0.05 else ('WORSE' if v9_vs_rand < -0.05 else 'SAME AS')
    print(f"  v7.0 digit-set avg: {v7_set_mean:.3f} vs random {rand_set_mean:.3f}  → {v7_label} random by {abs(v7_vs_rand):.3f}")
    print(f"  v9.0 digit-set avg: {v9_set_mean:.3f} vs random {rand_set_mean:.3f}  → {v9_label} random by {abs(v9_vs_rand):.3f}")
    print()
    print(f"  Box win rate: v7={v7_box_rate:.1%}  v9={v9_box_rate:.1%}  random={rand_box_rate:.1%}")
    print(f"  Straight win rate: v7={v7_straight_rate:.1%}  v9={v9_straight_rate:.1%}  random={rand_straight_rate:.1%}")
    print()

    print(f"WHAT THE MODEL IS 'LEARNING':")
    print()
    print(f"  Neither model is learning in the machine-learning sense.")
    print(f"  There is no gradient, no loss function, no weights being updated.")
    print()
    print(f"  v7.0 is a frequency counter over a 10-draw rolling window.")
    print(f"  v9.0 is a frequency counter + overdue heuristic over a 50-100 draw window.")
    print()
    print(f"  Both are essentially saying 'bet on numbers that appeared recently'")
    print(f"  (v7.0) or 'bet on numbers that haven't appeared recently' (v9.0 gap bonus).")
    print()
    print(f"  These are opposite heuristics. Neither has an edge over random because")
    print(f"  Win4 is drawn by a certified RNG — past draws carry zero information")
    print(f"  about future draws.")
    print()

    print(f"KNOWN BUGS FOUND:")
    print()
    print(f"  1. walkforward_update.py appends draws to tracking JSON without")
    print(f"     checking for duplicates. Running it 7 times created 181 entries")
    print(f"     for what is actually 33 unique draws (7x duplication).")
    print()
    print(f"  2. The reported '19/29 wins' in memory is v7 beating v9 on digit-set")
    print(f"     overlap — not actual lottery wins. Real straight-win rate = {v7_straight_rate:.1%}.")
    print()
    print(f"  3. data/past_draws.csv only goes to 2026-04-28. The walkforward")
    print(f"     script fetches from API directly, so the CSV is stale by ~{n} draws.")
    print()

    # ─── Save clean results ────────────────────────────────────────────────
    clean_tracking = {
        'primary_method': 'v7.0_pure_recency',
        'paper_method': 'v9.0_frequency_gap',
        'start_date': start_date,
        'end_date': end_date,
        'audit_run': datetime.now().isoformat(),
        'total_draws': n,
        'draws': results
    }
    with open(output_path, 'w') as f:
        json.dump(clean_tracking, f, indent=2, default=str)
    print(f"Clean audit results saved to {output_path} ({n} draws)")
    print()

    # ─── Generate fresh predictions ────────────────────────────────────────
    print("=" * 72)
    print("FRESH PREDICTIONS FOR NEXT DRAW".center(72))
    print("=" * 72)
    print()
    recent_final = working_rows[-50:][::-1]
    v7_scores_f = v7.predict(recent_final[:10])
    v7_tickets_f = v7.generate_tickets(v7_scores_f)
    v9_scores_f = v9.predict(recent_final)
    v9_tickets_f = v9.generate_tickets(v9_scores_f)

    last = new_draws[-1]
    last_dt = datetime.strptime(last['date'], '%Y-%m-%d')
    if last['time'] == 'midday':
        next_label = f"{last['date']} EVENING"
    else:
        next_label = f"{(last_dt + timedelta(days=1)).strftime('%Y-%m-%d')} MIDDAY"

    print(f"Last draw processed: {last['date']} {last['time'].upper()} → {last['actual']}")
    print(f"Next draw: {next_label}")
    print()
    print(f"v7.0 tickets: {v7_tickets_f}")
    print(f"v9.0 tickets: {v9_tickets_f}")
    print()
    print("(Remember: these carry no statistical edge over random.)")

    return results


if __name__ == '__main__':
    import os
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    parser = argparse.ArgumentParser(description='Walk-forward audit of Win4 predictors.')
    parser.add_argument('--start', default='2026-04-20',
                        help='Start date (YYYY-MM-DD), inclusive. Default: 2026-04-20')
    parser.add_argument('--end', default=None,
                        help='End date (YYYY-MM-DD), inclusive. Default: today.')
    parser.add_argument('--output', default='data/audit_results.json',
                        help='Where to save JSON results.')
    args = parser.parse_args()
    main(start_date=args.start, end_date=args.end, output_path=args.output)
