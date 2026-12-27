#!/usr/bin/env python3
"""
Backtest pure recency approach on EXP 6 period (April 7-17)
to validate expected performance improvement
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import pandas as pd
import numpy as np
from collections import Counter


def calculate_matches(actual, predicted):
    """Count matching digits between actual and predicted"""
    return len(set(actual) & set(predicted))


def get_digit_frequencies(recent_draws):
    """Calculate digit frequencies from recent draws"""
    all_digits = []
    for draw in recent_draws:
        all_digits.extend(draw)

    freq_counter = Counter(all_digits)
    total = len(all_digits)
    freq_probs = {d: freq_counter.get(d, 0) / total for d in range(10)}

    return freq_probs


def pure_recency_predict(recent_draws, n_tickets=4):
    """Generate predictions using pure recency"""
    digit_scores = get_digit_frequencies(recent_draws)

    # Sort by frequency
    sorted_digits = sorted(digit_scores.keys(), key=lambda x: digit_scores[x], reverse=True)

    # Generate 4 tickets using sliding windows
    tickets = []
    for i in range(n_tickets):
        ticket = sorted_digits[i:i+4]
        tickets.append(ticket)

    return tickets


def main():
    # Load data
    df = pd.read_csv('data/past_draws.csv')
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date', ascending=False).reset_index(drop=True)

    # EXP 6 period: April 7-17, 2026 (draws 1-17)
    exp6_actuals = [
        [8, 4, 4, 7],  # Draw 1 - April 7 Midday
        [0, 6, 9, 9],  # Draw 2 - April 7 Evening
        [6, 2, 2, 2],  # Draw 3 - April 8 Midday
        [8, 1, 5, 8],  # Draw 4 - April 8 Evening
        [2, 0, 2, 2],  # Draw 5 - April 9 Midday
        [8, 4, 4, 8],  # Draw 6 - April 9 Evening
        [0, 8, 5, 2],  # Draw 7 - April 10 Midday
        [7, 1, 8, 9],  # Draw 8 - April 10 Evening
        [8, 0, 9, 3],  # Draw 9 - April 11 Midday
        [4, 9, 1, 8],  # Draw 10 - April 11 Evening
        [7, 8, 8, 8],  # Draw 11 - April 12 Midday
        [8, 5, 3, 1],  # Draw 12 - April 12 Evening
        [7, 3, 0, 5],  # Draw 13 - April 13 Midday
        [1, 5, 9, 5],  # Draw 14 - April 13 Evening
        [2, 5, 0, 7],  # Draw 15 - April 14 Midday
        [9, 4, 8, 1],  # Draw 16 - April 17 Midday
        [6, 9, 7, 6],  # Draw 17 - April 17 Evening
    ]

    # Actual performance from EXP 6
    exp6_hybrid_avg = [2.25, 0.50, 0.75, 0.75, 2.50, 0.00, 1.75, 0.50, 1.00, 2.00, 0.50, 1.00, 1.50, 1.25, 1.00, 1.00, 1.25]

    print("=" * 80)
    print("PURE RECENCY BACKTEST - EXP 6 PERIOD")
    print("=" * 80)
    print()

    # Walk-forward backtest
    results = []

    for i, actual in enumerate(exp6_actuals):
        draw_num = i + 1

        # Get historical data for this point in time
        if i == 0:
            # First draw - use last 10 historical draws
            lookback = []
            for j in range(10):
                draw = [int(df.iloc[j][f'n{k}']) for k in range(1, 5)]
                lookback.append(draw)
        else:
            # Use last 10 actual draws (including previous test draws)
            start_idx = max(0, i - 10)
            lookback = exp6_actuals[start_idx:i]

            # If we don't have 10 draws yet, supplement with historical
            if len(lookback) < 10:
                needed = 10 - len(lookback)
                for j in range(needed):
                    draw = [int(df.iloc[j][f'n{k}']) for k in range(1, 5)]
                    lookback.append(draw)

        # Generate predictions
        tickets = pure_recency_predict(lookback, n_tickets=4)

        # Calculate matches
        matches = [calculate_matches(actual, ticket) for ticket in tickets]
        avg_matches = np.mean(matches)

        results.append({
            'draw_num': draw_num,
            'actual': actual,
            'tickets': tickets,
            'matches': matches,
            'avg_matches': avg_matches,
            'hybrid_avg': exp6_hybrid_avg[i]
        })

    # Display results
    print("Draw | Actual      | Pure Recency | Hybrid v5.5 | Improvement")
    print("-----|-------------|--------------|-------------|-------------")

    for r in results:
        actual_str = f"{r['actual'][0]}-{r['actual'][1]}-{r['actual'][2]}-{r['actual'][3]}"
        status = "ok" if r['avg_matches'] >= 1.5 else "~" if r['avg_matches'] >= 1.0 else "--"
        improvement = r['avg_matches'] - r['hybrid_avg']
        improvement_str = f"{improvement:+.2f}"

        print(f"  {r['draw_num']:2d} | {actual_str:11s} | {r['avg_matches']:4.2f} {status:2s}     | {r['hybrid_avg']:4.2f}      | {improvement_str}")

    print()
    print("=" * 80)
    print("SUMMARY STATISTICS")
    print("=" * 80)

    pure_avg = np.mean([r['avg_matches'] for r in results])
    hybrid_avg = np.mean([r['hybrid_avg'] for r in results])

    pure_excellent = sum(1 for r in results if r['avg_matches'] >= 2.0)
    pure_good = sum(1 for r in results if r['avg_matches'] >= 1.5)

    hybrid_excellent = sum(1 for r in results if r['hybrid_avg'] >= 2.0)
    hybrid_good = sum(1 for r in results if r['hybrid_avg'] >= 1.5)

    print(f"\nPure Recency v7.0:")
    print(f"  Average: {pure_avg:.2f} digits matched")
    print(f"  Excellent (≥2.0): {pure_excellent}/17 ({100*pure_excellent/17:.0f}%)")
    print(f"  Good (≥1.5): {pure_good}/17 ({100*pure_good/17:.0f}%)")

    print(f"\nHybrid v5.5 (actual):")
    print(f"  Average: {hybrid_avg:.2f} digits matched")
    print(f"  Excellent (≥2.0): {hybrid_excellent}/17 ({100*hybrid_excellent/17:.0f}%)")
    print(f"  Good (≥1.5): {hybrid_good}/17 ({100*hybrid_good/17:.0f}%)")

    print(f"\nImprovement:")
    print(f"  Average: {pure_avg - hybrid_avg:+.2f} ({100*(pure_avg - hybrid_avg)/hybrid_avg:+.1f}%)")
    print(f"  vs Random (1.25): {pure_avg - 1.25:+.2f} ({100*(pure_avg - 1.25)/1.25:+.1f}%)")
    print(f"  Meets 1.50 target: {'YES' if pure_avg >= 1.50 else 'NO'}")

    print()


if __name__ == '__main__':
    main()
