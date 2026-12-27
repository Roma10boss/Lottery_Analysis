#!/usr/bin/env python3
"""
Backtest the frequency-gap pipeline on EXP 6 period
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import numpy as np
import importlib.util

# Load the frequency-gap module
spec = importlib.util.spec_from_file_location("freqgap", "generate_win4_v9.0_frequency_gap.py")
freqgap_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(freqgap_module)

FrequencyGapPipeline = freqgap_module.FrequencyGapPipeline
generate_tickets = freqgap_module.generate_tickets


def calculate_matches(actual, predicted):
    """Count matching digits"""
    return len(set(actual) & set(predicted))


def main():
    # EXP 6 period draws
    exp6_actuals = [
        [8, 4, 4, 7],  # Draw 1
        [0, 6, 9, 9],  # Draw 2
        [6, 2, 2, 2],  # Draw 3
        [8, 1, 5, 8],  # Draw 4
        [2, 0, 2, 2],  # Draw 5
        [8, 4, 4, 8],  # Draw 6
        [0, 8, 5, 2],  # Draw 7
        [7, 1, 8, 9],  # Draw 8
        [8, 0, 9, 3],  # Draw 9
        [4, 9, 1, 8],  # Draw 10
        [7, 8, 8, 8],  # Draw 11
        [8, 5, 3, 1],  # Draw 12
        [7, 3, 0, 5],  # Draw 13
        [1, 5, 9, 5],  # Draw 14
        [2, 5, 0, 7],  # Draw 15
        [9, 4, 8, 1],  # Draw 16
        [6, 9, 7, 6],  # Draw 17
    ]

    # Historical data
    import pandas as pd
    df = pd.read_csv('data/past_draws.csv')
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date', ascending=False).reset_index(drop=True)

    # Actual performance from other approaches
    hybrid_avg = [2.25, 0.50, 0.75, 0.75, 2.50, 0.00, 1.75, 0.50, 1.00, 2.00, 0.50, 1.00, 1.50, 1.25, 1.00, 1.00, 1.25]
    pure_recency_avg = [0.75, 1.25, 0.00, 0.75, 1.00, 0.25, 1.75, 1.00, 1.75, 1.75, 0.25, 1.25, 1.50, 1.50, 2.00, 1.75, 1.50]
    adaptive_avg = [1.25, 0.50, 0.00, 1.50, 0.75, 0.75, 2.25, 1.00, 0.75, 0.75, 0.50, 0.75, 1.00, 1.75, 1.25, 2.00, 1.00]

    print("=" * 80)
    print("FREQUENCY-GAP PIPELINE BACKTEST - EXP 6 PERIOD")
    print("=" * 80)
    print()

    pipeline = FrequencyGapPipeline()
    results = []

    for i, actual in enumerate(exp6_actuals):
        draw_num = i + 1

        # Build lookback draws
        if i == 0:
            # First draw - use historical
            lookback = []
            for j in range(100):
                draw = [int(df.iloc[j][f'n{k}']) for k in range(1, 5)]
                lookback.append(draw)
        else:
            # Use actual draws so far
            lookback = list(reversed(exp6_actuals[:i]))

            # Supplement with historical if needed
            if len(lookback) < 100:
                needed = 100 - len(lookback)
                for j in range(needed):
                    draw = [int(df.iloc[j][f'n{k}']) for k in range(1, 5)]
                    lookback.append(draw)

        # Generate predictions
        digit_scores, features = pipeline.predict(lookback)
        tickets = generate_tickets(
            digit_scores,
            features['sum_analysis'],
            features['oddeven_analysis'],
            n_tickets=4
        )

        # Calculate matches
        matches = [calculate_matches(actual, ticket) for ticket in tickets]
        avg_matches = np.mean(matches)

        results.append({
            'draw_num': draw_num,
            'actual': actual,
            'avg_matches': avg_matches,
            'hybrid_avg': hybrid_avg[i],
            'pure_recency': pure_recency_avg[i],
            'adaptive': adaptive_avg[i]
        })

    # Display results
    print("Draw | Actual      | Freq-Gap | Hybrid | Recency | Adaptive | Best?")
    print("-----|-------------|----------|--------|---------|----------|-------")

    for r in results:
        actual_str = f"{r['actual'][0]}-{r['actual'][1]}-{r['actual'][2]}-{r['actual'][3]}"
        status = "ok" if r['avg_matches'] >= 1.5 else "~" if r['avg_matches'] >= 1.0 else "--"

        # Find which approach did best
        approaches = {
            'FG': r['avg_matches'],
            'HY': r['hybrid_avg'],
            'RC': r['pure_recency'],
            'AD': r['adaptive']
        }
        best = max(approaches, key=approaches.get)

        print(f"  {r['draw_num']:2d} | {actual_str:11s} | {r['avg_matches']:4.2f} {status:2s} | {r['hybrid_avg']:4.2f} | {r['pure_recency']:5.2f} | {r['adaptive']:6.2f} | {best}")

    print()
    print("=" * 80)
    print("SUMMARY STATISTICS")
    print("=" * 80)

    freqgap_avg = np.mean([r['avg_matches'] for r in results])
    hybrid_avg_overall = np.mean([r['hybrid_avg'] for r in results])
    recency_avg_overall = np.mean([r['pure_recency'] for r in results])
    adaptive_avg_overall = np.mean([r['adaptive'] for r in results])

    freqgap_excellent = sum(1 for r in results if r['avg_matches'] >= 2.0)
    freqgap_good = sum(1 for r in results if r['avg_matches'] >= 1.5)

    print(f"\nFrequency-Gap Pipeline v9.0:")
    print(f"  Average: {freqgap_avg:.2f} digits matched")
    print(f"  Excellent (≥2.0): {freqgap_excellent}/17 ({100*freqgap_excellent/17:.0f}%)")
    print(f"  Good (≥1.5): {freqgap_good}/17 ({100*freqgap_good/17:.0f}%)")

    print(f"\nComparison with other approaches:")
    print(f"  Hybrid v5.5:        {hybrid_avg_overall:.2f} avg")
    print(f"  Pure Recency v7.0:  {recency_avg_overall:.2f} avg")
    print(f"  Adaptive v8.0:      {adaptive_avg_overall:.2f} avg")
    print(f"  Frequency-Gap v9.0: {freqgap_avg:.2f} avg")

    print(f"\nRankings:")
    all_approaches = [
        ('Frequency-Gap v9.0', freqgap_avg),
        ('Pure Recency v7.0', recency_avg_overall),
        ('Hybrid v5.5', hybrid_avg_overall),
        ('Adaptive v8.0', adaptive_avg_overall),
    ]
    all_approaches.sort(key=lambda x: x[1], reverse=True)

    for i, (name, avg) in enumerate(all_approaches, 1):
        improvement = avg - 1.25  # vs random
        print(f"  {i}. {name:20s} {avg:.2f} avg ({improvement:+.2f} vs random)")

    print(f"\nBest approach: {all_approaches[0][0]}")
    print(f"Meets 1.50 target: {'YES' if all_approaches[0][1] >= 1.50 else 'NO'}")

    print()


if __name__ == '__main__':
    main()
