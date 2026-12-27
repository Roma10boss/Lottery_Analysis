#!/usr/bin/env python3
"""
WIN 4 v6.5: WALK-FORWARD MLP FROM SCRATCH (NumPy Edition)
Implements a Multi-Layer Perceptron trained using a sliding window.
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import sys
import os
sys.path.insert(0, 'src')

import pandas as pd
import numpy as np
import json
from scratch_mlp import LotteryMLP
from lottery_config import GameType, get_config

def get_features(df, idx):
    """
    Enhanced features:
    1. Draw Time (1 bit: Midday=0, Evening=1)
    2. Last draw digits - ONE HOT (40 bits: 4 positions * 10 digits)
    3. Positional Frequencies (40 bits: 4 positions * 10 digits)
    4. Global Frequencies (10 bits)
    Total = 91 inputs
    """
    # 0. Draw Time
    # We need to know if the draw at idx is midday or evening
    # Since we are predicting idx, we look at the 'draw_time' of Row idx if it exists
    # If not, we assume it's alternating
    try:
        time_val = 0.0 if "midday" in str(df.iloc[idx].get('draw_time', '')).lower() else 1.0
    except:
        time_val = 0.5
    
    # 1. Last draw digits - ONE HOT
    last_draw = df.iloc[idx+1]
    one_hot_last = []
    for i in range(1, 5):
        digit = int(last_draw.get(f'n{i}', 0))
        bits = [0.0] * 10
        if 0 <= digit <= 9:
            bits[digit] = 1.0
        one_hot_last += bits
        
    # 2. Positional Frequencies (computed up to idx+1)
    historical = df.iloc[idx+1:]
    pos_freqs = []
    for i in range(1, 5):
        col = f'n{i}'
        counts = np.zeros(10)
        vals = historical[col].dropna().values
        unique, freq = np.unique(vals, return_counts=True)
        for u, f in zip(unique, freq):
            if 0 <= int(u) <= 9:
                counts[int(u)] += f
        if counts.sum() > 0:
            counts = counts / counts.sum()
        pos_freqs += list(counts)
        
    # 3. Global Frequencies
    global_counts = np.zeros(10)
    for i in range(1, 5):
        vals = historical[f'n{i}'].dropna().values
        unique, freq = np.unique(vals, return_counts=True)
        for u, f in zip(unique, freq):
            if 0 <= int(u) <= 9:
                global_counts[int(u)] += f
    if global_counts.sum() > 0:
        global_counts = global_counts / global_counts.sum()
        
    features = [time_val] + one_hot_last + pos_freqs + list(global_counts)
    return np.array(features).reshape(1, -1)

def get_target(df, idx):
    """
    Categorical Target: 40 bits (4 positions * 10 digits one-hot)
    """
    row = df.iloc[idx]
    target = []
    for i in range(1, 5):
        digit = int(row.get(f'n{i}', 0))
        bits = [0.0] * 10
        if 0 <= digit <= 9:
            bits[digit] = 1.0
        target += bits
    return np.array(target).reshape(1, -1)

# Initialize
df = pd.read_csv('data/past_draws.csv')
df = df[df['game_type'] == 'win4'].reset_index(drop=True)

# MLP: 91 inputs, 512, 256, 128 hidden, 40 outputs
# POWER UPGRADE: Maximal capacity for this dataset
model = LotteryMLP(input_size=91, hidden1=512, hidden2=256, hidden3=128, output_size=40, lr=0.01)
model_path = 'models/v6.5/mlp_weights_power.json'
if not os.path.exists('models/v6.5'):
    os.makedirs('models/v6.5')

# WALK-FORWARD TRAINING
train_limit = 2000 

print(f"Starting TRIPLE-LAYER POWER TRAINING on {train_limit} draws...")

total_matches = 0
count = 0

for i in range(train_limit, -1, -1):
    if i + 50 >= len(df):
        continue
        
    X = get_features(df, i)
    y = get_target(df, i)
    
    # Predict before update
    pred_probabilities = model.forward(X) 
    
    # Extract digits via argmax for each position
    pred_digits = []
    actual_digits = []
    for pos in range(4):
        offset = pos * 10
        p_chunk = pred_probabilities[0, offset:offset+10]
        a_chunk = y[0, offset:offset+10]
        
        pred_digits.append(np.argmax(p_chunk))
        actual_digits.append(np.argmax(a_chunk))
    
    matches = sum(1 for p, a in zip(pred_digits, actual_digits) if p == a)
    total_matches += matches
    count += 1
    
    # Update model
    loss = model.train_step(X, y)
    
    if i % 100 == 0:
        avg_match = total_matches / count if count > 0 else 0
        print(f"Draw {i}: Power Match Avg: {avg_match:.4f} | Loss: {loss:.6f}")

# Save final model
model.save(model_path)
print(f"\nPower Upgrade v6.5 MLP trained and saved to {model_path}")

# GENERATE NEXT PREDICTIONS (April 7 Midday)
last_features = get_features(df, -1)
next_probs = model.forward(last_features)
next_digits = []
for pos in range(4):
    next_digits.append(int(np.argmax(next_probs[0, pos*10 : (pos+1)*10])))

print(f"\nPOWER UPGRADE v6.5 PREDICTION FOR NEXT DRAW: {next_digits}")

# Save prediction to JSON
output = {
    "draw_date": "2026-04-07",
    "draw_time": "midday",
    "system_version": "v6.5_mlp_power_upgrade",
    "prediction": next_digits,
    "metrics": {
        "final_match_avg_training": total_matches / count if count > 0 else 0
    }
}

with open('data/my_tickets_win4_v6.5.json', 'w') as f:
    json.dump(output, f, indent=2)

print(f"v6.5 predictions saved to data/my_tickets_win4_v6.5.json")
