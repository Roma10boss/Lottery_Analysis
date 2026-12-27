#!/usr/bin/env python3
"""
WIN 4 v7.0 - PURE RECENCY PREDICTION ENGINE
===========================================
Simplified approach using only frequency analysis from recent draws.
No machine learning - just pure statistical recency bias.

This approach outperformed the hybrid LSTM model by 0.50 avg matches
during April 2026 testing (1.70 vs 1.20).
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import pandas as pd
import numpy as np
import json
import itertools
from datetime import datetime
from collections import Counter


class PureRecencyPredictor:
    """Pure frequency-based predictor using recent draw history"""

    def __init__(self, lookback_draws=10):
        """
        Args:
            lookback_draws: Number of recent draws to analyze (default: 10)
        """
        self.lookback_draws = lookback_draws

    def get_digit_frequencies(self, recent_draws):
        """Calculate digit frequencies from recent draws"""
        all_digits = []
        for draw in recent_draws:
            all_digits.extend(draw)

        freq_counter = Counter(all_digits)
        total = len(all_digits)
        return {d: freq_counter.get(d, 0) / total for d in range(10)}

    def get_position_frequencies(self, recent_draws):
        """Calculate position-specific digit frequencies"""
        position_freqs = [{} for _ in range(4)]

        for draw in recent_draws:
            for pos in range(4):
                digit = draw[pos]
                if digit not in position_freqs[pos]:
                    position_freqs[pos][digit] = 0
                position_freqs[pos][digit] += 1

        for pos in range(4):
            total = len(recent_draws)
            for digit in position_freqs[pos]:
                position_freqs[pos][digit] /= total

        return position_freqs

    def predict(self, recent_draws):
        """Generate predictions based on recent draw frequencies"""
        digit_freqs = self.get_digit_frequencies(recent_draws)
        position_freqs = self.get_position_frequencies(recent_draws)

        # 70% overall frequency, 30% position frequency
        hybrid_scores = {}
        for digit in range(10):
            overall_score = digit_freqs[digit]
            position_score = np.mean([
                position_freqs[pos].get(digit, 0)
                for pos in range(4)
            ])
            hybrid_scores[digit] = 0.7 * overall_score + 0.3 * position_score

        return hybrid_scores


def load_data(filepath='data/past_draws.csv'):
    """Load historical Win4 draw data"""
    df = pd.read_csv(filepath)
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date', ascending=False).reset_index(drop=True)
    return df


def get_recent_draws(df, n_draws=10):
    """Return the N most recent draws as lists of ints"""
    recent = []
    for i in range(min(n_draws, len(df))):
        draw = [int(df.iloc[i][f'n{j}']) for j in range(1, 5)]
        recent.append(draw)
    return recent


def predict_pattern(recent_draws):
    """Estimate whether the next draw will be unique, doubles, or triples"""
    patterns = []
    for draw in recent_draws:
        unique_count = len(set(draw))
        if unique_count == 4:
            patterns.append('unique')
        elif unique_count == 3:
            patterns.append('double')
        elif unique_count == 2:
            patterns.append('d-double')
        else:
            patterns.append('triple')

    total = len(patterns)
    unique_prob = patterns.count('unique') / total
    double_prob = (patterns.count('double') + patterns.count('d-double')) / total
    triple_prob = patterns.count('triple') / total

    if unique_prob >= double_prob and unique_prob >= triple_prob:
        forecast = 'UNIQUE'
    elif double_prob >= unique_prob and double_prob >= triple_prob:
        forecast = 'DOUBLES'
    else:
        forecast = 'TRIPLES'

    return forecast, double_prob


def generate_tickets(digit_scores, n_tickets=4, digits_per_ticket=4):
    """Sliding-window tickets over the top-ranked digits"""
    sorted_digits = sorted(digit_scores.keys(), key=lambda x: digit_scores[x], reverse=True)
    return [sorted_digits[i:i+digits_per_ticket] for i in range(n_tickets)]


def main():
    """Main prediction generation"""
    print("=" * 80)
    print("WIN 4 v7.0 PURE RECENCY ENGINE".center(80))
    print("=" * 80)
    print()

    # Load data
    df = load_data()

    # Get recent draws
    recent_draws = get_recent_draws(df, n_draws=10)
    last_draw = recent_draws[0]

    # Determine pattern
    unique_count = len(set(last_draw))
    if unique_count == 4:
        last_pattern = "Unique"
    elif unique_count == 3:
        last_pattern = "Doubles"
    elif unique_count == 2:
        last_pattern = "D-Doubles"
    else:
        last_pattern = "Triples"

    print(f"Last Draw: {last_draw} ({last_pattern})")
    print()

    predictor = PureRecencyPredictor(lookback_draws=10)
    digit_scores = predictor.predict(recent_draws)

    print("DIGIT RANKINGS (10-DRAW FREQUENCY):")
    sorted_digits = sorted(digit_scores.keys(), key=lambda x: digit_scores[x], reverse=True)
    for digit in sorted_digits:
        print(f"  Digit {digit}: Score {digit_scores[digit]:.4f}")
    print()

    pattern_forecast, double_prob = predict_pattern(recent_draws)
    print(f"PATTERN FORECAST: {pattern_forecast} (Doubles Prob: {double_prob*100:.2f}%)")
    print()

    tickets = generate_tickets(digit_scores, n_tickets=4, digits_per_ticket=4)

    print("=" * 80)
    print("TOP 4 RECOMMENDATIONS".center(80))
    print("=" * 80)
    print()

    for i, ticket in enumerate(tickets, 1):
        avg_score = np.mean([digit_scores[d] for d in ticket])
        print(f"  {i}. {ticket} - Avg Score: {avg_score:.4f}")
    print()

    print("=" * 80)
    print("COMBINATION BET EXPANSION ($0.50 per unit)".center(80))
    print("=" * 80)
    print()

    all_combinations = []
    for i, ticket in enumerate(tickets, 1):
        perms = sorted(list(itertools.permutations(ticket)))
        all_combinations.extend(perms)
        print(f"BASE TICKET #{i}: {ticket} ({len(perms)} combinations)")
        for j in range(0, len(perms), 6):
            row = perms[j:j+6]
            print("  " + "  ".join([f"[{', '.join(map(str, p))}]" for p in row]))
        print()

    total_units = len(all_combinations)
    total_cost = total_units * 0.50

    print("-" * 80)
    print(f"TOTAL UNITS: {total_units} | TOTAL COST: ${total_cost:.2f}")
    print("-" * 80)
    print()

    output = {
        'timestamp': datetime.now().isoformat(),
        'version': 'v7.0_pure_recency',
        'lookback_draws': 10,
        'last_draw': last_draw,
        'pattern_forecast': pattern_forecast,
        'digit_scores': {str(k): float(v) for k, v in digit_scores.items()},
        'base_tickets': [list(map(int, t)) for t in tickets],
        'all_combinations': [list(p) for p in all_combinations],
        'total_cost': total_cost
    }

    output_path = 'data/my_tickets_win4_v7.0.json'
    with open(output_path, 'w') as f:
        json.dump(output, f, indent=2)

    print(f"Predictions saved to {output_path}")


if __name__ == '__main__':
    main()
