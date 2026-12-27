#!/usr/bin/env python3
"""
WIN 4 v6.0: DELTA-BAYESIAN POWER WHEEL PREDICTOR
Combines Delta Sequence Analysis with Gaussian Naive Bayes and Abbreviated Wheeling.

STRATEGY:
1. Delta Sequence Analysis: Predicts the gaps between digits.
2. Gaussian Naive Bayes: Probabilistic classification of winning patterns.
3. Abbreviated Wheeling: Guarantees 3/4 wins if the 4/6 master digits hit.
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import sys
import os
sys.path.insert(0, 'src')

from lottery_jackpot import LotteryJackpot
from delta_utils import encode_delta, decode_delta, calculate_draw_deltas
from bayesian_model import LotteryBayesianModel
from wheeling_systems import WheelingSystem
from lottery_config import GameType, get_config
import pandas as pd
import numpy as np
import json

def print_header(text):
    print("\n" + "="*80)
    print(text.center(80))
    print("="*80 + "\n")

# Initialize systems
config = get_config(GameType.WIN_4)
system = LotteryJackpot('data/past_draws.csv', config)
bayesian = LotteryBayesianModel()
whealer = WheelingSystem()

# 1. PREPARE DATA
print("Preparing Delta Sequences...")
# Reverse to get OLDEST TO NEWEST for sequential training
history_deltas = calculate_draw_deltas(system.df)[::-1] 
# X: last lookback deltas, y: next delta
# For simplicity, we'll train on position-wise deltas or global delta patterns
# Let's train one model per delta position (d1, d2, d3)
X_train = []
y_train_d1 = []
y_train_d2 = []
y_train_d3 = []

lookback = 10
for i in range(lookback, len(history_deltas)):
    X_train.append(history_deltas[i-lookback:i].flatten())
    y_train_d1.append(history_deltas[i][0])
    y_train_d2.append(history_deltas[i][1])
    y_train_d3.append(history_deltas[i][2])

print("Training Bayesian Models...")
bayesian.train(X_train, y_train_d1, 'delta_1')
bayesian.train(X_train, y_train_d2, 'delta_2')
bayesian.train(X_train, y_train_d3, 'delta_3')
bayesian.save_models()

# 2. GENERATE PREDICTIONS
# Use the MOST RECENT deltas for prediction
last_deltas = history_deltas[-lookback:].flatten().reshape(1, -1)

def get_top_deltas(pos_name, top_k=3):
    probs, classes = bayesian.predict_proba(last_deltas, pos_name)
    top_indices = np.argsort(probs[0])[-top_k:]
    return [classes[i] for i in top_indices]

top_d1 = get_top_deltas('delta_1')
top_d2 = get_top_deltas('delta_2')
top_d3 = get_top_deltas('delta_3')

# 3. CONVERT TO DIGITS & FILTER
last_draw = system.last_draw_digits
master_start_digits = [last_draw[0], (last_draw[0]+1)%10, (last_draw[0]-1)%10, last_draw[1], last_draw[2], last_draw[3]]

candidate_tickets = []
for start in set(master_start_digits):
    for d1 in top_d1:
        for d2 in top_d2:
            for d3 in top_d3:
                ticket = decode_delta(start, [d1, d2, d3])
                candidate_tickets.append(ticket)

# 4. SELECT MASTER SET FOR WHEELING
flat_digits = [digit for ticket in candidate_tickets for digit in ticket]
digit_counts = pd.Series(flat_digits).value_counts()
master_set = list(digit_counts.head(6).index)

# Ensure we have exactly 6 digits for the wheeling system
if len(master_set) < 6:
    for d in range(10):
        if d not in master_set:
            master_set.append(d)
        if len(master_set) == 6:
            break

print_header("EXPERIMENT #4: v6.0 PREDICTIONS (WHEELED)")
print(f"Master Set: {master_set}")

tickets = whealer.generate_tickets(master_set, '6_4')

for i, t in enumerate(tickets, 1):
    print(f"  {i}. {t} [WHEELED]")

# 5. SAVE
output = {
    "draw_date": "2026-03-31",
    "draw_time": "midday",
    "system_version": "v6.0_delta_bayesian_wheeled",
    "master_set": [int(n) for n in master_set],
    "predictions": [[int(n) for n in t] for t in tickets],
}

with open('data/my_tickets_win4_v6.0.json', 'w') as f:
    json.dump(output, f, indent=2)

print(f"\nPredictions saved to data/my_tickets_win4_v6.0.json")
