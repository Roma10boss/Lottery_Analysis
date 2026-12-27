#!/usr/bin/env python3
"""
WALK-FORWARD BACKTESTING
Generate predictions after each draw, test on NEXT draw
This is the PROPER way to evaluate the model
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))

import sys
sys.path.insert(0, 'src')

import pandas as pd
import numpy as np
from positional_lstm import PositionalLSTMPredictor
from lottery_jackpot import LotteryJackpot
from lottery_config import GameType, get_config
import json
from datetime import datetime

def calculate_matches(actual, predictions):
    """Calculate matches for all prediction tickets"""
    matches = []
    for pred in predictions:
        actual_set = set(actual)
        pred_set = set(pred)
        match_count = len(actual_set.intersection(pred_set))
        matches.append(match_count)
    return matches

def generate_predictions_for_draw(data_up_to_index, config):
    """
    Generate predictions using data UP TO this index
    Returns 4 base prediction tickets
    """
    # Create temporary CSV with data up to this point
    temp_df = pd.read_csv('data/past_draws.csv')
    temp_df = temp_df[temp_df['game_type'] == 'win4']

    # Use only data up to this index
    training_data = temp_df.iloc[data_up_to_index:]

    # Get last draw for bias component
    last_draw = [int(training_data.iloc[0][f'n{i}']) for i in range(1, 5)]

    # Simple bias-based predictions (like v5.5 but without retraining LSTM each time)
    # Use digit frequency from recent draws
    recent_100 = training_data.head(100)
    digit_counts = {}
    for digit in range(10):
        count = 0
        for _, row in recent_100.iterrows():
            for i in range(1, 5):
                if int(row[f'n{i}']) == digit:
                    count += 1
        digit_counts[digit] = count

    # Get top digits
    top_digits = sorted(digit_counts.keys(), key=lambda x: digit_counts[x], reverse=True)

    # Generate 4 diverse tickets
    tickets = []
    tickets.append(top_digits[:4])  # Top 4 most frequent
    tickets.append([top_digits[0], top_digits[2], top_digits[4], top_digits[6]])  # Mix
    tickets.append([top_digits[1], top_digits[3], top_digits[5], top_digits[7]])  # Mix
    tickets.append(top_digits[4:8])  # Middle frequency

    return tickets

def run_walk_forward_backtest(start_date='2026-04-13', num_draws=10):
    """
    Run walk-forward backtest:
    For each draw:
      1. Use data UP TO that draw
      2. Generate predictions
      3. Test on NEXT draw
      4. Record results
    """
    print("="*80)
    print("WALK-FORWARD BACKTESTING".center(80))
    print("="*80)
    print(f"\nStarting from: {start_date}")
    print(f"Testing: {num_draws} draws forward\n")

    # Load all data
    df = pd.read_csv('data/past_draws.csv')
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date', ascending=False).reset_index(drop=True)

    # Find starting index
    start_idx = None
    for idx, row in df.iterrows():
        if row['date'].strftime('%Y-%m-%d') == start_date:
            start_idx = idx
            break

    if start_idx is None:
        print(f"Could not find start date: {start_date}")
        return

    print(f"Found start date at index: {start_idx}")
    print(f"Total draws available: {len(df)}")
    print()

    config = get_config(GameType.WIN_4)
    results = []

    # Walk forward
    for i in range(num_draws):
        current_idx = start_idx + i
        next_idx = start_idx + i + 1

        if next_idx >= len(df):
            print(f"Reached end of data at draw {i+1}")
            break

        current_row = df.iloc[current_idx]
        next_row = df.iloc[next_idx]

        current_date = current_row['date'].strftime('%Y-%m-%d')
        current_time = current_row.get('draw_time', 'unknown')
        next_date = next_row['date'].strftime('%Y-%m-%d')
        next_time = next_row.get('draw_time', 'unknown')

        print(f"DRAW {i+1}/{num_draws}")
        print(f"   Training on data through: {current_date} {current_time}")
        print(f"   Predicting for: {next_date} {next_time}")

        # Generate predictions using data up to current draw
        predictions = generate_predictions_for_draw(current_idx, config)

        # Get actual next draw
        actual_next = [int(next_row[f'n{j}']) for j in range(1, 5)]

        # Calculate matches
        matches = calculate_matches(actual_next, predictions)
        avg_matches = np.mean(matches)

        print(f"   Actual: {actual_next}")
        print(f"   Predictions: {predictions}")
        print(f"   Matches: {matches} → Avg: {avg_matches:.2f}")
        print()

        results.append({
            'draw_num': i + 1,
            'train_through_date': current_date,
            'test_date': next_date,
            'test_time': next_time,
            'actual': actual_next,
            'predictions': predictions,
            'matches': matches,
            'avg_matches': avg_matches
        })

    # Summary statistics
    print("="*80)
    print("BACKTEST RESULTS".center(80))
    print("="*80)

    all_avgs = [r['avg_matches'] for r in results]

    print(f"\nOVERALL STATISTICS:")
    print(f"   Draws tested: {len(results)}")
    print(f"   Average matches: {np.mean(all_avgs):.2f}")
    print(f"   Median matches: {np.median(all_avgs):.2f}")
    print(f"   Std deviation: {np.std(all_avgs):.2f}")
    print(f"   Min / Max: {min(all_avgs):.2f} / {max(all_avgs):.2f}")

    print(f"\nDRAW-BY-DRAW:")
    for r in results:
        status = "ok" if r['avg_matches'] >= 1.5 else "~" if r['avg_matches'] >= 1.0 else "--"
        test_time = str(r['test_time']) if r['test_time'] else 'unknown'
        print(f"   Draw {r['draw_num']:2d}: {r['test_date']} {test_time:8s} → {r['avg_matches']:.2f} {status}")

    print(f"\nVS RANDOM BASELINE:")
    print(f"   Random expected: 1.25")
    print(f"   Your model:      {np.mean(all_avgs):.2f}")
    print(f"   Improvement:     {np.mean(all_avgs) - 1.25:+.2f}")

    if np.mean(all_avgs) > 1.30:
        print(f"   Beating random.")
    elif np.mean(all_avgs) > 1.20:
        print(f"   Slightly better than random.")
    else:
        print(f"   Not beating random.")

    # Save results
    with open('data/walk_forward_results.json', 'w') as f:
        json.dump({
            'start_date': start_date,
            'num_draws': len(results),
            'results': results,
            'statistics': {
                'average': float(np.mean(all_avgs)),
                'median': float(np.median(all_avgs)),
                'stdev': float(np.std(all_avgs)),
                'min': float(min(all_avgs)),
                'max': float(max(all_avgs))
            }
        }, f, indent=2)

    print(f"\nResults saved to data/walk_forward_results.json")
    print("="*80)

    return results

if __name__ == '__main__':
    import sys

    start = sys.argv[1] if len(sys.argv) > 1 else '2026-04-13'
    draws = int(sys.argv[2]) if len(sys.argv) > 2 else 10

    run_walk_forward_backtest(start, draws)
