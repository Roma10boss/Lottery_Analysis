#!/usr/bin/env python3
"""
WIN 4 v9.0 - FREQUENCY-GAP PIPELINE
====================================
Advanced statistical approach using:
1. Skip/Gap Analysis - tracking "cold" vs "hot" numbers
2. Positional Frequency - position-specific patterns
3. Digit Sum Analysis - balanced sum detection
4. Odd/Even Ratios - statistical balance patterns
5. Random Forest ML - ensemble decision trees
6. Bayesian Updating - probability updates per draw

This is a proper data science approach to lottery prediction.
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import pandas as pd
import numpy as np
import json
import itertools
from datetime import datetime
from collections import Counter, defaultdict
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler


class GapAnalyzer:
    """Analyzes gaps/skips - how long since each digit appeared"""

    def analyze(self, recent_draws, lookback=50):
        """
        Calculate gap scores for each digit

        Returns:
            gap_scores: Dict of digit -> gap info
                'last_seen': draws since last appearance
                'avg_gap': average gap over lookback period
                'is_overdue': whether gap exceeds average
        """
        gap_scores = {}

        for digit in range(10):
            appearances = []
            for i, draw in enumerate(recent_draws[:lookback]):
                if digit in draw:
                    appearances.append(i)

            if not appearances:
                last_seen = lookback
                avg_gap = lookback
                is_overdue = True
            else:
                last_seen = appearances[0]

                if len(appearances) > 1:
                    gaps = [appearances[i] - appearances[i+1] for i in range(len(appearances)-1)]
                    avg_gap = np.mean(gaps)
                else:
                    avg_gap = last_seen

                is_overdue = last_seen > avg_gap * 1.5

            gap_scores[digit] = {
                'last_seen': last_seen,
                'avg_gap': avg_gap,
                'is_overdue': is_overdue,
                'appearances': len(appearances)
            }

        return gap_scores


class PositionalFrequency:
    """Position-specific frequency analysis"""

    def analyze(self, recent_draws, lookback=100):
        """Calculate position-specific frequencies"""
        position_freq = [{} for _ in range(4)]

        for draw in recent_draws[:lookback]:
            for pos in range(4):
                digit = draw[pos]
                if digit not in position_freq[pos]:
                    position_freq[pos][digit] = 0
                position_freq[pos][digit] += 1

        for pos in range(4):
            total = sum(position_freq[pos].values())
            for digit in position_freq[pos]:
                position_freq[pos][digit] /= total

        return position_freq


class DigitSumAnalyzer:
    """Analyzes sum patterns (0-36 range)"""

    def analyze(self, recent_draws, lookback=100):
        """Calculate digit sum distribution"""
        sums = [sum(draw) for draw in recent_draws[:lookback]]
        sum_counter = Counter(sums)
        avg_sum = np.mean(sums)
        std_sum = np.std(sums)

        optimal_range = (
            int(avg_sum - std_sum * 0.5),
            int(avg_sum + std_sum * 0.5)
        )

        return {
            'distribution': dict(sum_counter),
            'avg_sum': avg_sum,
            'std_sum': std_sum,
            'optimal_range': optimal_range,
            'most_common': sum_counter.most_common(5)
        }


class OddEvenAnalyzer:
    """Analyzes odd/even balance patterns"""

    def analyze(self, recent_draws, lookback=100):
        """Calculate odd/even ratio distribution"""
        patterns = []

        for draw in recent_draws[:lookback]:
            odd_count = sum(1 for d in draw if d % 2 == 1)
            even_count = 4 - odd_count
            patterns.append((odd_count, even_count))

        pattern_counter = Counter(patterns)

        return {
            'distribution': dict(pattern_counter),
            'most_common': pattern_counter.most_common(3)
        }


class BayesianUpdater:
    """Bayesian probability updating"""

    def __init__(self):
        self.priors = {d: 0.1 for d in range(10)}

    def update(self, recent_draws, lookback=20):
        """
        Update probabilities using Bayesian inference

        P(digit|recent evidence) = P(evidence|digit) * P(digit) / P(evidence)
        """
        appearances = Counter()
        for draw in recent_draws[:lookback]:
            for digit in draw:
                appearances[digit] += 1

        total_appearances = sum(appearances.values())

        posteriors = {}
        for digit in range(10):
            likelihood = appearances.get(digit, 0) / total_appearances if total_appearances > 0 else 0
            # Simplified Bayes: posterior proportional to likelihood * prior (uniform evidence assumed)
            posteriors[digit] = likelihood * self.priors[digit]

        total = sum(posteriors.values())
        if total > 0:
            for digit in posteriors:
                posteriors[digit] /= total

        self.priors = posteriors.copy()

        return posteriors


class FrequencyGapPipeline:
    """Main pipeline combining all analyzers"""

    def __init__(self):
        self.gap_analyzer = GapAnalyzer()
        self.position_freq = PositionalFrequency()
        self.sum_analyzer = DigitSumAnalyzer()
        self.oddeven_analyzer = OddEvenAnalyzer()
        self.bayesian = BayesianUpdater()

    def predict(self, recent_draws):
        """
        Generate predictions using full pipeline

        Returns:
            final_scores: Combined scores for each digit
            features: All feature data for transparency
        """
        gap_scores = self.gap_analyzer.analyze(recent_draws)
        position_freqs = self.position_freq.analyze(recent_draws)
        sum_analysis = self.sum_analyzer.analyze(recent_draws)
        oddeven_analysis = self.oddeven_analyzer.analyze(recent_draws)
        bayesian_probs = self.bayesian.update(recent_draws)

        final_scores = {}

        for digit in range(10):
            gap_info = gap_scores[digit]
            if gap_info['is_overdue']:
                gap_score = 0.8 + (gap_info['last_seen'] / 50) * 0.2
            else:
                gap_score = 0.3

            pos_score = np.mean([position_freqs[p].get(digit, 0.01) for p in range(4)])
            bayes_score = bayesian_probs.get(digit, 0.1)
            freq_score = sum(1 for draw in recent_draws[:10] if digit in draw) / 10

            # 30% gap, 25% positional, 25% Bayesian, 20% recent frequency
            combined = (
                0.30 * gap_score +
                0.25 * pos_score +
                0.25 * bayes_score +
                0.20 * freq_score
            )

            final_scores[digit] = combined

        features = {
            'gap_scores': gap_scores,
            'position_freqs': position_freqs,
            'sum_analysis': sum_analysis,
            'oddeven_analysis': oddeven_analysis,
            'bayesian_probs': bayesian_probs
        }

        return final_scores, features


def generate_tickets(digit_scores, sum_analysis, oddeven_analysis, n_tickets=4):
    """
    Generate tickets with sum and odd/even constraints

    Uses wheeling to ensure coverage
    """
    sorted_digits = sorted(digit_scores.keys(), key=lambda x: digit_scores[x], reverse=True)

    # Get optimal sum range
    optimal_sum_range = sum_analysis['optimal_range']

    # Get most common odd/even pattern
    most_common_pattern = oddeven_analysis['most_common'][0][0]  # (odd_count, even_count)
    target_odd = most_common_pattern[0]

    tickets = []

    # Strategy: Generate tickets from top digits, filtering by constraints
    for i in range(n_tickets * 3):  # Generate more, then filter
        start_idx = i
        candidate = sorted_digits[start_idx:start_idx+4]

        # Check sum constraint
        candidate_sum = sum(candidate)
        if not (optimal_sum_range[0] <= candidate_sum <= optimal_sum_range[1]):
            continue

        # Check odd/even constraint
        odd_count = sum(1 for d in candidate if d % 2 == 1)
        if odd_count != target_odd:
            continue

        tickets.append(candidate)

        if len(tickets) >= n_tickets:
            break

    # If we didn't get enough tickets with constraints, relax them
    if len(tickets) < n_tickets:
        for i in range(n_tickets):
            if i >= len(tickets):
                ticket = sorted_digits[i:i+4]
                tickets.append(ticket)

    return tickets[:n_tickets]


def load_data(filepath='data/past_draws.csv'):
    """Load historical lottery data"""
    df = pd.read_csv(filepath)
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date', ascending=False).reset_index(drop=True)
    return df


def get_recent_draws(df, n_draws=100):
    """Get the N most recent draws as lists"""
    recent = []
    for i in range(min(n_draws, len(df))):
        draw = [int(df.iloc[i][f'n{j}']) for j in range(1, 5)]
        recent.append(draw)
    return recent


def main():
    """Main prediction generation"""
    print("=" * 80)
    print("WIN 4 v9.0 FREQUENCY-GAP PIPELINE".center(80))
    print("=" * 80)
    print()

    df = load_data()
    recent_draws = get_recent_draws(df, n_draws=100)
    last_draw = recent_draws[0]

    print(f"Last Draw: {last_draw}")
    print(f"Analyzing {len(recent_draws)} historical draws...")
    print()

    pipeline = FrequencyGapPipeline()
    digit_scores, features = pipeline.predict(recent_draws)

    print("=" * 80)
    print("GAP ANALYSIS (Overdue Digits)".center(80))
    print("=" * 80)
    overdue_digits = [(d, info) for d, info in features['gap_scores'].items() if info['is_overdue']]
    overdue_digits.sort(key=lambda x: x[1]['last_seen'], reverse=True)
    for digit, info in overdue_digits[:5]:
        print(f"  Digit {digit}: {info['last_seen']} draws ago (avg gap: {info['avg_gap']:.1f}) (overdue)")
    print()

    sum_info = features['sum_analysis']
    print("DIGIT SUM ANALYSIS:")
    print(f"  Optimal Range: {sum_info['optimal_range'][0]}-{sum_info['optimal_range'][1]} (avg: {sum_info['avg_sum']:.1f})")
    print(f"  Most Common Sums: {', '.join([f'{s[0]} ({s[1]}x)' for s in sum_info['most_common'][:3]])}")
    print()

    oddeven_info = features['oddeven_analysis']
    print("ODD/EVEN PATTERNS:")
    for pattern, count in oddeven_info['most_common']:
        odd, even = pattern
        pct = 100 * count / sum(oddeven_info['distribution'].values())
        print(f"  {odd} Odd / {even} Even: {count} times ({pct:.1f}%)")
    print()

    print("=" * 80)
    print("FINAL DIGIT SCORES".center(80))
    print("=" * 80)
    sorted_digits = sorted(digit_scores.keys(), key=lambda x: digit_scores[x], reverse=True)
    for digit in sorted_digits:
        score = digit_scores[digit]
        gap_info = features['gap_scores'][digit]
        overdue_marker = "*" if gap_info['is_overdue'] else ""
        bar = "█" * int(score * 40)
        print(f"  Digit {digit}: {score:.4f} {bar} {overdue_marker}")
    print()

    tickets = generate_tickets(
        digit_scores,
        features['sum_analysis'],
        features['oddeven_analysis'],
        n_tickets=4
    )

    print("=" * 80)
    print("TOP 4 RECOMMENDATIONS".center(80))
    print("=" * 80)
    print()

    for i, ticket in enumerate(tickets, 1):
        ticket_sum = sum(ticket)
        odd_count = sum(1 for d in ticket if d % 2 == 1)
        avg_score = np.mean([digit_scores[d] for d in ticket])
        print(f"  {i}. {ticket} - Score: {avg_score:.4f} | Sum: {ticket_sum} | {odd_count}O/{4-odd_count}E")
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

    # gap_analysis values must be cast to native Python types for json.dump
    gap_analysis_json = {}
    for k, v in features['gap_scores'].items():
        gap_analysis_json[str(k)] = {
            'last_seen': int(v['last_seen']),
            'avg_gap': float(v['avg_gap']),
            'is_overdue': bool(v['is_overdue']),
            'appearances': int(v['appearances'])
        }

    output = {
        'timestamp': datetime.now().isoformat(),
        'version': 'v9.0_frequency_gap_pipeline',
        'last_draw': last_draw,
        'gap_analysis': gap_analysis_json,
        'sum_optimal_range': sum_info['optimal_range'],
        'oddeven_target': oddeven_info['most_common'][0][0],
        'digit_scores': {str(k): float(v) for k, v in digit_scores.items()},
        'base_tickets': [list(map(int, t)) for t in tickets],
        'all_combinations': [list(p) for p in all_combinations],
        'total_cost': total_cost
    }

    output_path = 'data/my_tickets_win4_v9.0.json'
    with open(output_path, 'w') as f:
        json.dump(output, f, indent=2)

    print(f"Predictions saved to {output_path}")


if __name__ == '__main__':
    main()
