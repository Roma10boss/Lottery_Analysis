#!/usr/bin/env python3
"""
DUAL-TRACKING SYSTEM
====================
Tracks two prediction approaches simultaneously:
- PRIMARY (v7.0 Pure Recency): Actual betting, track with real $ ROI
- PAPER TRADE (v9.0 Frequency-Gap): Track performance without betting

Decision Criteria for Switching to v9.0:
1. v9.0 beats v7.0 for 7 consecutive draws, OR
2. v9.0 averages ≥1.50 over last 10 draws while v7.0 < 1.40, OR
3. v9.0 hits ≥60% excellent rate (≥2.0 matches) over 10 draws

Usage:
    python3 dual_track_predictions.py record <draw_num> <date> <time> <n1> <n2> <n3> <n4>
    python3 dual_track_predictions.py status
    python3 dual_track_predictions.py compare
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import json
import sys
from datetime import datetime
import numpy as np


class DualTracker:
    """Tracks both prediction approaches side-by-side"""

    def __init__(self, data_file='data/dual_tracking.json'):
        self.data_file = data_file
        self.load_data()

    def load_data(self):
        try:
            with open(self.data_file, 'r') as f:
                self.data = json.load(f)
        except FileNotFoundError:
            # Initialize new tracking
            self.data = {
                'primary_method': 'v7.0_pure_recency',
                'paper_method': 'v9.0_frequency_gap',
                'start_date': datetime.now().isoformat(),
                'draws': [],
                'switch_criteria': {
                    'consecutive_wins_needed': 7,
                    'avg_threshold_v9': 1.50,
                    'avg_threshold_v7': 1.40,
                    'excellent_rate_needed': 0.60
                }
            }

    def save_data(self):
        with open(self.data_file, 'w') as f:
            json.dump(self.data, f, indent=2)

    def record_draw(self, draw_num, date, time_of_day, actual_draw):
        """Record a new draw result and compare both approaches"""
        try:
            with open('data/my_tickets_win4_v7.0.json') as f:
                v7_tickets = json.load(f)['base_tickets']
        except Exception:
            v7_tickets = []

        try:
            with open('data/my_tickets_win4_v9.0.json') as f:
                v9_tickets = json.load(f)['base_tickets']
        except Exception:
            v9_tickets = []

        v7_matches = [len(set(actual_draw) & set(ticket)) for ticket in v7_tickets]
        v9_matches = [len(set(actual_draw) & set(ticket)) for ticket in v9_tickets]

        v7_avg = np.mean(v7_matches) if v7_matches else 0
        v9_avg = np.mean(v9_matches) if v9_matches else 0

        if v9_avg > v7_avg:
            winner = 'v9.0'
        elif v7_avg > v9_avg:
            winner = 'v7.0'
        else:
            winner = 'tie'

        draw_record = {
            'draw_num': draw_num,
            'date': date,
            'time': time_of_day,
            'actual': actual_draw,
            'v7_predictions': v7_tickets,
            'v7_matches': v7_matches,
            'v7_avg': float(v7_avg),
            'v9_predictions': v9_tickets,
            'v9_matches': v9_matches,
            'v9_avg': float(v9_avg),
            'winner': winner
        }

        self.data['draws'].append(draw_record)
        self.save_data()

        return draw_record

    def get_stats(self, lookback=None):
        """Get performance statistics"""
        draws = self.data['draws']
        if lookback:
            draws = draws[-lookback:]

        if not draws:
            return None

        v7_avgs = [d['v7_avg'] for d in draws]
        v9_avgs = [d['v9_avg'] for d in draws]

        stats = {
            'total_draws': len(draws),
            'v7_avg': np.mean(v7_avgs),
            'v7_excellent': sum(1 for avg in v7_avgs if avg >= 2.0),
            'v7_good': sum(1 for avg in v7_avgs if avg >= 1.5),
            'v9_avg': np.mean(v9_avgs),
            'v9_excellent': sum(1 for avg in v9_avgs if avg >= 2.0),
            'v9_good': sum(1 for avg in v9_avgs if avg >= 1.5),
            'v9_wins': sum(1 for d in draws if d['winner'] == 'v9.0'),
            'v7_wins': sum(1 for d in draws if d['winner'] == 'v7.0'),
            'ties': sum(1 for d in draws if d['winner'] == 'tie'),
        }

        return stats

    def check_switch_criteria(self):
        """Check if we should switch to v9.0"""
        criteria = self.data['switch_criteria']
        draws = self.data['draws']

        if len(draws) < 7:
            return False, "Need at least 7 draws of data"

        # Criterion 1: 7 consecutive wins
        last_7 = draws[-7:]
        consecutive_v9_wins = all(d['winner'] == 'v9.0' for d in last_7)
        if consecutive_v9_wins:
            return True, "SWITCH: v9.0 won 7 consecutive draws"

        # Criterion 2: v9.0 ≥1.50 avg over last 10, v7.0 < 1.40
        if len(draws) >= 10:
            last_10 = draws[-10:]
            v9_avg_10 = np.mean([d['v9_avg'] for d in last_10])
            v7_avg_10 = np.mean([d['v7_avg'] for d in last_10])

            if v9_avg_10 >= criteria['avg_threshold_v9'] and v7_avg_10 < criteria['avg_threshold_v7']:
                return True, f"SWITCH: v9.0 avg {v9_avg_10:.2f} beats v7.0 avg {v7_avg_10:.2f}"

        # Criterion 3: v9.0 ≥60% excellent rate over last 10
        if len(draws) >= 10:
            last_10 = draws[-10:]
            v9_excellent = sum(1 for d in last_10 if d['v9_avg'] >= 2.0)
            excellent_rate = v9_excellent / 10

            if excellent_rate >= criteria['excellent_rate_needed']:
                return True, f"SWITCH: v9.0 has {excellent_rate*100:.0f}% excellent rate"

        return False, "Continue paper trading v9.0"

    def print_status(self):
        """Print current status"""
        print("=" * 80)
        print("DUAL-TRACKING STATUS".center(80))
        print("=" * 80)
        print()

        print(f"PRIMARY METHOD (Actual Bets): {self.data['primary_method']}")
        print(f"PAPER TRADE METHOD: {self.data['paper_method']}")
        print(f"Tracking Since: {self.data['start_date'][:10]}")
        print()

        overall_stats = self.get_stats()
        if overall_stats:
            print(f"OVERALL PERFORMANCE ({overall_stats['total_draws']} draws):")
            print(f"  v7.0 Pure Recency:")
            print(f"    Average: {overall_stats['v7_avg']:.2f}")
            print(f"    Excellent (≥2.0): {overall_stats['v7_excellent']}/{overall_stats['total_draws']}")
            print(f"    Good (≥1.5): {overall_stats['v7_good']}/{overall_stats['total_draws']}")
            print()
            print(f"  v9.0 Frequency-Gap (PAPER):")
            print(f"    Average: {overall_stats['v9_avg']:.2f}")
            print(f"    Excellent (≥2.0): {overall_stats['v9_excellent']}/{overall_stats['total_draws']}")
            print(f"    Good (≥1.5): {overall_stats['v9_good']}/{overall_stats['total_draws']}")
            print()
            print(f"HEAD-TO-HEAD:")
            print(f"  v9.0 Wins: {overall_stats['v9_wins']}")
            print(f"  v7.0 Wins: {overall_stats['v7_wins']}")
            print(f"  Ties: {overall_stats['ties']}")
            print()

        if len(self.data['draws']) >= 7:
            last_7_stats = self.get_stats(lookback=7)
            print(f"LAST 7 DRAWS PERFORMANCE:")
            print(f"  v7.0: {last_7_stats['v7_avg']:.2f} avg ({last_7_stats['v7_wins']} wins)")
            print(f"  v9.0: {last_7_stats['v9_avg']:.2f} avg ({last_7_stats['v9_wins']} wins)")
            print()

        should_switch, reason = self.check_switch_criteria()
        print("SWITCH DECISION:")
        print(f"  {reason}")
        print()

    def print_comparison(self):
        """Print detailed draw-by-draw comparison"""
        print("=" * 100)
        print("DRAW-BY-DRAW COMPARISON".center(100))
        print("=" * 100)
        print()

        print("Draw | Date       | Time    | Actual      | v7.0 Avg | v9.0 Avg | Winner")
        print("-----|------------|---------|-------------|----------|----------|--------")

        for draw in self.data['draws']:
            actual_str = f"{draw['actual'][0]}-{draw['actual'][1]}-{draw['actual'][2]}-{draw['actual'][3]}"
            winner_marker = {
                'v7.0': 'v7.0',
                'v9.0': 'v9.0',
                'tie': 'TIE'
            }[draw['winner']]

            print(f"  {draw['draw_num']:2d} | {draw['date']} | {draw['time']:7s} | {actual_str:11s} | "
                  f"{draw['v7_avg']:4.2f}    | {draw['v9_avg']:4.2f}    | {winner_marker}")

        print()


def main():
    """Main CLI"""
    tracker = DualTracker()

    if len(sys.argv) < 2:
        tracker.print_status()
        return

    command = sys.argv[1]

    if command == 'record':
        if len(sys.argv) != 8:
            print("Usage: dual_track_predictions.py record <draw_num> <date> <time> <n1> <n2> <n3> <n4>")
            sys.exit(1)

        draw_num = int(sys.argv[2])
        date = sys.argv[3]
        time_of_day = sys.argv[4]
        actual_draw = [int(sys.argv[5]), int(sys.argv[6]), int(sys.argv[7]), int(sys.argv[8])]

        print(f"Recording Draw {draw_num}: {actual_draw}")
        record = tracker.record_draw(draw_num, date, time_of_day, actual_draw)

        print(f"\nResults:")
        print(f"  v7.0 (Primary): {record['v7_avg']:.2f} avg")
        print(f"  v9.0 (Paper):   {record['v9_avg']:.2f} avg")
        print(f"  Winner: {record['winner']}")
        print()

        # Check if we should switch
        should_switch, reason = tracker.check_switch_criteria()
        if should_switch:
            print("=" * 80)
            print(reason)
            print("=" * 80)

    elif command == 'status':
        tracker.print_status()

    elif command == 'compare':
        tracker.print_comparison()

    else:
        print(f"Unknown command: {command}")
        print("Usage: dual_track_predictions.py [record|status|compare]")


if __name__ == '__main__':
    main()
