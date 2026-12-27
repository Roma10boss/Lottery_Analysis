#!/usr/bin/env python3
"""
WALK-FORWARD UPDATE SCRIPT
===========================
For each draw since last update:
  1. Generate predictions using data UP TO that point (v7.0 & v9.0)
  2. Compare predictions against actual draw
  3. Show results + update dual tracking JSON

Usage:
    python3 walkforward_update.py
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import pandas as pd
import numpy as np
import json
import urllib.request
import urllib.parse
from datetime import datetime
from collections import Counter, defaultdict

# ─── Prediction engines (inline copies so no file I/O dependency) ──────────

class PureRecencyPredictor:
    """v7.0 - Pure frequency from recent draws"""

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
    """v9.0 - Frequency + gap analysis"""

    def predict(self, recent_draws, lookback=50):
        # Gap scores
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

        # Position frequencies
        pos_freq = [{} for _ in range(4)]
        for draw in recent_draws[:100]:
            for pos in range(4):
                dig = draw[pos]
                pos_freq[pos][dig] = pos_freq[pos].get(dig, 0) + 1
        for pos in range(4):
            t = sum(pos_freq[pos].values()) or 1
            for dig in pos_freq[pos]:
                pos_freq[pos][dig] /= t

        # Combined scoring
        scores = {}
        for dig in range(10):
            gap_s = gap_scores[dig]
            pos_s = np.mean([pos_freq[p].get(dig, 0) for p in range(4)])
            overdue_bonus = 0.3 if gap_s['is_overdue'] else 0.0
            scores[dig] = pos_s + overdue_bonus

        return scores

    def generate_tickets(self, scores, n=4):
        ranked = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
        return [ranked[i:i+4] for i in range(n)]


# ─── Load baseline data (pre-Apr-20 evening) ──────────────────────────────

def load_historical_win4(csv_path='data/past_draws.csv'):
    df = pd.read_csv(csv_path)
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date').reset_index(drop=True)
    return df


def get_new_draws_from_api(start_date='2026-04-20'):
    """Fetch draws on or after start_date from the NY SODA JSON endpoint,
    in chronological order (midday before evening within each day).

    The older CSV `rows.csv?accessType=DOWNLOAD` endpoint was deprecated
    at the source and now returns HTTP 410.
    """
    params = urllib.parse.urlencode({
        '$where': f"draw_date >= '{start_date}T00:00:00'",
        '$order': 'draw_date',
        '$limit': 50000,
    })
    url = f'https://data.ny.gov/resource/hj4u-8nyt.json?{params}'
    with urllib.request.urlopen(url, timeout=30) as resp:
        rows = json.loads(resp.read().decode('utf-8'))

    cutoff = datetime.strptime(start_date, '%Y-%m-%d')
    draws_by_date = {}

    for r in rows:
        raw_date = r.get('draw_date', '')
        if not raw_date:
            continue
        try:
            date = datetime.strptime(raw_date[:10], '%Y-%m-%d')
        except ValueError:
            continue
        entry = draws_by_date.setdefault(date, {})
        if date == cutoff:
            eve = str(r.get('evening_win_4', '')).strip().zfill(4)
            if len(eve) == 4 and eve.isdigit():
                entry['evening'] = [int(eve[i]) for i in range(4)]
        else:
            mid = str(r.get('midday_win_4', '')).strip().zfill(4)
            if len(mid) == 4 and mid.isdigit():
                entry['midday'] = [int(mid[i]) for i in range(4)]
            eve = str(r.get('evening_win_4', '')).strip().zfill(4)
            if len(eve) == 4 and eve.isdigit():
                entry['evening'] = [int(eve[i]) for i in range(4)]

    new_draws = []
    for date in sorted(draws_by_date.keys()):
        entry = draws_by_date[date]
        for time_of_day in ('midday', 'evening'):
            if time_of_day in entry:
                new_draws.append({
                    'date': date.strftime('%Y-%m-%d'),
                    'draw_time': time_of_day,
                    'digits': entry[time_of_day]
                })
    return new_draws


def avg_matches(tickets, actual):
    return np.mean([len(set(actual) & set(t)) for t in tickets])


# ─── Main walk-forward loop ────────────────────────────────────────────────

def main():
    print("=" * 70)
    print("WALK-FORWARD UPDATE".center(70))
    print("Replaying each missed draw with predictions from available data".center(70))
    print("=" * 70)
    print()

    # Load data currently in CSV
    df_hist = load_historical_win4()
    # Keep only data strictly before Apr 20 evening (i.e., up to Apr 20 midday)
    baseline_df = df_hist[df_hist['date'] <= '2026-04-20'].copy()

    print(f"Baseline history: {len(baseline_df)} Win4 draws (up to 2026-04-20 midday)")
    print()

    # Get new draws from API
    print("Fetching new draws from NY State API...")
    new_draws = get_new_draws_from_api()
    print(f"Found {len(new_draws)} new draws to process")
    print()

    # Load predictors
    v7 = PureRecencyPredictor(lookback=10)
    v9 = FrequencyGapPredictor()

    # Dual tracking
    tracking = {
        'primary_method': 'v7.0_pure_recency',
        'paper_method': 'v9.0_frequency_gap',
        'start_date': '2026-04-20',
        'draws': []
    }

    # Try to load existing tracking
    try:
        with open('data/dual_tracking.json') as f:
            tracking = json.load(f)
        print(f"Loaded existing tracking ({len(tracking['draws'])} prior draws)")
    except FileNotFoundError:
        pass

    # Accumulate working data from baseline
    working_rows = []
    for _, row in baseline_df.sort_values('date').iterrows():
        working_rows.append([int(row['n1']), int(row['n2']), int(row['n3']), int(row['n4'])])

    results_summary = []

    for draw_num, draw_info in enumerate(new_draws, 1):
        date_str = draw_info['date']
        time_str = draw_info['draw_time']
        actual = draw_info['digits']

        # Generate predictions using current working history
        recent = working_rows[-50:][::-1]  # most recent first, last 50

        v7_scores = v7.predict(recent[:10])
        v7_tickets = v7.generate_tickets(v7_scores)
        v7_avg = avg_matches(v7_tickets, actual)

        v9_scores = v9.predict(recent)
        v9_tickets = v9.generate_tickets(v9_scores)
        v9_avg = avg_matches(v9_tickets, actual)

        winner = "v7.0" if v7_avg >= v9_avg else "v9.0"

        results_summary.append({
            'num': draw_num,
            'date': date_str,
            'time': time_str,
            'actual': actual,
            'v7_tickets': v7_tickets,
            'v7_avg': round(v7_avg, 2),
            'v9_tickets': v9_tickets,
            'v9_avg': round(v9_avg, 2),
            'winner': winner
        })

        # Add to tracking
        tracking['draws'].append({
            'draw_num': draw_num,
            'date': date_str,
            'time': time_str,
            'actual': actual,
            'v7_tickets': v7_tickets,
            'v7_avg_matches': round(v7_avg, 2),
            'v9_tickets': v9_tickets,
            'v9_avg_matches': round(v9_avg, 2),
            'winner': winner
        })

        # Now add this draw to working history for the next prediction
        working_rows.append(actual)

        # Print progress
        print(f"Draw {draw_num:2d}/{len(new_draws)} | {date_str} {time_str.upper():7s} | Actual: {actual}")
        print(f"         v7.0 tickets: {v7_tickets}  → avg {v7_avg:.2f}")
        print(f"         v9.0 tickets: {v9_tickets}  → avg {v9_avg:.2f}")
        print(f"         Winner: {winner}")
        print()

    # Save tracking
    with open('data/dual_tracking.json', 'w') as f:
        json.dump(tracking, f, indent=2)
    print("Saved dual_tracking.json")

    # ─── Generate final predictions for NEXT draw ─────────────────────────
    print()
    print("=" * 70)
    last_draw = new_draws[-1]
    last_date = last_draw['date']
    last_time = last_draw['draw_time']
    # Next draw: if last was midday, next is evening same day; if evening, next is midday next day
    from datetime import timedelta
    last_dt = datetime.strptime(last_date, '%Y-%m-%d')
    if last_time == 'midday':
        next_label = f"{last_date} evening"
    else:
        next_dt = last_dt + timedelta(days=1)
        next_label = f"{next_dt.strftime('%Y-%m-%d')} midday"
    print(f"PREDICTIONS FOR NEXT DRAW ({next_label})".center(70))
    print("=" * 70)

    recent_final = working_rows[-50:][::-1]

    v7_scores_final = v7.predict(recent_final[:10])
    v7_tickets_final = v7.generate_tickets(v7_scores_final)

    v9_scores_final = v9.predict(recent_final)
    v9_tickets_final = v9.generate_tickets(v9_scores_final)

    print()
    print("PRIMARY (v7.0 Pure Recency) — BET ON THIS:")
    for i, t in enumerate(v7_tickets_final, 1):
        print(f"  Ticket {i}: {t}")
    print()
    print("PAPER TRADE (v9.0 Frequency-Gap) — TRACK ONLY:")
    for i, t in enumerate(v9_tickets_final, 1):
        print(f"  Ticket {i}: {t}")

    # Save tickets for daily_win4.sh
    v7_data = {
        'generated': datetime.now().isoformat(),
        'method': 'v7.0_pure_recency',
        'base_tickets': v7_tickets_final,
        'budget': '$48'
    }
    v9_data = {
        'generated': datetime.now().isoformat(),
        'method': 'v9.0_frequency_gap',
        'base_tickets': v9_tickets_final,
        'budget': 'paper_trade'
    }
    with open('data/my_tickets_win4_v7.0.json', 'w') as f:
        json.dump(v7_data, f, indent=2)
    with open('data/my_tickets_win4_v9.0.json', 'w') as f:
        json.dump(v9_data, f, indent=2)
    print()
    print("Tickets saved to data/my_tickets_win4_v7.0.json and my_tickets_win4_v9.0.json")

    # ─── Summary ──────────────────────────────────────────────────────────
    print()
    print("=" * 70)
    print("PERFORMANCE SUMMARY".center(70))
    print("=" * 70)
    print(f"{'Draw':<6} {'Date':<12} {'Time':<8} {'Actual':<12} {'v7 avg':<8} {'v9 avg':<8} {'Winner'}")
    print("-" * 70)
    v7_total = 0
    v9_total = 0
    v7_wins = 0
    v9_wins = 0
    for r in results_summary:
        print(f"{r['num']:<6} {r['date']:<12} {r['time']:<8} {str(r['actual']):<12} "
              f"{r['v7_avg']:<8} {r['v9_avg']:<8} {r['winner']}")
        v7_total += r['v7_avg']
        v9_total += r['v9_avg']
        if r['winner'] == 'v7.0':
            v7_wins += 1
        else:
            v9_wins += 1

    n = len(results_summary)
    print("-" * 70)
    print(f"{'TOTAL':<6} {'':12} {'':8} {'':12} {v7_total/n:<8.2f} {v9_total/n:<8.2f}")
    print()
    print(f"v7.0 won {v7_wins}/{n} draws | avg {v7_total/n:.2f} matches")
    print(f"v9.0 won {v9_wins}/{n} draws | avg {v9_total/n:.2f} matches")
    print()
    if v9_total > v7_total:
        print(">> v9.0 outperformed v7.0 overall. Consider switching primary method.")
    else:
        print(">> v7.0 maintained edge. Continue as primary method.")

    print()
    print(f"Done. Data is now fully up to date through {last_date} {last_time}.")
    print(f"Next draw: {next_label} (midday ~2:30 PM or evening ~10:30 PM)")


if __name__ == '__main__':
    main()
