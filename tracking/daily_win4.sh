#!/bin/bash
#
# DAILY WIN 4 WORKFLOW
# ====================
# One-stop script for the daily lottery routine.
# Always operates relative to the project root (one level above tracking/).
#
# Usage:
#   ./tracking/daily_win4.sh predict
#   ./tracking/daily_win4.sh record <draw_num> <date> <time> <n1> <n2> <n3> <n4>
#   ./tracking/daily_win4.sh status
#   ./tracking/daily_win4.sh compare
#

set -eu

SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
PROJECT_ROOT="$( cd "$SCRIPT_DIR/.." && pwd )"
cd "$PROJECT_ROOT"

V7=predictors/v7.0_pure_recency.py
V9=predictors/v9.0_frequency_gap.py
TRACK=tracking/dual_track.py

COMMAND="${1:-}"

case "$COMMAND" in
    predict)
        echo "=========================================="
        echo "  GENERATING PREDICTIONS FOR TODAY"
        echo "=========================================="
        echo ""

        echo "PRIMARY METHOD (v7.0 Pure Recency)"
        echo "   >>> BET \$48 ON THESE TICKETS <<<"
        echo "=========================================="
        python3 "$V7" | grep -A 20 "TOP 4 RECOMMENDATIONS"
        echo ""

        echo "PAPER TRADE (v9.0 Frequency-Gap)"
        echo "   >>> TRACK ONLY - DO NOT BET <<<"
        echo "=========================================="
        python3 "$V9" | grep -A 20 "TOP 4 RECOMMENDATIONS"
        echo ""

        echo "Predictions saved."
        echo "   Primary (v7.0): data/my_tickets_win4_v7.0.json"
        echo "   Paper (v9.0):   data/my_tickets_win4_v9.0.json"
        echo ""
        ;;

    record)
        shift  # Remove 'record' from args

        if [ $# -ne 7 ]; then
            echo "Usage: ./tracking/daily_win4.sh record <draw_num> <date> <time> <n1> <n2> <n3> <n4>"
            echo "Example: ./tracking/daily_win4.sh record 18 2026-04-18 Midday 3 5 7 9"
            exit 1
        fi

        echo "=========================================="
        echo "  RECORDING DRAW RESULTS"
        echo "=========================================="

        DRAW_NUM=$1
        DATE=$2
        TIME=$3
        N1=$4
        N2=$5
        N3=$6
        N4=$7

        TEMP_FILE=$(mktemp)
        echo "date,game_type,n1,n2,n3,n4,draw_time,n5,bonus_ball" > "$TEMP_FILE"
        echo "$DATE,win4,$N1,$N2,$N3,$N4,${TIME,,},," >> "$TEMP_FILE"
        tail -n +2 data/past_draws.csv >> "$TEMP_FILE"
        mv "$TEMP_FILE" data/past_draws.csv

        echo "Updated data/past_draws.csv"

        python3 "$TRACK" record "$@"

        echo ""
        echo "Generating predictions for next draw..."
        python3 "$V7" > /dev/null
        python3 "$V9" > /dev/null
        echo "Predictions ready for next draw"
        echo ""

        python3 "$TRACK" status
        ;;

    status)
        python3 "$TRACK" status
        ;;

    compare)
        python3 "$TRACK" compare
        ;;

    *)
        echo "DAILY WIN 4 WORKFLOW"
        echo "===================="
        echo ""
        echo "Commands:"
        echo "  predict  - Generate today's predictions (both methods)"
        echo "  record   - Record draw results and update tracking"
        echo "  status   - Check performance and switch criteria"
        echo "  compare  - View draw-by-draw comparison"
        echo ""
        echo "Examples:"
        echo "  ./tracking/daily_win4.sh predict"
        echo "  ./tracking/daily_win4.sh record 18 2026-04-18 Midday 3 5 7 9"
        echo "  ./tracking/daily_win4.sh status"
        exit 1
        ;;
esac
