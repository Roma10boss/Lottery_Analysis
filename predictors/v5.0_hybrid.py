#!/usr/bin/env python3
"""
WIN 4 v5.0: ENSEMBLE HYBRID PREDICTOR (Random Forest Edition)
Combines v4.5 Statistical Biases with Positional RF Machine Learning.

STRATEGY:
1. Bias Engine (50%): Uses 5 mechanically verified biases (Persistence, Clustering, etc.)
2. Positional RF (50%): Uses Scikit-learn RandomForest to predict position-specific digit likelihoods.
3. Ensemble Coordination: Ranks digits by a hybrid score and optimizes positioning using RF.
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import sys
import os
import itertools
sys.path.insert(0, 'src')

from lottery_jackpot import LotteryJackpot
from positional_lstm import PositionalLSTMPredictor
from lottery_config import GameType, get_config
import pandas as pd
import numpy as np
import json
from collections import Counter

def print_header(text):
    print("\n" + "="*80)
    print(text.center(80))
    print("="*80 + "\n")

# Load analysis data
with open('data/position_bias_analysis.json', 'r') as f:
    position_bias_data = json.load(f)

with open('data/digit_transition_analysis.json', 'r') as f:
    transition_data = json.load(f)

with open('data/which_digit_doubles_analysis.json', 'r') as f:
    doubles_analysis = json.load(f)

def get_digit_persistence_score(digit):
    """Get probability digit repeats in next draw"""
    persistence = transition_data['digit_persistence'].get(str(digit), {})
    return persistence.get('repeat_probability', 0.3439)

def get_digit_doubling_score(digit):
    """Get probability digit doubles if it appears"""
    for item in doubles_analysis['persistence_scores']:
        if item['digit'] == digit:
            return item['probability']
    return 0.107

# Initialize systems
config = get_config(GameType.WIN_4)
system = LotteryJackpot('data/past_draws.csv', config)

# ML Predictor (Positional LSTM)
ml_predictor = PositionalLSTMPredictor('data/past_draws.csv', config, verbose=False)
if not ml_predictor.load_models():
    print("No pre-trained models found. Training now...")
    ml_predictor.train_all_positions()
    ml_predictor.save_models()

last_draw = system.last_draw_digits
last_had_doubles = len(set(last_draw)) < len(last_draw)

print_header("WIN 4 v5.5 HYBRID ENGINE (ENSEMBLE - LSTM)")
print(f"Last Draw: {last_draw} ({'Doubles' if last_had_doubles else 'Unique'})")

# 1. GENERATE HYBRID SCORES
hybrid_scores = {}
ml_probs_all_pos = []
for pos in range(4):
    ml_probs_all_pos.append(ml_predictor.predict_position(pos))

for digit in range(10):
    # Bias Component (0-1 range normalized roughly)
    bias_score = 0
    if digit in last_draw: bias_score += 0.69 # Digit Persistence bias
    
    persistence_val = get_digit_persistence_score(digit)
    bias_score += persistence_val * 0.5
    
    # ML Component (LSTM probabilities)
    avg_ml_prob = np.mean([next(prob for d, prob in ml_probs_all_pos[p] if d == digit) for p in range(4)])
    
    # Hybrid Combination
    hybrid_score = (0.5 * bias_score) + (0.5 * avg_ml_prob)
    hybrid_scores[digit] = {
        'score': hybrid_score,
        'bias': bias_score,
        'ml': avg_ml_prob
    }

# 2. SELECT TOP CANDIDATES
top_digits = sorted(hybrid_scores.keys(), key=lambda x: hybrid_scores[x]['score'], reverse=True)
print("\nDIGIT RANKINGS (HYBRID):")
for d in top_digits:
    vals = hybrid_scores[d]
    print(f"  Digit {d}: Score {vals['score']:.4f} [Bias: {vals['bias']:.2f}, ML: {vals['ml']:.2f}]")

# 3. PATTERN PREDICTION (MARKOV TRANSITION)
recent_draws = system.df.head(10)
pattern_history = []
for _, row in recent_draws.iterrows():
    nums = system._get_draw_numbers(row)
    pattern_history.append('doubles' if len(set(nums)) < len(nums) else 'unique')

doubles_freq = pattern_history.count('doubles') / 10
if last_had_doubles:
    pattern_prob = 0.5269
else:
    pattern_prob = 0.40
    
final_doubles_prob = (pattern_prob + doubles_freq) / 2
target_pattern = 'doubles' if final_doubles_prob > 0.45 else 'unique'

print(f"\nPATTERN FORECAST: {target_pattern.upper()} (Doubles Prob: {final_doubles_prob:.2%})")

# 4. COORDINATE TICKETS
print_header("TOP 4 RECOMMENDATIONS")
candidates = top_digits[:6]

tickets = []
if target_pattern == 'doubles':
    # Find best digit to double
    doubling_candidates = sorted(candidates, key=lambda d: get_digit_doubling_score(d), reverse=True)
    doubled_digit = doubling_candidates[0]
    others = [d for d in top_digits if d != doubled_digit][:2]
    base_set = [doubled_digit, doubled_digit] + others
else:
    base_set = top_digits[:4]

# Optimization: Position placement using RF specific position rankings
def get_best_permutation(digits, rf_probs):
    import itertools
    # To keep runtime low, we only check set-based permutations if unique or reduced set if doubles
    perms = list(set(itertools.permutations(digits)))
    best_perm = None
    best_score = -1
    
    for perm in perms:
        score = 1.0
        for i, d in enumerate(perm):
            # Find probability for digit d at position i
            prob = 0.01
            for p_digit, p_prob in rf_probs[i]:
                if p_digit == d:
                    prob = p_prob
                    break
            score *= prob
        
        if score > best_score:
            best_score = score
            best_perm = perm
    return list(best_perm)

# Generate 4 distinct variations
seen_tickets = set()
count = 0
while len(tickets) < 4 and count < 50:
    if target_pattern == 'doubles':
        # Vary the unique digits
        avail_others = [d for d in top_digits[:8] if d != doubled_digit]
        subset = [doubled_digit, doubled_digit] + list(np.random.choice(avail_others, 2, replace=False))
    else:
        # Vary the digits among top candidates
        subset = list(np.random.choice(top_digits[:8], 4, replace=False))
    
    # Optimize positions
    final_ticket = get_best_permutation(subset, ml_probs_all_pos)
    ticket_key = tuple(sorted(final_ticket))
    
    if ticket_key not in seen_tickets:
        seen_tickets.add(ticket_key)
        tickets.append(final_ticket)
    count += 1

for i, t in enumerate(tickets, 1):
    avg_score = np.mean([hybrid_scores[int(d)]['score'] for d in t])
    clean_ticket = [int(n) for n in t]
    print(f"  {i}. {clean_ticket} [{target_pattern.upper()}] - Hybrid Score: {avg_score:.4f}")

# 5. EXPAND COMBINATIONS (Combination Bets)
print_header("COMBINATION BET EXPANSION ($0.50 per unit)")
total_units = 0

for i, t in enumerate(tickets, 1):
    clean_t = [int(n) for n in t]
    # Treat all 4 positions as distinct entities (Always 24 perms)
    perms = sorted(list(itertools.permutations(clean_t)))
    total_units += len(perms)
    print(f"\nBASE TICKET #{i}: {clean_t} ({len(perms)} combinations)")
    
    # Chunk combinations for readable display
    for j in range(0, len(perms), 6):
        chunk = perms[j:j+6]
        line = "  ".join([str(list(p)) for p in chunk])
        print(f"  {line}")

total_cost = total_units * 0.50
print("-" * 80)
print(f"TOTAL UNITS: {total_units} | TOTAL COST: ${total_cost:.2f}")
print("-" * 80)

# 6. SAVE
# Convert numpy types to native Python types for JSON
serializable_tickets = [[int(n) for n in t] for t in tickets]

output = {
    "draw_date": "2026-03-26",
    "draw_time": "midday",
    "system_version": "v5.5_ensemble_hybrid_lstm",
    "last_draw": [int(n) for n in last_draw],
    "target_pattern": target_pattern,
    "predictions": serializable_tickets,
    "hybrid_metrics": {str(k): v for k, v in hybrid_scores.items()}
}

with open('data/my_tickets_win4_v5.0.json', 'w') as f:
    json.dump(output, f, indent=2)

print(f"\nPredictions saved to data/my_tickets_win4_v5.0.json")
