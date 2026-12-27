# I Tried to Beat the NY Win 4 Lottery. Here Is What Actually Happened.

**Author:** Romario Gustave  
**Period:** February to December 2026 (about 11 months, 642 draws)  
**Game:** New York State Win 4 (Pick 4), two draws per day

---

## The Short Version

I built two lottery predictors and tested them on 642 NY Win 4 draws in a row. The first, v7.0, looks at which digits came up most in the last 10 draws. The second, v9.0, looks back 50 to 100 draws and gives a bonus to digits that seem "overdue." I put both up against a random number picker.

Each one played 2,568 tickets. None of them hit a single straight win. The box wins looked like plain luck: 1.2% for v7.0, 0.6% for random, and 0.5% for v9.0.

One number did make my models look better than random. It turned out to come from the way I built the tickets, and I explain it in [Chapter 6](#chapter-6-the-number-that-almost-fooled-me). Before that, four bugs had made the project look like it was working. Those are in [Chapter 7](#chapter-7-the-four-bugs-that-lied-to-me).

---

## Chapter 1: The Question

Win 4 is a simple game. Twice a day, New York draws four digits, each from 0 to 9, using a certified random number generator audited by the New York State Gaming Commission. Every draw is independent of the last one, so in theory a predictor that only looks at past draws should end up doing no better than random.

But lottery "systems" are everywhere. Hot digits, overdue digits, positional heat maps. Many of the "AI lottery predictor" tools online are a frequency count wrapped in a confident UI.

I already knew what the theory said. I wanted to see it in real data: with a long, fair test and a clean baseline, how close to zero is the edge of the two most common systems?

Here is what came out of it:

1. An audit script, `honest_audit.py`, that fetches live data, replays every prediction in order, and compares it against a seeded random baseline.
2. Clean versions of the two classic systems, v7.0 (recency) and v9.0 (frequency and overdue).
3. A write-up of the four bugs that fooled me along the way.
4. A set of charts from `plot_progress.py` that show the numbers settling down as more draws come in.

---

## Chapter 2: Two Old Mistakes

Most lottery systems come from one of two beliefs, and I ended up coding both of them:

- **The hot-hand fallacy.** A digit has been showing up a lot, so it will show up again. That is v7.0.
- **The gambler's fallacy.** A digit has not shown up in a while, so it must be due. That is the overdue bonus in v9.0.

They sound like opposites, but they are the same mistake. Both treat independent draws as if they had a memory. Classic research (Tversky & Kahneman, 1971; Gilovich, Vallone & Tversky, 1985) shows these biases stick around even in people with training. I was not trying to add new theory. I wanted to measure what each belief gets you in a real game over 642 draws.

These two were not my first attempts. Versions `v4.5` through `v6.5` piled on Random Forests, Bayesian updates, digit-sum filters, and an MLP trained from scratch. None of them did meaningfully better than v7.0, so I kept v7.0 and v9.0 for the final matchup. The old files are still in the repo, and `APPROACH_HISTORY.md` covers what each one tried.

---

## Chapter 3: Getting the Data

The draws come from NY State Open Data, dataset `hj4u-8nyt`. The older CSV download was deprecated on `2026-12-07` and now returns HTTP 410, so the audit script goes straight to the JSON endpoint:

```
https://data.ny.gov/resource/hj4u-8nyt.json
```

I split the data in two:

- **The past.** `data/past_draws.csv` holds 22,247 Win 4 draws from 1981-07-21 through 2026-01-31. The predictors only use it as their starting history.
- **The test.** 642 draws from 2026-02-01 through 2026-12-19, about two a day for 321 days, fetched live. Each one gives four real digits to check against.

---

## Chapter 4: Setting Up a Fair Fight

### The players

**v7.0, the hot-digit player.** For each digit `d` from 0 to 9, it scores how often that digit appeared in the last 10 draws, both overall and by position:

`s(d) = 0.7 · f_overall(d) + 0.3 · f_positional(d)`

It ranks the digits by score, keeps the top 7, and slides a window of 4 across that list to make 4 tickets. The same history always gives the same tickets.

**v9.0, the overdue player.** It looks at the last 50 to 100 draws and scores digits by position. It also tracks how long each digit has been missing compared to its average gap. If a digit has been gone longer than `1.5 × avg_gap`, it counts as overdue and gets a flat `+0.3` bonus. Tickets are made the same way as v7.0.

**Random, the control.** Four tickets of four random digits, seeded by the draw index (`seed = n · 7`) so anyone can get the same results.

### Keeping score

For each draw `a` and each ticket `t`, I tracked four things:

- **Digit-set match:** how many distinct digits the ticket shares with the draw, `|set(a) ∩ set(t)|`, averaged over the four tickets.
- **Best exact-position match:** the most digits any one ticket had in the right spot, `max_t Σᵢ 𝟙[aᵢ = tᵢ]`.
- **Box win:** at least one ticket has the right digits in any order, `sort(t) = sort(a)`.
- **Straight win:** at least one ticket matches the draw exactly, `t = a`.

Only the last two pay real money. The first two are useful to look at, but you can't cash them in.

### The one rule: no peeking

Draws are played in the order they happened. To predict draw `n`, a model only sees the history file plus draws `1` through `n-1`. Then I check the answer, add it to the history, and move on to draw `n+1`. No model ever sees the future.

---

## Chapter 5: The Setup at a Glance

| Parameter | Value |
|---|---|
| Start date | 2026-02-01 |
| End date | 2026-12-19 |
| Draws evaluated | 642 |
| Tickets per draw | 4 (per model) |
| Total tickets | 2,568 per model |
| Random seed | `seed(42)`, per-draw `n · 7` |
| Baseline history | 22,247 Win 4 draws before 2026-02-01 |
| Hardware | Any; about 20 seconds on a laptop CPU |

---

## Chapter 6: The Number That Almost Fooled Me

Here is the whole result on one page:

![Summary dashboard](charts/summary_dashboard.png)

And the totals over all 642 draws:

| Metric | v7.0 | v9.0 | Random |
|---|---:|---:|---:|
| Avg digit-set matches (0 to 4) | 1.382 | 1.363 | 1.201 |
| Avg best exact-position matches | 1.078 | 1.061 | 1.025 |
| Box win rate (any of 4 tickets) | 1.2% | 0.5% | 0.6% |
| Straight win rate | 0.0% | 0.0% | 0.0% |

**Figure 1: The averages settle down.** As the draws add up, all three lines flatten out well before draw 642. v7.0 lands near 1.38, v9.0 near 1.36, and random near 1.20.

![Cumulative digit-set matches](charts/cumulative_matches.png)

**Figure 2: The 50-draw rolling average.** This shows the ups and downs along the way. Chance alone predicts about 1.38 for tickets with four different digits and about 1.18 for fully random ones. Over the full run, v7.0 averaged 1.38, v9.0 averaged 1.36, and random averaged 1.20, so all three ended up about where luck would put them.

![Rolling digit-set matches](charts/rolling_matches.png)

**Figure 3: Box wins over time.** v7.0 got 8, v9.0 got 3, and random got 4. All three fall inside the 95% confidence range for a box-win rate of about 0.8% per draw.

![Cumulative box wins](charts/cumulative_box_wins.png)

**Figure 4: Everything side by side.** The straight-win bars sit at zero. On box wins, v7.0 is a little above random and v9.0 is a little below, which is normal noise for this many draws.

![Final comparison](charts/final_comparison.png)

**Figure 5: v7.0 against v9.0, draw by draw.** The two models agree most of the time, which makes sense because both are reading the same recent frequencies.

![v7 vs v9 per-draw scatter](charts/draw_scatter.png)

### So why did my models beat random on digit matches?

Look at the first row of that table again: 1.38 against 1.20. That gap of about 0.18 looks like skill. It isn't.

My models always make tickets with four different digits, because of how the sliding window works. The random player can repeat digits, and about 48% of its tickets do. A ticket with more distinct digits will overlap with the draw more often, whether or not it knows anything. If the random player also had to use four different digits, its expected score would be about 1.38, and the gap would basically disappear.

Straight wins are not affected by this, since every exact ticket has the same 1 in 10,000 chance. Box wins are affected a little, because four different digits can be arranged in more ways. By chance alone, my models should hit a box win on about 0.96% of draws, against about 0.70% for the random player. Over 642 draws that is about 6 wins for each model and 4 or 5 for random. The actual counts were 8, 3, and 4, which is still what luck looks like.

---

## Chapter 7: The Four Bugs That Lied to Me

Earlier in the project, it looked like I had an edge. I didn't. I'm writing these down because this is exactly how someone convinces themselves a lottery system works.

1. **The "65.5% win rate."** My tracking once logged that number, and it had nothing to do with winning the lottery. It measured how often v7.0 matched more digits than v9.0 on the same draw. The real straight-win rate was 0.0%.

2. **Counting the same draws over and over.** `walkforward_update.py` kept adding results to `data/dual_tracking.json` without checking for duplicates. After 7 runs, 33 real draws had turned into 181 entries. That is 5.5 times more data than I really had, and it made the stats look much stronger than they were.

3. **Old data nobody was updating.** `data/past_draws.csv` stopped updating at 2026-04-28 while the live scripts kept pulling from the API. The gap between the two kept growing.

4. **Training on the future.** An early backtest set its training cutoff *after* some of the test dates, so the model was learning from the future to predict the past. This is a textbook data leak, and it is a common reason backtests look too good in any ML project.

I left bugs 2 and 3 in the repo (`backtests/walkforward_update.py` and the stale `past_draws.csv`) so you can see how they happened. Bugs 1 and 4 are fixed in `honest_audit.py`.

---

## Chapter 8: What I Took Away From It

**A better model would not have helped.** Win 4 uses a certified, independently audited random number generator, and regulators require that no exploitable pattern exists. More data or a bigger model does not change that. A model can only find patterns that are there, and if the draws are independent, there is nothing to find.

**The testing habits carry over.** Replaying data in order, comparing against a seeded baseline, checking for leaks, and being clear about what each metric means all matter in places where a real signal does exist, like financial backtesting, anomaly detection, and sports modeling. The lottery is a good place to practice because when you fool yourself, it is obvious.

---

## Chapter 9: How It Ends

From February to December 2026, across 642 draws, my two predictors played 5,136 tickets and got zero straight wins. Their box wins matched what luck would give you. The one number that looked like an edge came from how the tickets were built.

I did not beat the lottery, which is what the theory said would happen. What I got out of it was learning how to measure something honestly, even when the answer is no.

---

## Try It Yourself

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
```

---

## Data & References

- NY State Open Data, *Lottery Winning Numbers: Win 4*, dataset `hj4u-8nyt`. SODA JSON endpoint: <https://data.ny.gov/resource/hj4u-8nyt.json>.

---

## License

This project is released under the MIT License. See [LICENSE](LICENSE) for the full text.
