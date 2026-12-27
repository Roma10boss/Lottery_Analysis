#!/usr/bin/env python3
"""
Lottery Ticket Hypothesis Experiment — Win 4
=============================================
Implements the LTH as defined by Frankle & Carlin (2019):
  1. Initialize network with random weights θ₀  (save these)
  2. Train to convergence → θₜ
  3. Prune the lowest-magnitude weights → mask m
  4. REWIND: reset remaining weights to θ₀ (original init, NOT re-random)
  5. Retrain the sparse network with mask fixed
  6. Repeat at increasing sparsity levels

The "winning ticket" is the final sparse network after rewinding and retraining.

Compared against:
  - v9 and v10 walk-forward results (same 109 test draws)
  - True random baseline

Result is reported honestly: certified RNG means there is no signal to learn.
The LTH finds a winning ticket — it just wins nothing.

Outputs:
  charts/lth_performance.png  — avg match vs sparsity, vs v9/v10/random
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import torch
import torch.nn as nn
import torch.optim as optim
import numpy as np
import json
import os
import copy
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from collections import Counter

os.chdir('/home/romegustave/Documents/Lottery_analysis/lottery-analysis')
os.makedirs('charts', exist_ok=True)
torch.manual_seed(42)
np.random.seed(42)

# ── Config ─────────────────────────────────────────────────────────────────────

LOOKBACK     = 20      # last 20 draws as input window
N_POS        = 4
N_DIGITS     = 10
INPUT_SIZE   = LOOKBACK * N_POS * N_DIGITS   # 800
HIDDEN1      = 256
HIDDEN2      = 128
OUTPUT_SIZE  = N_POS * N_DIGITS              # 40
TRAIN_CUTOFF = 200                           # first 200 draws for training
EPOCHS       = 400
LR           = 5e-4
SPARSITIES   = [0.0, 0.20, 0.40, 0.60, 0.75, 0.90, 0.95]

# ── Load data ──────────────────────────────────────────────────────────────────

with open('data/audit_v10.json') as f:
    raw = json.load(f)

all_results = raw['results']
draws       = [r['actual'] for r in all_results]
N           = len(draws)

print("=" * 64)
print("  LOTTERY TICKET HYPOTHESIS EXPERIMENT")
print("  Frankle & Carlin (2019) — iterative magnitude pruning")
print("=" * 64)
print(f"  Total draws: {N}  |  Train: {TRAIN_CUTOFF}  |  Test: {N - TRAIN_CUTOFF}")
print(f"  Input: last {LOOKBACK} draws → {INPUT_SIZE} features (one-hot)")
print(f"  Architecture: {INPUT_SIZE}→{HIDDEN1}→{HIDDEN2}→{OUTPUT_SIZE}")
total_params = (INPUT_SIZE*HIDDEN1 + HIDDEN1 +
                HIDDEN1*HIDDEN2 + HIDDEN2 +
                HIDDEN2*OUTPUT_SIZE + OUTPUT_SIZE)
print(f"  Total params: {total_params:,}")
print(f"  Epochs: {EPOCHS}  |  LR: {LR}")
print()


# ── Encoding ───────────────────────────────────────────────────────────────────

def encode_window(window):
    """One-hot encode a list of draws. Returns flat numpy array of shape (INPUT_SIZE,)."""
    vec = np.zeros(LOOKBACK * N_POS * N_DIGITS, dtype=np.float32)
    for i, draw in enumerate(window[-LOOKBACK:]):
        for pos, digit in enumerate(draw):
            vec[i * N_POS * N_DIGITS + pos * N_DIGITS + digit] = 1.0
    return vec


def build_dataset(draws, cutoff):
    X_train, Y_train, X_test, Y_test = [], [], [], []
    for i in range(LOOKBACK, N):
        x = encode_window(draws[i - LOOKBACK:i])
        y = draws[i]
        if i < cutoff:
            X_train.append(x)
            Y_train.append(y)
        else:
            X_test.append(x)
            Y_test.append(y)
    X_tr = torch.tensor(np.array(X_train))
    Y_tr = torch.tensor(np.array(Y_train), dtype=torch.long)
    X_te = torch.tensor(np.array(X_test))
    Y_te = np.array(Y_test)
    return X_tr, Y_tr, X_te, Y_te


X_train, Y_train, X_test, Y_test = build_dataset(draws, TRAIN_CUTOFF)
print(f"  Training samples: {len(X_train)}  |  Test samples: {len(X_test)}")
print()


# ── Model ──────────────────────────────────────────────────────────────────────

class LotteryMLP(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(INPUT_SIZE, HIDDEN1),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(HIDDEN1, HIDDEN2),
            nn.ReLU(),
            nn.Dropout(0.2),
            nn.Linear(HIDDEN2, OUTPUT_SIZE),
        )

    def forward(self, x):
        out = self.net(x)                         # (batch, 40)
        out = out.view(-1, N_POS, N_DIGITS)       # (batch, 4, 10)
        return torch.log_softmax(out, dim=-1)     # log-softmax per position


def count_active(model, masks):
    total = active = 0
    for name, param in model.named_parameters():
        if name in masks:
            total  += param.numel()
            active += (masks[name] > 0).sum().item()
    return active, total


# ── Mask helpers ───────────────────────────────────────────────────────────────

def make_empty_masks(model):
    return {name: torch.ones_like(param)
            for name, param in model.named_parameters()
            if 'weight' in name and 'bias' not in name}


def prune_masks(model, masks, sparsity):
    """Global magnitude pruning. Returns new mask dict."""
    if sparsity == 0.0:
        return make_empty_masks(model)
    all_mags = torch.cat([
        (param.data.abs() * masks[name]).flatten()
        for name, param in model.named_parameters()
        if name in masks
    ])
    # Only consider currently active (unmasked) weights
    active_mags = all_mags[all_mags > 0]
    if len(active_mags) == 0:
        return masks
    threshold = torch.quantile(active_mags, sparsity)
    new_masks = {}
    for name, param in model.named_parameters():
        if name in masks:
            new_masks[name] = ((param.data.abs() * masks[name]) > threshold).float()
    return new_masks


def apply_masks(model, masks):
    with torch.no_grad():
        for name, param in model.named_parameters():
            if name in masks:
                param.data *= masks[name]


# ── Training ───────────────────────────────────────────────────────────────────

def train(model, masks, X_tr, Y_tr, epochs=EPOCHS, lr=LR, verbose=False):
    optimizer = optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    criterion = nn.NLLLoss()
    scheduler = optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)

    for epoch in range(epochs):
        model.train()
        optimizer.zero_grad()
        log_probs = model(X_tr)                          # (batch, 4, 10)
        loss = sum(
            criterion(log_probs[:, pos, :], Y_tr[:, pos])
            for pos in range(N_POS)
        )
        loss.backward()

        # Zero out gradients for pruned weights before stepping
        with torch.no_grad():
            for name, param in model.named_parameters():
                if name in masks and param.grad is not None:
                    param.grad *= masks[name]

        optimizer.step()
        scheduler.step()

        # Re-enforce mask (optimizer can drift masked weights slightly)
        apply_masks(model, masks)

    return model


# ── Evaluation ─────────────────────────────────────────────────────────────────

def evaluate(model, X_te, Y_te):
    """Returns avg digit-set match, box win rate, and per-draw scores."""
    model.eval()
    with torch.no_grad():
        log_probs = model(X_te)            # (n, 4, 10)
        probs     = log_probs.exp().numpy()

    preds  = np.argmax(probs, axis=-1)    # (n, 4) — top digit per position
    scores = []
    boxes  = 0
    for i, actual in enumerate(Y_te):
        pred_set   = set(preds[i])
        actual_set = set(actual)
        scores.append(len(pred_set & actual_set))
        # box win: all 4 digits match (any order)
        if pred_set == actual_set and len(actual_set) == len(set(actual)):
            boxes += 1
    return np.mean(scores), boxes / len(Y_te), scores


# ── LTH experiment ─────────────────────────────────────────────────────────────

# Step 1: Initialize and save θ₀
base_model   = LotteryMLP()
theta_0      = copy.deepcopy(base_model.state_dict())   # initial weights

# Step 2: Train full model → θₜ (to find pruning thresholds)
print("  Phase 1: training full model to get pruning thresholds...")
full_model = LotteryMLP()
full_model.load_state_dict(copy.deepcopy(theta_0))
base_masks = make_empty_masks(full_model)
full_model = train(full_model, base_masks, X_train, Y_train)
full_score, full_box, _ = evaluate(full_model, X_test, Y_test)
print(f"           full model done  →  avg match={full_score:.4f}  box rate={full_box:.4f}")
print()

# Step 3-5: Iterative pruning at each sparsity level (LTH)
lth_results = []
current_masks = make_empty_masks(full_model)

print(f"  {'Sparsity':>9}  {'Active / Total':>16}  {'Avg match':>10}  {'Box rate':>9}")
print(f"  {'-'*52}")

for sparsity in SPARSITIES:
    # Prune from the fully trained weights
    new_masks = prune_masks(full_model, current_masks, sparsity)
    active, total = count_active(full_model, new_masks)

    # LTH REWIND: reset to θ₀ but keep the mask
    ticket_model = LotteryMLP()
    ticket_model.load_state_dict(copy.deepcopy(theta_0))
    apply_masks(ticket_model, new_masks)      # zero out pruned weights at init

    # Retrain the winning ticket
    ticket_model = train(ticket_model, new_masks, X_train, Y_train)

    # Evaluate
    avg_match, box_rate, per_draw = evaluate(ticket_model, X_test, Y_test)

    lth_results.append({
        'sparsity': sparsity,
        'active': active,
        'total': total,
        'avg_match': avg_match,
        'box_rate': box_rate,
        'per_draw': per_draw,
    })

    print(f"  {sparsity*100:>8.0f}%  {active:>7,} / {total:<7,}  {avg_match:>10.4f}  {box_rate:>9.4f}")


# ── Random baseline ────────────────────────────────────────────────────────────

rand_scores = []
for actual in Y_test:
    rand_set = set(np.random.randint(0, 10, 4))
    rand_scores.append(len(rand_set & set(actual)))
rand_avg = np.mean(rand_scores)

# v9/v10 on the same test draws
test_start = TRAIN_CUTOFF
v9_scores  = [all_results[test_start + i]['v9_set_avg']  for i in range(len(Y_test))]
v10_scores = [all_results[test_start + i]['v10_set_avg'] for i in range(len(Y_test))]
v9_avg     = np.mean(v9_scores)
v10_avg    = np.mean(v10_scores)

print(f"  {'-'*52}")
print(f"  {'v9  (same draws)':>9}  {'walk-forward':>16}  {v9_avg:>10.4f}")
print(f"  {'v10 (same draws)':>9}  {'walk-forward':>16}  {v10_avg:>10.4f}")
print(f"  {'Random':>9}  {'N/A':>16}  {rand_avg:>10.4f}")
print()


# ── Verdict ────────────────────────────────────────────────────────────────────

best_lth = max(lth_results, key=lambda r: r['avg_match'])
print("=" * 64)
print("  VERDICT")
print("=" * 64)
print(f"  Best LTH ticket:  {best_lth['sparsity']*100:.0f}% sparsity → avg match {best_lth['avg_match']:.4f}")
print(f"  v9 on same draws: {v9_avg:.4f}")
print(f"  v10 on same draws:{v10_avg:.4f}")
print(f"  Random baseline:  {rand_avg:.4f}")
print()

gap_vs_v9 = best_lth['avg_match'] - v9_avg
gap_vs_rand = best_lth['avg_match'] - rand_avg
if gap_vs_rand < 0.05:
    print("  RESULT: LTH model performs at random level (expected for certified RNG).")
    print("  The 'winning ticket' subnetwork learns to fit training noise, not signal.")
elif gap_vs_v9 > 0.02:
    print("  RESULT: LTH model beats v9 on this test window.")
    print("  (Check if this holds on a longer sample — may be sampling variance.)")
else:
    print("  RESULT: LTH model matches v9/v10 range but doesn't exceed them.")
print()
print("  Information-theoretic limit: I(Xt ; X₁..Xₜ₋₁) = 0 bits for certified RNG.")
print("  No architecture (dense or sparse) can exceed random on IID draws.")
print("  LTH is a model-efficiency technique, not a signal-creation technique.")
print("=" * 64)


# ── Chart ──────────────────────────────────────────────────────────────────────

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6))
fig.suptitle('Lottery Ticket Hypothesis — Win 4 Prediction\n'
             'MLP with iterative magnitude pruning + weight rewinding (Frankle & Carlin 2019)',
             fontsize=12, fontfamily='monospace')

sparsity_pcts = [r['sparsity'] * 100 for r in lth_results]
lth_matches   = [r['avg_match']      for r in lth_results]
pct_remaining = [r['active'] / r['total'] * 100 for r in lth_results]

# ── Left: avg match vs sparsity ────────────────────────────────────────────────
ax1.plot(sparsity_pcts, lth_matches, 'o-', color='#8e44ad', linewidth=2.0,
         markersize=7, label='LTH winning ticket', zorder=5)
ax1.axhline(v9_avg,   color='#DD8452', linestyle='--', linewidth=1.5, label=f'v9  ({v9_avg:.4f})')
ax1.axhline(v10_avg,  color='#55A868', linestyle='--', linewidth=1.5, label=f'v10 ({v10_avg:.4f})')
ax1.axhline(rand_avg, color='#C44E52', linestyle=':',  linewidth=1.5, label=f'Random ({rand_avg:.4f})')

# Shade the "no better than random" zone
ax1.fill_between([0, 95], rand_avg - 0.05, rand_avg + 0.05,
                 alpha=0.12, color='#C44E52', label='±0.05 random band')

for x, y in zip(sparsity_pcts, lth_matches):
    ax1.annotate(f'{y:.3f}', (x, y), textcoords='offset points',
                 xytext=(0, 8), ha='center', fontsize=8, fontfamily='monospace')

ax1.set_xlabel('Sparsity (% weights pruned)', fontfamily='monospace')
ax1.set_ylabel('Avg digit-set match (0–4)', fontfamily='monospace')
ax1.set_title('LTH: avg match at each pruning level\n(rewound to initial weights, retrained)',
              fontfamily='monospace', fontsize=9)
ax1.legend(fontsize=9, loc='lower left')
ax1.set_xlim(-2, 97)
ax1.set_ylim(0.8, 2.0)
ax1.grid(alpha=0.3)

# ── Right: parameters remaining vs performance ─────────────────────────────────
color_pts = ['#8e44ad' if m >= v9_avg else '#C44E52' for m in lth_matches]
ax2.scatter(pct_remaining, lth_matches, c=color_pts, s=100, zorder=5)
for x, y, s in zip(pct_remaining, lth_matches, sparsity_pcts):
    ax2.annotate(f'{s:.0f}% pruned\n{y:.3f}', (x, y),
                 textcoords='offset points', xytext=(5, 3),
                 fontsize=7, fontfamily='monospace')

ax2.axhline(v9_avg,   color='#DD8452', linestyle='--', linewidth=1.5, label=f'v9  ({v9_avg:.4f})')
ax2.axhline(v10_avg,  color='#55A868', linestyle='--', linewidth=1.5, label=f'v10 ({v10_avg:.4f})')
ax2.axhline(rand_avg, color='#C44E52', linestyle=':',  linewidth=1.5, label=f'Random ({rand_avg:.4f})')
ax2.fill_between([0, 105], rand_avg - 0.05, rand_avg + 0.05, alpha=0.12, color='#C44E52')

ax2.set_xlabel('Parameters remaining (%)', fontfamily='monospace')
ax2.set_ylabel('Avg digit-set match (0–4)', fontfamily='monospace')
ax2.set_title('Efficiency: fewer params vs performance\n(purple = matches v9, red = below v9)',
              fontfamily='monospace', fontsize=9)
ax2.legend(fontsize=9)
ax2.set_xlim(-2, 107)
ax2.set_ylim(0.8, 2.0)
ax2.grid(alpha=0.3)

plt.tight_layout()
plt.savefig('charts/lth_performance.png', dpi=150, bbox_inches='tight')
plt.close()
print()
print("  Chart saved → charts/lth_performance.png")
