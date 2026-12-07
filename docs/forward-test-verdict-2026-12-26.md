# Forward-test verdict sheet: the 2026-12-26 close

First prepared 2026-11-22 (PR #42). **Refreshed 2026-11-30 (t327)** after the
ask-to-ask drift gate (PR #45) merged, so the owner has one current page:
what is decided, what is still open, and the fill numbers as they stand.

Everything below comes from read-only commands run on 2026-11-30 around
02:20 UTC against the live data in the `rhca run` checkout: `rhca shadow`
(replays Coinbase daily closes, no `--backfill`, writes nothing), `rhca status`,
and a read-only pass over `data/audit_log.jsonl` and `data/market_state.json`
(the PR #44 §6 script). No order was placed, approved or previewed, no
RobinHood tool was called, and no tolerance, config or dashboard was touched.

**On 2026-12-27, run one command first:**

```
rhca verdict --as-of 2026-12-26
```

It reads the history `rhca run` already wrote (no price fetch, no order, no
write) and prints on one screen the closes against 90 and 180, paper P&L and
drawdown, how every proposal ended, the closes the loop missed, and one line
per exit criterion saying MET, NOT MET or TOO EARLY. The faithful check comes
from `data/shadow.json` when that file is for the 2026-12-26 close; if not, the
line says NOT JUDGED and `rhca shadow` decides it. Then re-run `rhca shadow` and
update the figures in §2–§5. They
stop at the **2026-11-29 close (close 63 of 90)**, so 27 closes are still to
come. The branch in §5 is settled. The bar checks are not final until close 90.

## 1. What is settled and what is open (2026-11-30)

| Item | Status | Settled by |
|---|---|---|
| Which exit-criteria branch applies | **Settled:** score the bar normally at close 90, no extension (§5) | 14 priced fills, well past the floor of 3 |
| Drift gate: Option A, B or C (PR #44 §5) | **Settled on `main`: Option B.** A buy is measured against the live ask, a sell against the live bid. Tolerance still 0.5% | PR #45, merged 2026-11-27 05:35 UTC by the owner's account |
| `rhca approve` taking superseded or old ids | **Settled on `main`:** it refuses an id superseded for its slot or more than 75 minutes old | PR #45 |
| The owner's written confirmation that ask-to-ask corrects the measure and does not widen the tolerance (PR #44 §5.2, checklist step 3) | **Not on record.** PR #45 has no comment from the owner; the merge itself is the only sign | — |
| **The merged gate running live** | **Open, and the most urgent item.** See §1.1 | — |
| Decision 1: does the bar pass? | Open until close 90 | — |
| Decision 2: does a pass with zero breakout trades count for the breakout? | Open, owner's choice | — |
| Decision 3: start accepting tranches by id, or keep declining | **Open, owner's choice** (§7) | — |
| Decision 4: missing XRP proposals; missed closes | Open. Both got worse since 11-22 (§6) | — |
| PR #45's "not in this PR" list: `rhca approve` with a cached quote past 90 s; no check of the split's book, the daily cap or dashboard declines | Open | — |

### 1.1 The merged gate is not what `rhca run` is running

`rhca run`, its order desk, the dashboard payload and the `rhca` CLI all run
from an editable install of the checkout at
`C:\Projects\robinhood-crypto-agent\robinhood-crypto-agent`. On 2026-11-30 that
checkout's `main` is at `96c6260` (PR #38, 2026-11-03), **18 commits behind
`origin/main`**. Its `execution/gate.py` still compares the live **mark** with
the proposal's ask. The loop process has been up since 2026-11-14 00:47 UTC.

So today, in practice, **Option A is in force**:

- The desk refuses every fresh buy: the three newest proposals read 0.89% to
  1.02% of drift against the mid (§7), over the 0.5% tolerance.
- The dashboard's `drift_pct` comes from the same old `dashboard.py`, so the
  page shows the "price has moved" blocker on those rows.
- The installed `rhca approve` does **not** have #45's stale-id refusal. At
  02:18 UTC, 129 old live ids clear drift against the mid. The checklist's
  warning still holds: do not run `rhca approve` on an old id.

To make #45 live, the owner pulls `origin/main` into that checkout and restarts
`rhca run` (the Scheduled Task "rhca run"). That changes the code on the one
path that sends real orders, so it is the owner's step, not an agent's. Until
then, Decision 3's "start accepting" cannot work, and PR #45's retests
(its steps 3 to 5, checklist "after #45 merges") cannot be run meaningfully.

The exact steps, checks and rollback for that update are in
`docs/update-run-checkout.md`.

## 2. Where the test stands (2026-11-29 close)

| Measure | Value (2026-11-22 sheet → now) |
|---|---|
| Closes counted | 55 → **63** of 90, since the 2026-09-28 close. 59 logged live; `rhca run` missed 2026-11-08 to 11-10 and **2026-11-25** |
| Paper fills | 10 → **16**, all long-term tranches. **14 priced** at a live Robinhood quote, 2 unpriced (the missed 11-08 close) |
| Breakout fills | **0**. The short-term sleeve has never traded |
| Split (paper) | $489.96, **−2.0%**, max drawdown 2.2% |
| Long-term sleeve | $239.96, −4.0%, max drawdown 4.3% |
| Breakout sleeve | $250.00, +0.0%, max drawdown 0.0% |
| Hold benchmark | $314.14, **−37.2%**, max drawdown 39.1% |
| Priced fills, had they been approved | 14 trades, $87.50 in, worth $79.92: **−$7.58 (−8.7%)**. The paper account made −$7.37 on the same trades |

The market is still about 37% down over the test. The split is down 2.0%
because 82% of its paper money is still cash.

### The 16 paper fills

| Close | Coin | Amount | At close | Robinhood spread | Risk |
|---|---|---:|---:|---:|---|
| 2026-10-29 | XRP-USD | $6.25 | 1.2349 | 1.8876% | PASS |
| 2026-11-05 | XRP-USD | $6.25 | 1.2055 | 1.8901% | PASS |
| 2026-11-08 | ETH-USD | $6.25 | 2125.32 | not logged live | not checked |
| 2026-11-08 | SOL-USD | $6.25 | 86.45 | not logged live | not checked |
| 2026-11-12 | BTC-USD | $6.25 | 71369.9 | 1.8783% | PASS |
| 2026-11-12 | XRP-USD | $6.25 | 1.0402 | 1.8981% | PASS |
| 2026-11-15 | ETH-USD | $6.25 | 1834.54 | 1.8797% | PASS |
| 2026-11-15 | SOL-USD | $6.25 | 72.73 | 1.8828% | PASS |
| 2026-11-19 | BTC-USD | $6.25 | 61913.23 | 1.8796% | PASS |
| 2026-11-19 | XRP-USD | $6.25 | 0.9592 | 1.8962% | PASS |
| 2026-11-22 | ETH-USD | $6.25 | 1721.29 | 1.891% | PASS |
| 2026-11-22 | SOL-USD | $6.25 | 70.61 | 1.8773% | PASS |
| 2026-11-26 | BTC-USD | $6.25 | 60495.57 | 1.8446% | PASS |
| 2026-11-26 | XRP-USD | $6.25 | 0.9429 | 1.8468% | PASS |
| 2026-11-29 | ETH-USD | $6.25 | 1654.54 | 1.8936% | PASS |
| 2026-11-29 | SOL-USD | $6.25 | 71.31 | 1.8899% | PASS |

Paper tranches held: BTC 3/10, ETH 4/10, SOL 4/10, XRP 5/10 (16 in all).

## 3. Each coin's distance to its trigger lines (2026-11-29 close)

| Coin | Close | 200-day avg (tranche line) | vs. line | Next tranche allowed | Breakout line | Rise to breakout |
|---|---:|---:|---:|---|---:|---:|
| BTC-USD | 59,938.80 | 71,606.24 | **−16.3%** (under) | 2026-12-03 | 77,062.90 | +28.6% |
| ETH-USD | 1,654.54 | 2,100.04 | **−21.2%** (under) | 2026-12-06 | 2,335.45 | +41.2% |
| SOL-USD | 71.31 | 87.5411 | **−18.5%** (under) | 2026-12-06 | 98.7525 | +38.5% |
| XRP-USD | 0.9385 | 1.2215 | **−23.2%** (under) | 2026-12-03 | 1.2927 | +37.7% |

- **Tranche line:** every coin is under it, so only the 7-day spacing limits
  the tranches. To stop them a coin would have to rise 19–30% (BTC +19.5%,
  ETH +26.9%, SOL +22.8%, XRP +30.2%).
- **Breakout line:** every coin needs a 29–41% rise. A breakout fill before
  2026-12-26 is very unlikely.
- **Stop line:** none. The breakout sleeve holds nothing.

If every coin stays under its line and `rhca run` records every close, the
spacing allows 4 more tranches each for BTC and XRP (12-03, 12-10, 12-17,
12-24) and 3 each for ETH and SOL (12-06, 12-13, 12-20) by the 2026-12-26
close. That gives BTC 7/10, ETH 7/10, SOL 7/10 and XRP 9/10: at most 30 paper
fills, 28 of them priced. This is a ceiling, not a forecast.

## 4. Closes counted

- **63 of 90** at the 2026-11-29 close. Close 90 is **2026-12-26**, and
  `rhca shadow` reads it from **2026-12-27**.
- Close 180 (the single extension) is **2027-03-26**.
  `docs/forward-test-exit-criteria.md` prints this as "≈ 2026-03-26", a typo
  for 2027.
- `rhca run` has now missed 4 closes: 2026-11-08 to 11-10 and 2026-11-25.
  `rhca shadow` replays them; use its count (63), not `rhca report`'s.

## 5. Which exit-criteria branch applies

| Branch | Condition | Applies? |
|---|---|---|
| Inconclusive at 90 closes | fewer than 3 priced fills by close 90 | **No.** 14 priced fills |
| Closed no-trigger at 180 closes | still fewer than 3 priced fills by close 180 | **No.** It can no longer happen |
| **Score the bar ("pass" possible)** | **3 or more priced fills** | **Yes.** The third landed on the 2026-11-12 close |

The three bar checks as they stand (all provisional until close 90):

| # | Check | 2026-11-22 sheet (close 55) | Now (close 63) | Status |
|---|---|---|---|---|
| 1 | Faithful: every logged day matches the replay | 52 of 52 | **59 of 59** | pass so far |
| 2 | Costs: median Robinhood spread at fill ≤ 1.9% | 1.89% over 8 fills | **1.885% over 14 fills** (range 1.845% to 1.898%) | pass so far, **only 0.015 points under the limit** |
| 3 | In range: breakout sleeve return ≥ −5.7%, max drawdown ≤ 10.1% | +0.0%, 0.0% | **+0.0%, 0.0%** | pass, **but vacuous**: the breakout has never traded |

Two caveats the verdict still carries:

1. **The costs check is still close to failing.** The two 11-26 fills (1.845%,
   1.847%) widened the margin a little, from 0.01 to 0.015 points. Up to 14
   more priced fills can land before close 90, and every spread except those
   two has been between 1.877% and 1.898%.
2. **The in-range check still measures nothing.** All 14 priced fills are
   long-term tranches. A pass is valid as the criteria are written, but it says
   nothing about the breakout half.

## 6. What else the log shows (context for the decisions)

- **The live account has still bought nothing.** The audit log holds **1,148**
  live proposals (2026-11-12 02:49 to 2026-11-30 02:00 UTC): BTC 368, ETH 390,
  SOL 390. All long-term buys, all passing risk, all `proposed`. No accept, no
  order, no fill. `rhca status` shows both live sleeves at $250.00 cash.
- **The owner has declined 8 proposals on the dashboard:** one on 2026-10-07,
  three on 2026-11-24, one on 2026-11-25, and three on 2026-11-30 01:53–01:54
  UTC (BTC `56a967dca855`, ETH `02313a0657f6`, SOL `ec739afd742c`, the 01:00
  UTC proposals). The log does not say why.
- **XRP still has no live proposal**, though the paper account has now bought
  5 XRP tranches. The cause is still unknown (Decision 4).
- **The loop is up** (`rhca status`: running, kill switch released,
  `propose_only`, 2 errors this run, the last a Robinhood quotes HTTP 502).
  It missed another close on 2026-11-25 (Decision 4).

## 7. Decisions for 2026-12-27, and what each answer changes

Re-run `rhca shadow` first. Then:

**Decision 1: Does the bar pass?**
- *All three checks pass:* the forward test is **passed** under the criteria as
  written. It stops being a pending signal. Nothing changes in the live
  account, and no order follows from it.
- *Any check fails* (most likely the costs median over 1.9%): per
  `docs/roadmap.md` step 1, **stop approving the split's proposals** until the
  reason is found. Decision 3 is then "keep declining".

**Decision 2: Does a pass with zero breakout trades count for the breakout?**
- *Yes, take the pass as a whole:* the split is treated as proven on paper.
- *No, pass the long-term half only:* keep the in-range check open until the
  breakout has 3 priced fills, or until close 180 (2027-03-26). `rhca run`
  keeps recording either way. (Editing `config/shadow.yaml` would restart the
  test. Don't.)

**Decision 3: What to do with the live long-term proposals. The owner's
choice; this sheet does not make it.**

The precondition first: until the `rhca run` checkout is on `origin/main` and
the loop restarted (§1.1), the old gate refuses every fresh buy, so "start
accepting" buys nothing. The rest of this section assumes the merged gate is
live.

*The resting-order effect.* An accepted buy is sent as a `gtc` limit at the
proposal's ask, never re-priced (CLAUDE.md). Under the merged gate it passes if
the live ask is within 0.5% of that price either way:

- **Ask unchanged or lower:** the limit is at or above the ask, so it fills at
  once.
- **Ask higher, by up to 0.5%:** the gate passes it, but the limit sits below
  the current ask. Half of a ~1.9% spread is about 0.94%, so a limit at most
  0.5% under the ask is still above the mid: it rests inside the spread as an
  open `gtc` order until the ask comes down to it, or until it is cancelled in
  the Robinhood app (the desk has no cancel). While it rests, its $6.25 stays
  out of the sleeve's cash and the loop does not propose that slot again.
- **Ask higher by more than 0.5%:** refused, "price has moved". Wait for the
  next hourly proposal.

*Today's numbers* (newest proposals, logged 2026-11-30 02:00 UTC, against the
02:18 UTC quote; spreads now 1.873% to 1.892%):

| Proposal | Coin | Limit (proposal's ask) | Ask now | Ask moved | Merged gate (ask-to-ask) | Gate running today (vs mid) | Under the merged gate |
|---|---|---:|---:|---:|---|---|---|
| `588a81761b0d` | BTC | 60,396.17 | 60,420.49 | **+0.040%** | passes (0.040%) | refused (0.888%) | **rests**, $24.32 under the ask |
| `d0eb2048ade4` | ETH | 1,667.4386 | 1,666.0767 | −0.082% | passes (0.082%) | refused (1.015%) | fills at once |
| `49a37b87e2a3` | SOL | 71.8796 | 71.8190 | −0.084% | passes (0.084%) | refused (1.019%) | fills at once |
| none | XRP | — | 0.94190 | — | — | — | no live proposal exists |

These move with every quote; PR #44 §6 re-runs them.

*The options:*

- **A. Start accepting tranches by id, and let a risen-ask buy rest.** The
  live account begins to track the paper one at $6.25 a tranche. Some accepts
  will sit open for hours or days; each one that never fills has to be
  cancelled by hand in the Robinhood app.
- **B. Start accepting, but only when the row's ask is at or below the
  proposal's price.** Each accept fills at once. It costs nothing in code but
  relies on the owner checking the live ask before each accept; the
  dashboard's components do not show the live ask beside the proposal's price
  today.
- **C. Keep declining or ignoring them.** The live account stays all cash, the
  live-vs-paper gap widens (16 paper tranches, 0 live), and the "once it
  trades" evidence in `docs/autonomy.md` never starts.
- **D. Re-quote at approval** (PR #44 Option C): always fills, but sends an
  order other than the one approved, which breaks CLAUDE.md's "send that
  payload verbatim" and "never re-price it to chase a fill". It is a code
  change and a rule change, both the owner's to start.

**Decision 4: Fix the gaps the test exposed?** (Each its own task; none changes
the verdict.)
- Find out why the live loop proposes no XRP tranche.
- Harden against missed closes (now 4: 11-08 to 11-10, 11-25). Missed closes
  leave paper fills unpriced and out of the costs check.

**Not on the table:** promoting to unattended (`auto`) execution. A pass is one
input to `docs/autonomy.md`'s promotion criteria; the others are still unmet.

`docs/verdict-day-checklist-2026-12-26.md` (PR #46) still gives the order of
steps for the day. Its §1 table, written 2026-11-27 before #44 and #45 merged,
is history now: both are on `main`.
