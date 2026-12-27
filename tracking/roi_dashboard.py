#!/usr/bin/env python3
"""
ROI DASHBOARD — Win 4 · Pick 3 · Powerball · Mega Millions
============================================================
Daily decision tool: what to play, how much to spend, P&L tracking.

Usage:
    python3 roi_dashboard.py                      # dashboard (auto-fetches jackpots)
    python3 roi_dashboard.py --pb 450 --mm 720    # override jackpots manually in $M
    python3 roi_dashboard.py record <game> <spent> <won>
        game: win4 | pick3 | powerball | megamillions
        e.g.: python3 roi_dashboard.py record win4 2.00 0.00
              python3 roi_dashboard.py record pick3 2.00 500.00
    python3 roi_dashboard.py --set-schedule mon,wed,fri   # play 3 days/week
    python3 roi_dashboard.py --set-schedule 7             # play every day (default)
    python3 roi_dashboard.py --set-schedule 3             # 3 evenly spaced days

Does NOT modify any existing scripts or data files.
P&L stored in data/pnl_tracker.json
Schedule stored in data/play_schedule.json
"""

import os as _os
_os.chdir(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))


import urllib.request
import csv
import io
import json
import re
import sys
import os
import numpy as np
from datetime import datetime
from collections import Counter

os.chdir('/home/romegustave/Documents/Lottery_analysis/lottery-analysis')

# ── Game constants ─────────────────────────────────────────────────────────────

PB_COMBINATIONS  = 292_201_338   # C(69,5) × 26
MM_COMBINATIONS  = 302_575_350   # C(70,5) × 25

# Non-jackpot fixed EV per $2 ticket (documented from payout tables)
PB_FIXED_EV = 0.32
MM_FIXED_EV = 0.26

# After-tax cash factor: advertised × 0.60 (cash lump) × 0.63 (37% federal tax)
AFTER_TAX = 0.378

PNL_FILE      = 'data/pnl_tracker.json'
SCHEDULE_FILE = 'data/play_schedule.json'

DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
DAY_MAP   = {d.lower(): i for i, d in enumerate(DAY_NAMES)}
DAY_MAP.update({d[:2].lower(): i for i, d in enumerate(DAY_NAMES)})


# ── Data fetchers ──────────────────────────────────────────────────────────────

def fetch_win4(n=100):
    url = 'https://data.ny.gov/api/views/hj4u-8nyt/rows.csv?accessType=DOWNLOAD'
    with urllib.request.urlopen(url, timeout=60) as resp:
        content = resp.read().decode('utf-8')
    reader = csv.DictReader(io.StringIO(content))
    draws = []
    for r in reader:
        try:
            date = datetime.strptime(r['Draw Date'], '%m/%d/%Y').strftime('%Y-%m-%d')
            for time_label, field in [('midday', 'Midday Win 4 #'), ('evening', 'Evening Win 4 #')]:
                val = r.get(field, '').strip().zfill(4)
                if len(val) == 4 and val.isdigit():
                    draws.append({'date': date, 'time': time_label,
                                  'digits': [int(val[i]) for i in range(4)]})
        except Exception:
            continue
    draws.sort(key=lambda x: (x['date'], 0 if x['time'] == 'evening' else 1), reverse=True)
    return draws[:n]


def fetch_pick3(n=100):
    url = 'https://data.ny.gov/api/views/n4w8-wxte/rows.csv?accessType=DOWNLOAD'
    with urllib.request.urlopen(url, timeout=60) as resp:
        content = resp.read().decode('utf-8')
    reader = csv.DictReader(io.StringIO(content))
    draws = []
    for r in reader:
        try:
            date = datetime.strptime(r['Draw Date'], '%m/%d/%Y').strftime('%Y-%m-%d')
            for time_label, field in [('midday', 'Midday Daily #'), ('evening', 'Evening Daily #')]:
                val = r.get(field, '').strip().zfill(3)
                if len(val) == 3 and val.isdigit():
                    draws.append({'date': date, 'time': time_label,
                                  'digits': [int(val[i]) for i in range(3)]})
        except Exception:
            continue
    draws.sort(key=lambda x: (x['date'], 0 if x['time'] == 'evening' else 1), reverse=True)
    return draws[:n]


def fetch_jackpots():
    """
    Auto-fetch current Powerball and Mega Millions jackpots.
    Returns (pb_m, mm_m) in $M, or None for each if fetch fails.
    Sources:
      PB  — powerball.com official JSON API
      MM  — same API family, fallback to usamega.com HTML scrape
    """
    headers = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'}
    pb_m = mm_m = None

    # Powerball — official JSON API
    try:
        req = urllib.request.Request(
            'https://www.powerball.com/api/v1/jackpots/powerball', headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
            entry = data[0] if isinstance(data, list) else data
            pb_m = round(int(entry['jackpot_amount']) / 1_000_000, 1)
    except Exception:
        pass

    # Mega Millions — try same API family first
    try:
        req = urllib.request.Request(
            'https://www.powerball.com/api/v1/jackpots/mega-millions', headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
            entry = data[0] if isinstance(data, list) else data
            mm_m = round(int(entry['jackpot_amount']) / 1_000_000, 1)
    except Exception:
        pass

    # Mega Millions fallback — usamega.com HTML
    if mm_m is None:
        try:
            req = urllib.request.Request('https://www.usamega.com/', headers=headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                html = resp.read().decode('utf-8', errors='ignore')
            m = re.search(
                r'Mega Millions.*?(\$[\d,.]+)\s*(Million|Billion)',
                html, re.DOTALL | re.IGNORECASE)
            if m:
                val = float(m.group(1).replace('$', '').replace(',', ''))
                if m.group(2).lower() == 'billion':
                    val *= 1000
                mm_m = round(val, 1)
        except Exception:
            pass

    return pb_m, mm_m


# ── Predictor (v9 adapted for n positions) ─────────────────────────────────────

def predict_straight(recent_draws, n_positions):
    """
    Recommend one straight ticket: top digit per position by positional
    frequency + overdue bonus (v9 logic adapted for any n_positions).
    """
    d = [draw['digits'] for draw in recent_draws[:100]]

    gaps = {}
    for dig in range(10):
        apps = [i for i, draw in enumerate(d) if dig in draw]
        if not apps:
            gaps[dig] = True
        else:
            last = apps[0]
            avg_g = (np.mean([apps[i] - apps[i+1] for i in range(len(apps)-1)])
                     if len(apps) > 1 else last)
            gaps[dig] = last > avg_g * 1.5

    pf = [Counter() for _ in range(n_positions)]
    for draw in d:
        for p in range(n_positions):
            pf[p][draw[p]] += 1

    ticket = []
    for p in range(n_positions):
        total = sum(pf[p].values()) or 1
        score = {dig: pf[p][dig] / total + (0.15 if gaps[dig] else 0.0)
                 for dig in range(10)}
        ticket.append(max(score, key=lambda x: score[x]))
    return ticket


# ── Unpopular number picker (for PB / MM jackpot splitting reduction) ──────────

def unpopular_ticket(game):
    """
    Pick numbers statistically less likely to be chosen by other players,
    reducing expected jackpot splitting when you win.

    Avoids: birthday range (1-31), round numbers, consecutive pairs, clustering,
    and culturally 'lucky' numbers (3,7,11,13,21,27...).
    This is a real edge for pari-mutuel jackpots — not prediction, just less sharing.
    """
    if game == 'powerball':
        white_max, special_max, n_white = 69, 26, 5
    else:  # mega millions
        white_max, special_max, n_white = 70, 25, 5

    LUCKY = {3, 7, 11, 13, 17, 21, 27, 33, 44}
    PRIME = {37, 41, 43, 47, 53, 59, 61, 67}  # high primes look random to most people

    def pop_score(n):
        s = 0.0
        if n <= 31:     s -= 3.0   # birthday range — heavily overplayed
        if n % 10 == 0: s -= 2.0   # round numbers
        if n % 5 == 0:  s -= 1.0   # multiples of 5
        if n in LUCKY:  s -= 1.0   # culturally lucky
        if n % 2 == 0:  s -= 0.3   # even numbers slightly more popular
        if n in PRIME:  s += 0.5   # high primes look unpredictably random
        return s

    def special_score(n):
        s = 0.0
        if n <= 12:     s -= 2.0   # month numbers — most popular for special ball
        if n == 7:      s -= 1.0   # extra popular
        if n % 5 == 0:  s -= 1.0
        if n % 2 == 0:  s -= 0.3
        return s

    # White balls: most unpopular, no consecutive, no tight clustering (gap ≥ 3)
    candidates = sorted(range(1, white_max + 1), key=pop_score, reverse=True)
    white = []
    for n in candidates:
        if len(white) == n_white:
            break
        if any(abs(n - w) <= 2 for w in white):   # enforce gap ≥ 3
            continue
        white.append(n)

    # Relax clustering if we didn't get enough numbers
    if len(white) < n_white:
        white = []
        for n in candidates:
            if len(white) == n_white:
                break
            if any(abs(n - w) == 1 for w in white):
                continue
            white.append(n)
    white.sort()

    # Special ball: avoid month numbers and popular picks
    special = max(range(1, special_max + 1), key=special_score)

    return white, special


# ── Jackpot EV calculator ──────────────────────────────────────────────────────

def jackpot_ev(jackpot_m, combinations, fixed_ev, label):
    """
    Returns EV per $2 ticket and a PLAY/CONSIDER/SKIP recommendation.

    Ticket sales scale with jackpot (empirical fit):
      sales ≈ 50M base + 150K per $1M jackpot
    This drives expected jackpot splitting, which suppresses EV at big jackpots.

    Recommendation vs. Win 4 (-50% ROI) as the baseline:
      PLAY      EV ROI > -40%   (better than Win 4)
      CONSIDER  EV ROI -40%–-50% (comparable to Win 4)
      SKIP      EV ROI < -50%   (worse than Win 4 — no reason to play)
    """
    jackpot = jackpot_m * 1_000_000
    tickets_sold = 50_000_000 + jackpot_m * 150_000
    expected_winners = tickets_sold / combinations
    share = 1.0 / (1.0 + expected_winners)

    jackpot_ev_per_ticket = (1.0 / combinations) * jackpot * AFTER_TAX * share
    total_ev = fixed_ev + jackpot_ev_per_ticket
    roi = (total_ev - 2.0) / 2.0

    if roi > -0.40:
        rec  = 'PLAY'
        note = 'Better ROI than Win 4 — worth a single ticket'
    elif roi > -0.50:
        rec  = 'CONSIDER'
        note = 'Similar ROI to Win 4 — your call'
    else:
        rec  = 'SKIP'
        note = 'Worse than Win 4 — save the $2'

    return {'jackpot_m': jackpot_m, 'ev': total_ev, 'roi': roi,
            'recommendation': rec, 'note': note}


def breakeven_jackpot(combinations, fixed_ev, label):
    """Estimate jackpot size where ROI matches Win 4 (-50%)."""
    for jm in range(100, 3001, 10):
        j  = jm * 1_000_000
        ts = 50_000_000 + jm * 150_000
        ew = ts / combinations
        ev = fixed_ev + (1.0 / combinations) * j * AFTER_TAX * (1.0 / (1.0 + ew))
        if ev >= 1.0:
            return jm
    return None


# ── Play schedule ──────────────────────────────────────────────────────────────

def load_schedule():
    try:
        with open(SCHEDULE_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {'play_days': list(range(7))}


def save_schedule(schedule):
    with open(SCHEDULE_FILE, 'w') as f:
        json.dump(schedule, f, indent=2)


def is_play_day(schedule):
    return datetime.now().weekday() in schedule['play_days']


def set_schedule(arg):
    """Parse --set-schedule argument and save to file."""
    if arg.isdigit():
        n = int(arg)
        if n == 0:
            print("0 play days means never play — keeping current schedule.")
            return
        elif n >= 7:
            play_days = list(range(7))
        else:
            step = 7 / n
            play_days = sorted({int(round(i * step)) % 7 for i in range(n)})
            while len(play_days) < n:
                for d in range(7):
                    if d not in play_days:
                        play_days.append(d)
                        play_days.sort()
                        break
    else:
        parts = [p.strip().lower() for p in re.split(r'[,\s]+', arg) if p.strip()]
        play_days = []
        for p in parts:
            if p in DAY_MAP:
                play_days.append(DAY_MAP[p])
            else:
                print(f"Unknown day '{p}'. Use: mon, tue, wed, thu, fri, sat, sun")
                return
        play_days = sorted(set(play_days))

    schedule = {'play_days': play_days}
    save_schedule(schedule)
    days_str = ', '.join(DAY_NAMES[d] for d in play_days)
    days_per_week = len(play_days)
    monthly_spend = days_per_week / 7 * 30 * 4
    print(f"  Schedule saved: play on {days_str}  ({days_per_week}/7 days)")
    print(f"  Monthly spend (Win4+Pick3): ~${monthly_spend:.0f}")
    print(f"  Expected monthly loss:      ~${monthly_spend * 0.50:.0f}")


# ── P&L tracker ───────────────────────────────────────────────────────────────

def load_pnl():
    try:
        with open(PNL_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {'entries': []}


def save_pnl(data):
    with open(PNL_FILE, 'w') as f:
        json.dump(data, f, indent=2)


def record_result(game, spent, won):
    valid = {'win4', 'pick3', 'powerball', 'megamillions'}
    if game not in valid:
        print(f"Unknown game '{game}'. Use: {', '.join(sorted(valid))}")
        sys.exit(1)
    data = load_pnl()
    data['entries'].append({
        'date': datetime.now().strftime('%Y-%m-%d'),
        'game': game,
        'spent': round(spent, 2),
        'won':   round(won, 2),
        'net':   round(won - spent, 2),
    })
    save_pnl(data)
    print(f"  Recorded  {game:<14}  spent=${spent:.2f}  won=${won:.2f}  net=${won-spent:+.2f}")
    summary = pnl_summary(data)
    print(f"  Running   spent=${summary['total_spent']:.2f}  "
          f"won=${summary['total_won']:.2f}  "
          f"net=${summary['net']:+.2f}  ROI={summary['roi']:+.1%}")


def pnl_summary(data):
    entries = data.get('entries', [])
    if not entries:
        return None
    by_game = {}
    for e in entries:
        g = e['game']
        if g not in by_game:
            by_game[g] = {'spent': 0.0, 'won': 0.0, 'plays': 0, 'wins': 0}
        by_game[g]['spent'] += e['spent']
        by_game[g]['won']   += e['won']
        by_game[g]['plays'] += 1
        if e['won'] > 0:
            by_game[g]['wins'] += 1
    total_spent = sum(e['spent'] for e in entries)
    total_won   = sum(e['won']   for e in entries)
    return {
        'by_game':     by_game,
        'total_spent': total_spent,
        'total_won':   total_won,
        'net':         total_won - total_spent,
        'roi':         (total_won - total_spent) / total_spent if total_spent else 0.0,
        'sessions':    len(entries),
    }


# ── Dashboard ──────────────────────────────────────────────────────────────────

def print_dashboard(win4_draws, pick3_draws, pb_m=None, mm_m=None, schedule=None):
    if schedule is None:
        schedule = load_schedule()
    today     = datetime.now().strftime('%Y-%m-%d %H:%M')
    today_dow = datetime.now().weekday()
    w = 72

    def bar(label):
        print(f"  {label}  " + "─" * (w - len(label) - 4))

    print()
    print("=" * w)
    print(f"  LOTTERY ROI DASHBOARD — {today}".ljust(w - 1) + " ")
    print("=" * w)

    # ── Play schedule status ───────────────────────────────────────────────────
    play_days    = schedule['play_days']
    days_per_week = len(play_days)
    play_today   = today_dow in play_days
    today_name   = DAY_NAMES[today_dow]

    if play_today:
        next_days_str = ', '.join(DAY_NAMES[d] for d in play_days)
        schedule_line = f"PLAY DAY  ({today_name} - schedule: {next_days_str})"
    else:
        upcoming = [(d - today_dow) % 7 for d in play_days]
        next_in  = min(upcoming) if upcoming else 1
        next_day = DAY_NAMES[(today_dow + next_in) % 7]
        play_days_str = ', '.join(DAY_NAMES[d] for d in play_days)
        schedule_line = f"REST DAY  ({today_name} — next play: {next_day} | schedule: {play_days_str})"

    print()
    bar("SCHEDULE")
    print(f"    Today:    {schedule_line}")
    monthly = days_per_week / 7 * 30 * 4
    print(f"    Spend:    ~${monthly:.0f}/month  (Win4 + Pick3, {days_per_week}/7 days)")
    print(f"    Exp loss: ~${monthly * 0.50:.0f}/month  vs ~${4*30*0.50:.0f}/month playing daily")

    # ── Win 4 ──────────────────────────────────────────────────────────────────
    w4t = predict_straight(win4_draws, 4)
    print()
    bar("WIN 4")
    print(f"    Ticket:   STRAIGHT  {w4t}  →  $1 per draw")
    print(f"    Payout:   $5,000 straight  (1 in 10,000 per play)")
    print(f"    EV:       -50%  (fixed — does not change)")
    print(f"    Last:     {win4_draws[0]['date']} {win4_draws[0]['time'].upper()} → {win4_draws[0]['digits']}")
    if not play_today:
        print(f"    ► SKIP TODAY (rest day)")

    # ── Pick 3 ─────────────────────────────────────────────────────────────────
    p3t = predict_straight(pick3_draws, 3)
    print()
    bar("PICK 3  (Daily Numbers)")
    print(f"    Ticket:   STRAIGHT  {p3t}  →  $1 per draw")
    print(f"    Payout:   $500 straight  (1 in 1,000 per play)")
    print(f"    EV:       -50%  (fixed — does not change)")
    print(f"    Last:     {pick3_draws[0]['date']} {pick3_draws[0]['time'].upper()} → {pick3_draws[0]['digits']}")
    if not play_today:
        print(f"    ► SKIP TODAY (rest day)")

    # ── Powerball ──────────────────────────────────────────────────────────────
    print()
    bar("POWERBALL")
    if pb_m is not None:
        pb = jackpot_ev(pb_m, PB_COMBINATIONS, PB_FIXED_EV, 'Powerball')
        markers = {'PLAY': '** PLAY **', 'CONSIDER': '-- CONSIDER --', 'SKIP': 'SKIP'}
        print(f"    Jackpot:  ${pb_m:,.0f}M  →  EV ${pb['ev']:.2f} per $2 ticket  (ROI {pb['roi']:+.1%})")
        print(f"    → {markers[pb['recommendation']]}   {pb['note']}")
        if pb['recommendation'] in ('PLAY', 'CONSIDER'):
            pb_white, pb_special = unpopular_ticket('powerball')
            print(f"    Ticket:   {pb_white}  PB {pb_special}")
            print(f"    (unpopular numbers — reduces jackpot splitting if you win)")
    else:
        pb_thresh = breakeven_jackpot(PB_COMBINATIONS, PB_FIXED_EV, 'Powerball')
        print(f"    Jackpot:  could not auto-fetch — pass with --pb <$M>")
        print(f"    Rule:     PLAY when jackpot > ~${pb_thresh}M  (ROI beats Win 4)")
    print(f"    Bet:      1 ticket ($2) maximum — never stack on this game")

    # ── Mega Millions ──────────────────────────────────────────────────────────
    print()
    bar("MEGA MILLIONS")
    if mm_m is not None:
        mm = jackpot_ev(mm_m, MM_COMBINATIONS, MM_FIXED_EV, 'Mega Millions')
        markers = {'PLAY': '** PLAY **', 'CONSIDER': '-- CONSIDER --', 'SKIP': 'SKIP'}
        print(f"    Jackpot:  ${mm_m:,.0f}M  →  EV ${mm['ev']:.2f} per $2 ticket  (ROI {mm['roi']:+.1%})")
        print(f"    → {markers[mm['recommendation']]}   {mm['note']}")
        if mm['recommendation'] in ('PLAY', 'CONSIDER'):
            mm_white, mm_special = unpopular_ticket('megamillions')
            print(f"    Ticket:   {mm_white}  MB {mm_special}")
            print(f"    (unpopular numbers — reduces jackpot splitting if you win)")
    else:
        mm_thresh = breakeven_jackpot(MM_COMBINATIONS, MM_FIXED_EV, 'Mega Millions')
        print(f"    Jackpot:  could not auto-fetch — pass with --mm <$M>")
        print(f"    Rule:     PLAY when jackpot > ~${mm_thresh}M  (ROI beats Win 4)")
    print(f"    Bet:      1 ticket ($2) maximum — never stack on this game")

    # ── Today's plan ───────────────────────────────────────────────────────────
    jackpot_spend = 0.0
    jackpot_notes = []
    if pb_m:
        pb = jackpot_ev(pb_m, PB_COMBINATIONS, PB_FIXED_EV, 'Powerball')
        if pb['recommendation'] in ('PLAY', 'CONSIDER'):
            jackpot_spend += 2.0
            jackpot_notes.append(f"Powerball ${pb_m:.0f}M ({pb['recommendation']})")
    if mm_m:
        mm = jackpot_ev(mm_m, MM_COMBINATIONS, MM_FIXED_EV, 'Mega Millions')
        if mm['recommendation'] in ('PLAY', 'CONSIDER'):
            jackpot_spend += 2.0
            jackpot_notes.append(f"Mega Millions ${mm_m:.0f}M ({mm['recommendation']})")

    base_spend   = 4.0 if play_today else 0.0
    total_day    = base_spend + jackpot_spend

    print()
    print("=" * w)
    print("  TODAY'S PLAN".ljust(w - 1) + " ")
    print("=" * w)
    if play_today:
        print(f"    Win 4:          $2.00  → straight {w4t}")
        print(f"    Pick 3:         $2.00  → straight {p3t}")
    else:
        print(f"    Win 4:          $0.00  (rest day — skip)")
        print(f"    Pick 3:         $0.00  (rest day — skip)")
    if jackpot_notes:
        for note in jackpot_notes:
            print(f"    {note}: $2.00")
    else:
        print(f"    Powerball/MM:   $0.00  (skip — jackpot too small or unknown)")
    print(f"    ─────────────────────────────")
    print(f"    TOTAL TODAY:    ${total_day:.2f}")
    print(f"    Monthly:        ~${days_per_week/7*30*4 + jackpot_spend:.0f}")
    print(f"    Expected loss:  ~${days_per_week/7*30*4*0.50:.0f}/month  "
          f"(vs ~$60/month playing daily)")

    # ── P&L ────────────────────────────────────────────────────────────────────
    print()
    print("=" * w)
    print("  RUNNING P&L".ljust(w - 1) + " ")
    print("=" * w)
    summary = pnl_summary(load_pnl())
    if not summary:
        print()
        print("  No entries yet. Record each play after the draw:")
        print("  python3 roi_dashboard.py record <game> <spent> <won>")
        print()
        print("  Examples:")
        print("    python3 roi_dashboard.py record win4 2.00 0.00      # no win")
        print("    python3 roi_dashboard.py record pick3 2.00 500.00   # hit straight!")
        print("    python3 roi_dashboard.py record powerball 2.00 4.00 # small win")
    else:
        print()
        print(f"  {'Game':<16}  {'Plays':>5}  {'Wins':>4}  {'Spent':>8}  {'Won':>8}  {'Net':>9}  {'ROI':>8}")
        print(f"  {'─'*62}")
        order = ['win4', 'pick3', 'powerball', 'megamillions']
        for game in order + [g for g in summary['by_game'] if g not in order]:
            if game not in summary['by_game']:
                continue
            s   = summary['by_game'][game]
            net = s['won'] - s['spent']
            roi = net / s['spent'] if s['spent'] else 0
            print(f"  {game:<16}  {s['plays']:>5}  {s['wins']:>4}  "
                  f"${s['spent']:>7.2f}  ${s['won']:>7.2f}  ${net:>+8.2f}  {roi:>+7.1%}")
        print(f"  {'─'*62}")
        net = summary['net']
        roi = summary['roi']
        print(f"  {'TOTAL':<16}  {summary['sessions']:>5}  "
              f"     "
              f"${summary['total_spent']:>7.2f}  ${summary['total_won']:>7.2f}  "
              f"${net:>+8.2f}  {roi:>+7.1%}")
    print()
    print("=" * w)


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    args = sys.argv[1:]

    # record command
    if args and args[0] == 'record':
        if len(args) < 4:
            print("Usage: python3 roi_dashboard.py record <game> <spent> <won>")
            sys.exit(1)
        record_result(args[1], float(args[2]), float(args[3]))
        return

    # --set-schedule command
    if '--set-schedule' in args:
        idx = args.index('--set-schedule')
        if idx + 1 >= len(args):
            print("Usage: --set-schedule <days>  e.g. mon,wed,fri  or  3  or  7")
            sys.exit(1)
        set_schedule(args[idx + 1])
        return

    # parse --pb / --mm overrides
    pb_m = mm_m = None
    i = 0
    while i < len(args):
        if args[i] == '--pb' and i + 1 < len(args):
            pb_m = float(args[i + 1]); i += 2
        elif args[i] == '--mm' and i + 1 < len(args):
            mm_m = float(args[i + 1]); i += 2
        else:
            i += 1

    print("Fetching live data...")
    win4_draws  = fetch_win4(n=100)
    pick3_draws = fetch_pick3(n=100)
    print(f"  Win 4:  {len(win4_draws)} draws  (latest: {win4_draws[0]['date']} {win4_draws[0]['time']})")
    print(f"  Pick 3: {len(pick3_draws)} draws  (latest: {pick3_draws[0]['date']} {pick3_draws[0]['time']})")

    # Auto-fetch jackpots unless manually overridden
    if pb_m is None and mm_m is None:
        print("  Fetching jackpots...")
        pb_auto, mm_auto = fetch_jackpots()
        if pb_m is None and pb_auto is not None:
            pb_m = pb_auto
            print(f"  Powerball:     ${pb_m:,.0f}M  (auto-fetched)")
        if mm_m is None and mm_auto is not None:
            mm_m = mm_auto
            print(f"  Mega Millions: ${mm_m:,.0f}M  (auto-fetched)")
        if pb_m is None:
            print("  Powerball:     could not fetch (use --pb <$M> to override)")
        if mm_m is None:
            print("  Mega Millions: could not fetch (use --mm <$M> to override)")

    schedule = load_schedule()
    print_dashboard(win4_draws, pick3_draws, pb_m=pb_m, mm_m=mm_m, schedule=schedule)


if __name__ == '__main__':
    main()
