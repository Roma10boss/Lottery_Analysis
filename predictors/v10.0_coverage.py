#!/usr/bin/env python3
"""
WIN 4 v10 - ENSEMBLE SCORING + SLIDING-WINDOW TICKETS
=======================================================
Improvement over v7: ensemble scoring replaces pure recency weighting.
  recency (35%) + positional (25%) + gap/overdue (20%) + position-transition (20%)

Ticket generation stays sliding-window (same as v7) — backtest showed block-design
hurt digit-set avg by -0.045 by spreading tickets into lower-ranked digits.
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import pandas as pd
import numpy as np
import json
import itertools
from datetime import datetime
from collections import Counter


class EnsembleScorer:
    """Blend four frequency signals into a single digit score."""

    def score(self, recent_draws, lookback_r=10, lookback_p=30, lookback_g=50):
        rec = self._recency(recent_draws, lookback_r)
        pos = self._positional(recent_draws, lookback_p)
        gap = self._gap(recent_draws, lookback_g)
        trans = self._transition(recent_draws, recent_draws[0] if recent_draws else [0]*4)

        return {
            dig: (
                0.35 * rec[dig] +
                0.25 * pos[dig] +
                0.20 * gap[dig] +
                0.20 * trans[dig]
            )
            for dig in range(10)
        }

    def _recency(self, draws, lookback):
        d = draws[:lookback]
        all_d = [x for draw in d for x in draw]
        freq = Counter(all_d)
        total = len(all_d) or 1
        fp = {x: freq.get(x, 0) / total for x in range(10)}

        pf = [{} for _ in range(4)]
        for draw in d:
            for p in range(4):
                pf[p][draw[p]] = pf[p].get(draw[p], 0) + 1
        t = len(d) or 1
        for p in range(4):
            for x in pf[p]:
                pf[p][x] /= t

        return {
            x: 0.7 * fp[x] + 0.3 * np.mean([pf[p].get(x, 0) for p in range(4)])
            for x in range(10)
        }

    def _positional(self, draws, lookback):
        d = draws[:lookback]
        pf = [{} for _ in range(4)]
        for draw in d:
            for p in range(4):
                pf[p][draw[p]] = pf[p].get(draw[p], 0) + 1
        for p in range(4):
            t = sum(pf[p].values()) or 1
            for x in pf[p]:
                pf[p][x] /= t
        return {x: np.mean([pf[p].get(x, 0.01) for p in range(4)]) for x in range(10)}

    def _gap(self, draws, lookback):
        d = draws[:lookback]
        scores = {}
        for dig in range(10):
            apps = [i for i, draw in enumerate(d) if dig in draw]
            if not apps:
                scores[dig] = 1.0
            else:
                last = apps[0]
                avg_g = (
                    np.mean([apps[i] - apps[i+1] for i in range(len(apps)-1)])
                    if len(apps) > 1 else last
                )
                # Scale: 0.0 (just appeared) → 1.0 (very overdue)
                scores[dig] = min(1.0, last / max(avg_g * 1.5, 1))
        return scores

    def _transition(self, draws, last_draw, lookback=100):
        """Position-specific lag-1 transition: what digit tends to follow each digit per position."""
        d = draws[:lookback]
        # trans[pos][prev_digit] = Counter(next_digit)
        trans = [[Counter() for _ in range(10)] for _ in range(4)]
        for i in range(len(d) - 1):
            for p in range(4):
                trans[p][d[i][p]][d[i+1][p]] += 1

        scores = {}
        for dig in range(10):
            total_s = 0
            for p in range(4):
                prev = last_draw[p]
                t_dict = trans[p][prev]
                total = sum(t_dict.values())
                total_s += t_dict.get(dig, 0) / total if total > 0 else 0.1
            scores[dig] = total_s / 4
        return scores


def generate_sliding_tickets(scores, n_tickets=4):
    """Sliding-window tickets over top-ranked digits (same structure as v7)."""
    ranked = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
    return [ranked[i:i+4] for i in range(n_tickets)]


def load_data(filepath='data/past_draws.csv'):
    df = pd.read_csv(filepath)
    df = df[df['game_type'] == 'win4'].copy()
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date', ascending=False).reset_index(drop=True)
    return df


def get_recent_draws(df, n_draws=100):
    recent = []
    for i in range(min(n_draws, len(df))):
        draw = [int(df.iloc[i][f'n{j}']) for j in range(1, 5)]
        recent.append(draw)
    return recent


def main():
    print("=" * 80)
    print("WIN 4 v10 — ENSEMBLE + COVERAGE OPTIMIZER".center(80))
    print("=" * 80)
    print()
    print("Note: CSV data is stale (Apr 28). For up-to-date predictions run audit_all.py.")
    print()

    df = load_data()
    recent_draws = get_recent_draws(df, n_draws=100)
    last_draw = recent_draws[0]

    print(f"Last draw (from CSV): {last_draw}")
    print()

    scorer = EnsembleScorer()
    scores = scorer.score(recent_draws)

    print("ENSEMBLE DIGIT SCORES (recency 35% + positional 25% + gap 20% + transition 20%):")
    ranked = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
    for i, dig in enumerate(ranked):
        bar = '█' * int(scores[dig] * 80)
        rank_marker = f"[top-{i+1}]" if i < 8 else "     "
        print(f"  Digit {dig}: {scores[dig]:.4f}  {bar}  {rank_marker}")
    print()

    tickets = generate_sliding_tickets(scores)

    print("=" * 80)
    print("TOP 4 RECOMMENDATIONS".center(80))
    print("=" * 80)
    print()
    for i, ticket in enumerate(tickets, 1):
        avg_score = np.mean([scores[d] for d in ticket])
        print(f"  {i}. {ticket}  avg score: {avg_score:.4f}")
    print()

    print("=" * 80)
    print("COMBINATION BET EXPANSION ($0.50 per unit)".center(80))
    print("=" * 80)
    print()

    all_combinations = []
    for i, ticket in enumerate(tickets, 1):
        perms = sorted(set(itertools.permutations(ticket)))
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
        'version': 'v10_ensemble_sliding',
        'last_draw': last_draw,
        'digit_scores': {str(k): float(v) for k, v in scores.items()},
        'base_tickets': [list(map(int, t)) for t in tickets],
        'all_combinations': [list(p) for p in all_combinations],
        'total_cost': total_cost
    }

    output_path = 'data/my_tickets_win4_v10.json'
    with open(output_path, 'w') as f:
        json.dump(output, f, indent=2)
    print(f"Predictions saved to {output_path}")


if __name__ == '__main__':
    main()
