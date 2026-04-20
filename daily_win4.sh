#!/bin/bash
#
# DAILY WIN 4 WORKFLOW
# ====================
# One-stop script for your daily lottery routine
#
# Usage:
#   ./daily_win4.sh predict        - Generate today's predictions (both methods)
#   ./daily_win4.sh record <args>  - Record results and update tracking
#   ./daily_win4.sh status         - Check performance and switch criteria
#

COMMAND="$1"

case "$COMMAND" in
    predict)
        echo "=========================================="
        echo "  GENERATING PREDICTIONS FOR TODAY"
        echo "=========================================="
        echo ""

        # Generate v7.0 (Primary - BET ON THIS)
        echo "🎯 PRIMARY METHOD (v7.0 Pure Recency)"
        echo "   >>> BET $48 ON THESE TICKETS <<<"
        echo "=========================================="
        python3 generate_win4_v7.0_pure_recency.py | grep -A 20 "TOP 4 RECOMMENDATIONS"
        echo ""

        # Generate v9.0 (Paper Trade - TRACK ONLY)
        echo "📊 PAPER TRADE (v9.0 Frequency-Gap)"
        echo "   >>> TRACK ONLY - DO NOT BET <<<"
        echo "=========================================="
        python3 generate_win4_v9.0_frequency_gap.py | grep -A 20 "TOP 4 RECOMMENDATIONS"
        echo ""

        echo "✅ Predictions saved!"
        echo "   Primary (v7.0): data/my_tickets_win4_v7.0.json"
        echo "   Paper (v9.0):   data/my_tickets_win4_v9.0.json"
        echo ""
        ;;

    record)
        shift  # Remove 'record' from args

        if [ $# -ne 7 ]; then
            echo "Usage: ./daily_win4.sh record <draw_num> <date> <time> <n1> <n2> <n3> <n4>"
            echo "Example: ./daily_win4.sh record 18 2026-04-18 Midday 3 5 7 9"
            exit 1
        fi

        echo "=========================================="
        echo "  RECORDING DRAW RESULTS"
        echo "=========================================="

        # Update data CSV
        DRAW_NUM=$1
        DATE=$2
        TIME=$3
        N1=$4
        N2=$5
        N3=$6
        N4=$7

        # Add to past_draws.csv
        TEMP_FILE=$(mktemp)
        echo "date,game_type,n1,n2,n3,n4,draw_time,n5,bonus_ball" > "$TEMP_FILE"
        echo "$DATE,win4,$N1,$N2,$N3,$N4,${TIME,,},," >> "$TEMP_FILE"
        tail -n +2 data/past_draws.csv >> "$TEMP_FILE"
        mv "$TEMP_FILE" data/past_draws.csv

        echo "✅ Updated data/past_draws.csv"

        # Record in dual tracking
        python3 dual_track_predictions.py record "$@"

        # Generate next predictions
        echo ""
        echo "Generating predictions for next draw..."
        python3 generate_win4_v7.0_pure_recency.py > /dev/null
        python3 generate_win4_v9.0_frequency_gap.py > /dev/null
        echo "✅ Predictions ready for next draw"
        echo ""

        # Show status
        python3 dual_track_predictions.py status
        ;;

    status)
        python3 dual_track_predictions.py status
        ;;

    compare)
        python3 dual_track_predictions.py compare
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
        echo "  ./daily_win4.sh predict"
        echo "  ./daily_win4.sh record 18 2026-04-18 Midday 3 5 7 9"
        echo "  ./daily_win4.sh status"
        exit 1
        ;;
esac
