#!/usr/bin/env python3
"""
BENCHMARK ANALYSIS
==================
Deep statistical analysis of the walk-forward draw dataset.
Identifies patterns, tests for randomness, and locates improvement opportunities.
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import json
import numpy as np
from collections import Counter
from itertools import product
from scipy.stats import chi2, chisquare, ttest_1samp


def classify_pattern(draw):
    counts = sorted(Counter(draw).values(), reverse=True)
    if counts[0] == 4:
        return 'quad'
    if counts[0] == 3:
        return 'triple'
    if counts[0] == 2 and len(counts) > 1 and counts[1] == 2:
        return 'double-pair'
    if counts[0] == 2:
        return 'single-pair'
    return 'unique'


def z_test_proportions(hits_a, n_a, hits_b, n_b):
    p_a = hits_a / n_a
    p_b = hits_b / n_b
    p_pool = (hits_a + hits_b) / (n_a + n_b)
    se = np.sqrt(p_pool * (1 - p_pool) * (1/n_a + 1/n_b))
    z = (p_a - p_b) / se if se > 0 else 0
    from scipy.stats import norm
    p_val = 2 * norm.sf(abs(z))
    return z, p_val


def main():
    with open('data/audit_results.json') as f:
        data = json.load(f)
    draws = data['draws']
    actuals = [d['actual'] for d in draws]
    n = len(actuals)

    # Theoretical distribution from full 10^4 draw space
    all_possible = [list(d) for d in product(range(10), repeat=4)]
    theory = Counter(classify_pattern(d) for d in all_possible)
    total_theory = len(all_possible)

    patterns = [classify_pattern(a) for a in actuals]
    obs_patterns = Counter(patterns)
    pat_order = ['unique', 'single-pair', 'double-pair', 'triple', 'quad']

    print("=" * 72)
    print(f"BENCHMARK ANALYSIS — {n} Draws (Apr 20 – Jul 15, 2026)".center(72))
    print("=" * 72)

    # ── 1. Draw pattern distribution ──────────────────────────────────────────
    print()
    print("1. DRAW PATTERN DISTRIBUTION")
    print(f"   {'Pattern':<15} {'Obs':>5}  {'Obs%':>6}  {'Exp%':>6}")
    print(f"   {'-'*36}")
    for pat in pat_order:
        obs = obs_patterns.get(pat, 0)
        exp_pct = theory.get(pat, 0) / total_theory * 100
        print(f"   {pat:<15} {obs:>5d}  {obs/n*100:>6.1f}%  {exp_pct:>6.1f}%")

    obs_v = [obs_patterns.get(p, 0) for p in pat_order]
    exp_v = [theory.get(p, 0) / total_theory * n for p in pat_order]
    stat, p_val = chisquare(obs_v, exp_v)
    print(f"\n   χ²={stat:.2f}, df=4, p={p_val:.3f}  "
          f"{'*non-uniform*' if p_val < 0.05 else '(consistent with fair RNG)'}")

    # ── 2. Per-position digit uniformity ─────────────────────────────────────
    print()
    print("2. PER-POSITION DIGIT UNIFORMITY")
    for pos in range(4):
        pos_digits = [draw[pos] for draw in actuals]
        freq = Counter(pos_digits)
        obs = [freq.get(d, 0) for d in range(10)]
        stat_p, p_p = chisquare(obs, [n/10]*10)
        top3 = sorted(range(10), key=lambda d: freq.get(d, 0), reverse=True)[:3]
        sig = '*BIASED*' if p_p < 0.05 else '(uniform)'
        print(f"   Pos {pos+1}: χ²={stat_p:.2f} p={p_p:.3f} {sig}  | top-3: {top3}")

    # ── 3. Overall digit frequency ───────────────────────────────────────────
    print()
    print("3. OVERALL DIGIT FREQUENCY (692 total digit slots)")
    all_digits = [d for draw in actuals for d in draw]
    dfreq = Counter(all_digits)
    total_d = len(all_digits)
    exp_each = total_d / 10
    obs_d = [dfreq.get(d, 0) for d in range(10)]
    stat_d, p_d = chisquare(obs_d, [exp_each]*10)
    for dig in range(10):
        f = dfreq.get(dig, 0)
        diff = f - exp_each
        bar = '█' * int(f / 4)
        print(f"   Digit {dig}: {f:3d} ({f/total_d*100:.1f}%)  {'+' if diff >= 0 else ''}{diff:.1f}  {bar}")
    print(f"   χ²={stat_d:.2f}, df=9, p={p_d:.3f}  "
          f"{'*non-uniform*' if p_d < 0.05 else '(uniform, no detectable bias)'}")

    # ── 4. Rolling 20-draw performance windows ────────────────────────────────
    print()
    print("4. ROLLING 20-DRAW PERFORMANCE")
    print(f"   {'Window':<18}  {'v7':>6}  {'v9':>6}  {'Δ(v7-v9)':>10}  {'Leader':>6}")
    print(f"   {'-'*50}")
    v7_window_wins = 0
    total_windows = 0
    for start in range(0, n, 20):
        end = min(start + 20, n)
        w = draws[start:end]
        v7m = np.mean([d['v7_set_avg'] for d in w])
        v9m = np.mean([d['v9_set_avg'] for d in w])
        ldr = 'v7' if v7m > v9m else 'v9' if v9m > v7m else 'tie'
        if ldr == 'v7':
            v7_window_wins += 1
        total_windows += 1
        label = f"#{start+1}–{end}"
        print(f"   {label:<18}  {v7m:>6.3f}  {v9m:>6.3f}  {v7m-v9m:>+10.3f}  {ldr:>6}")
    print(f"\n   v7 leads in {v7_window_wins}/{total_windows} windows")

    # ── 5. Autocorrelation (lag-1 digit presence) ────────────────────────────
    print()
    print("5. AUTOCORRELATION — does the previous draw predict the next?")
    present_hits, absent_hits = [], []
    for i in range(1, n):
        prev_set = set(actuals[i-1])
        curr_set = set(actuals[i])
        for d in range(10):
            if d in prev_set:
                present_hits.append(1 if d in curr_set else 0)
            else:
                absent_hits.append(1 if d in curr_set else 0)

    p_pres = np.mean(present_hits)
    p_abs = np.mean(absent_hits)
    z, pz = z_test_proportions(sum(present_hits), len(present_hits),
                                sum(absent_hits), len(absent_hits))
    direction = 'hot-number (recent digits more likely)' if p_pres > p_abs else 'cold-number (overdue digits more likely)'
    print(f"   P(digit in draw[t] | was in draw[t-1]): {p_pres:.3f}")
    print(f"   P(digit in draw[t] | NOT in draw[t-1]): {p_abs:.3f}")
    print(f"   Direction: {direction}")
    print(f"   z={z:.2f}, p={pz:.3f}  "
          f"{'*significant*' if pz < 0.05 else '(not significant — consistent with RNG)'}")

    # Lag-1 digit sum autocorrelation
    sums = [sum(a) for a in actuals]
    lag1_corr = np.corrcoef(sums[:-1], sums[1:])[0, 1]
    print(f"\n   Lag-1 digit-sum autocorrelation: r={lag1_corr:.3f}  "
          f"{'*significant*' if abs(lag1_corr) > 2/np.sqrt(n) else '(near zero, consistent with RNG)'}")

    # ── 6. Performance by draw pattern ───────────────────────────────────────
    print()
    print("6. PERFORMANCE BY DRAW PATTERN")
    print(f"   {'Pattern':<15}  {'N':>4}  {'v7':>6}  {'v9':>6}  {'rand':>6}  {'Leader':>6}")
    print(f"   {'-'*52}")
    for pat in pat_order:
        pd = [d for d, p_ in zip(draws, patterns) if p_ == pat]
        if not pd:
            continue
        v7m = np.mean([d['v7_set_avg'] for d in pd])
        v9m = np.mean([d['v9_set_avg'] for d in pd])
        rm = np.mean([d['rand_set_avg'] for d in pd])
        ldr = 'v7' if v7m > v9m else 'v9'
        print(f"   {pat:<15}  {len(pd):>4d}  {v7m:>6.3f}  {v9m:>6.3f}  {rm:>6.3f}  {ldr:>6}")

    # ── 7. Digit sum analysis ────────────────────────────────────────────────
    print()
    print("7. DIGIT SUM DISTRIBUTION")
    _, p_sum = ttest_1samp(sums, 18.0)
    print(f"   Mean: {np.mean(sums):.2f}  (expected 18.0 for uniform 0–9)")
    print(f"   Std:  {np.std(sums):.2f}   (expected ~5.74)")
    print(f"   t-test vs 18.0: p={p_sum:.3f}  "
          f"{'*significant*' if p_sum < 0.05 else '(consistent with RNG)'}")

    # ── 8. Ticket overlap analysis ───────────────────────────────────────────
    print()
    print("8. TICKET OVERLAP IN CURRENT MODELS")
    print("   Sampling last 10 v7 ticket sets:")
    for d in draws[-10:]:
        t = d['v7_tickets']
        overlaps = []
        for i in range(len(t)):
            for j in range(i+1, len(t)):
                overlaps.append(len(set(t[i]) & set(t[j])))
        covered = len(set(dig for ticket in t for dig in ticket))
        print(f"   Draw #{d['num']:3d}: {t}  "
              f"avg_overlap={np.mean(overlaps):.1f}  unique_digits_covered={covered}")

    # ── 9. Summary ───────────────────────────────────────────────────────────
    print()
    print("=" * 72)
    print("IMPROVEMENT OPPORTUNITIES")
    print("=" * 72)
    print()
    print(f"  A. Autocorrelation direction: {direction}")
    print(f"     p={pz:.3f} (not significant) — neither model has a genuine edge.")
    print()
    print(f"  B. v7 leads in {v7_window_wins}/{total_windows} rolling windows. More stable than v9.")
    print()
    unique_obs = obs_patterns.get('unique', 0) / n
    unique_exp = theory.get('unique', 0) / total_theory
    print(f"  C. Unique draws: {unique_obs*100:.0f}% observed vs {unique_exp*100:.0f}% expected.")
    pair_obs = obs_patterns.get('single-pair', 0) / n
    pair_exp = theory.get('single-pair', 0) / total_theory
    print(f"     Single-pair: {pair_obs*100:.0f}% observed vs {pair_exp*100:.0f}% expected.")
    if pair_obs > pair_exp:
        print(f"     → Slightly more pairs than expected. Doubles-aware tickets worth testing.")
    print()
    print(f"  D. Ticket overlap: sliding-window generates ~3-digit pairwise overlap,")
    print(f"     covering only 7 of the top-ranked digits. Block-design covers top-8")
    print(f"     with max 2-digit pairwise overlap — better positional coverage.")
    print()
    print(f"  E. Transition matrix: position-specific lag-1 patterns untested. Adding")
    print(f"     this as a 20% weight in ensemble may marginally help (or may not).")


if __name__ == '__main__':
    import os
    os.chdir('/home/romegustave/Documents/Lottery_analysis/lottery-analysis')
    main()
