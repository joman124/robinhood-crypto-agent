# Forward-test verdict sheet: the 2026-12-26 close

First prepared 2026-11-22 (PR #42), refreshed 2026-11-30 (t327, PR #47).
**Refreshed again 2026-12-09 (t430)** now that `rhca verdict` (PR #50), the
`rhca status` staleness line (PR #49) and `rhca approve`'s desk checks (PR #51)
are on `main`. The figures stop at the **2026-12-08 close: close 72 of 90**,
18 still to come. The owner's decisions due 2026-12-27 are the table in §7.

> **The live checkout is still behind `origin/main`.** On 2026-12-09 at
> 19:21 UTC the `rhca run` checkout
> (`C:\Projects\robinhood-crypto-agent\robinhood-crypto-agent`) was at
> `96c6260` (PR #38, 2026-11-03), **31 commits behind `origin/main`**. Its
> installed drift gate still compares the proposal's ask with the live mid, and
> the loop process has run since 2026-11-14 00:47 UTC. None of PRs #45, #49,
> #50 or #51 is live yet. The pull and restart steps are in
> `docs/update-run-checkout.md` (refreshed by PR #52). They are the owner's
> steps: they change the code on the one path that sends real orders.

No order was placed, approved or previewed for this sheet, no RobinHood tool
was called, and nothing in the live checkout was pulled, restarted or edited.

## 0. How to reproduce every number here

The installed `rhca` in the live checkout has no `verdict` command yet (it
predates PR #50). So both commands were run with `origin/main`'s code from a
scratch worktree, against the live checkout's config and data, with the live
checkout's own Python. Neither writes anything: `verdict` reads the audit log
only, and `shadow` without `--backfill` writes nothing (checked: the
`data/shadow.json` timestamp was unchanged after the run).

From a worktree of `origin/main` at `d585d0b` or later, in Git Bash:

```
LIVE=/c/Projects/robinhood-crypto-agent/robinhood-crypto-agent
PYTHONPATH=$PWD/src $LIVE/.venv/Scripts/python.exe -m robinhood_crypto_agent.cli \
  --config-dir $LIVE/config --data-dir $LIVE/data verdict --as-of 2026-12-08
PYTHONPATH=$PWD/src $LIVE/.venv/Scripts/python.exe -m robinhood_crypto_agent.cli \
  --config-dir $LIVE/config --data-dir $LIVE/data shadow
```

Once the owner has pulled `main` into the live checkout, the same two commands
are just `rhca verdict --as-of 2026-12-08` and `rhca shadow`.

- `rhca verdict --as-of 2026-12-08` reproduces §2 and §5 exactly on any later
  day.
- `rhca shadow` always reports through the latest close. Run on 2026-12-09 it
  ends at the 2026-12-08 close. Run on a later day its totals move on, but the
  rows for closes up to 12-08 stay the same.
- The live-proposal and decline counts in §6 come from the audit log:

```
$LIVE/.venv/Scripts/python.exe -c "
import json,sys,collections as C
p=C.Counter();d=0
for l in open(sys.argv[1],encoding='utf-8'):
  r=json.loads(l)
  if r.get('kind')=='proposal' and r.get('mode')=='live': p[(r['symbol'],r['status'])]+=1
  if r.get('kind')=='note' and (r.get('decision') or {}).get('decision')=='decline': d+=1
print(p,'declines',d)" $LIVE/data/audit_log.jsonl
```

  The loop logs three proposals an hour, so this count grows. Run at
  2026-12-09 19:2x UTC it read BTC 601, ETH 623, SOL 623, all `proposed`, and
  14 declines. The as-of-close count is `rhca verdict`'s "proposals" line.

- Live checkout state: `git -C $LIVE fetch` then
  `git -C $LIVE rev-list --count HEAD..origin/main`. The loop's start time is
  `started_at` in `data/heartbeat.json`.

**Which fill count to trust.** `rhca verdict` reads the audit log only, so it
sees fills on the closes `rhca run` logged live (18). `rhca shadow` also
replays the 4 missed closes from Coinbase and finds 2 more fills there (20).
Take the **fill count from `rhca shadow` (20)** and the **priced fills from the
log (18)**. The two unpriced fills are the 2026-11-08 ETH and SOL tranches.

## 1. What is settled and what is open (2026-12-09)

| Item | Status |
|---|---|
| Which exit-criteria branch applies | **Settled:** score the bar normally at close 90 (§5). 18 priced fills, floor is 3 |
| Drift gate measure (Option B, ask-to-ask, tolerance still 0.5%) | **Settled on `main`** (PR #45). **Not live** |
| `rhca approve` refusing stale ids and what the desk would refuse | **Settled on `main`** (PRs #45, #51). **Not live** |
| `rhca status` showing how far the checkout is behind | **On `main`** (PR #49). **Not live** |
| `rhca verdict` | **On `main`** (PR #50). Not installed in the live checkout |
| **Pulling `main` into the live checkout and restarting the loop** | **Open: the owner's step**, `docs/update-run-checkout.md` |
| Decision 1: does the bar pass? | Open until close 90. The costs check can no longer fail (§5) |
| Decision 2: does a pass with zero breakout trades count for the breakout? | **Decided 2026-12-13 by the owner: yes, count both halves** (§7.1) |
| Decision 3: start accepting live tranches by id, or keep declining | **Decided 2026-12-13 by the owner: start accepting by id**, if Decision 1 passes (§7.1). The pull is done (2026-12-12) |

## 2. Where the test stands (2026-12-08 close)

| Measure | 2026-11-30 sheet (close 63) → now (close 72) |
|---|---|
| Closes counted | 63 → **72** of 90, since the 2026-09-28 close. **68 logged live.** Missed: 2026-11-08 to 11-10 and 2026-11-25. None missed since |
| Paper fills (`rhca shadow`) | 16 → **20**, all long-term tranches |
| Priced fills (audit log) | 14 → **18**. The 2 unpriced are the 2026-11-08 ETH and SOL fills |
| Breakout fills | **0**. The short-term sleeve has never traded |
| Split (paper) | $489.96 (−2.0%) → **$473.42, −5.3% (−$26.58 on $500)** |
| Split max drawdown | 2.2% → **6.5%** |
| Long-term sleeve | $239.96 (−4.0%) → **$223.42, −10.6%**, max drawdown 12.9% |
| Breakout sleeve | **$250.00, +0.0%**, max drawdown 0.0% |
| Hold benchmark | $314.14 (−37.2%) → **$260.89, −47.8%**, max drawdown 51.6% |
| Median Robinhood spread at fill | 1.885% over 14 → **1.889% over 18** (range 1.845% to 1.903%) |
| Priced fills, had they been approved | **18 trades, $112.50 in, worth $89.88: −$22.62 (−20.1%)**. The paper account made −$22.43 on the same trades |

The market fell another 17% against hold since the last sheet. The split is
down 5.3% because 79% of its paper money is still cash (21% in coins).

### The 20 paper fills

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
| 2026-11-29 | ETH-USD | $6.25 | 1654.5 | 1.8936% | PASS |
| 2026-11-29 | SOL-USD | $6.25 | 71.31 | 1.8899% | PASS |
| **2026-12-03** | **BTC-USD** | $6.25 | 52752.73 | 1.8899% | PASS |
| **2026-12-03** | **XRP-USD** | $6.25 | 0.8494 | **1.9033%** | PASS |
| **2026-12-06** | **ETH-USD** | $6.25 | 1430.81 | 1.8911% | PASS |
| **2026-12-06** | **SOL-USD** | $6.25 | 61.15 | 1.8746% | PASS |

New since the last sheet in bold. The 12-03 XRP fill is the first above 1.9%.
Paper tranches held: **BTC 4/10, ETH 5/10, SOL 5/10, XRP 6/10** (20 in all).

## 3. Each coin's distance to its trigger lines (2026-12-08 close)

| Coin | Close | 200-day avg (tranche line) | vs. line | Next tranche allowed | Breakout line | Rise to breakout |
|---|---:|---:|---:|---|---:|---:|
| BTC-USD | 47,283.62 | 70,387.64 | **−32.8%** | 2026-12-10 | 74,571.44 | +57.7% |
| ETH-USD | 1,428.19 | 2,071.28 | **−31.0%** | 2026-12-13 | 2,250.23 | +57.6% |
| SOL-USD | 59.66 | 86.5302 | **−31.1%** | 2026-12-13 | 95.4573 | +60.0% |
| XRP-USD | 0.7884 | 1.1961 | **−34.1%** | 2026-12-10 | 1.2384 | +57.1% |

- **Tranche line:** every coin is under it, so only the 7-day spacing limits
  the tranches. To stop them a coin would have to rise 45–52%.
- **Breakout line:** every coin needs a 57–60% rise. A breakout fill before
  2026-12-26 is very unlikely.
- **Stop line:** none. The breakout sleeve holds nothing.

**Ceiling by close 90.** If every coin stays under its line and `rhca run`
records every close, the spacing allows 3 more tranches each for BTC and XRP
(12-10, 12-17, 12-24) and 2 each for ETH and SOL (12-13, 12-20). That gives
BTC 7/10, ETH 7/10, SOL 7/10 and XRP 9/10: **at most 30 paper fills, 28 of
them priced.** A ceiling, not a forecast.

## 4. Closes counted

- **72 of 90** at the 2026-12-08 close. Close 90 is **2026-12-26**, and
  `rhca shadow` and `rhca verdict` read it from **2026-12-27**.
- Close 180 (the single extension) is **2027-03-26**.
- `rhca run` has missed 4 closes in all (2026-11-08 to 11-10, 2026-11-25), and
  none since. `rhca verdict` counts closes by date, so its count (72) matches
  `rhca shadow`'s.

## 5. Which exit-criteria branch applies, and the bar as it stands

| Branch | Condition | Applies? |
|---|---|---|
| Inconclusive at 90 closes | fewer than 3 priced fills by close 90 | **No.** 18 priced fills |
| Closed no-trigger at 180 closes | still fewer than 3 priced fills by close 180 | **No.** It can no longer happen |
| **Score the bar ("pass" possible)** | **3 or more priced fills** | **Yes. The 3-priced-fill floor is met** (`rhca verdict`: MET, 18 priced of 18 logged fills) |

| # | Check | Close 63 (11-30 sheet) | Close 72 (now) | Status |
|---|---|---|---|---|
| 1 | Faithful: every logged day matches the replay | 59 of 59 | **68 of 68** | pass so far |
| 2 | Costs: median Robinhood spread at fill ≤ 1.9% | 1.885% over 14 | **1.889% over 18**, margin +0.011 points | pass so far, and **can no longer fail by close 90** (below) |
| 3 | In range: breakout sleeve return ≥ −5.7%, max drawdown ≤ 10.1% | +0.0%, 0.0% | **+0.0%, 0.0%** | pass, **but vacuous**: the breakout has never traded |

`rhca verdict`'s overall line today is **TOO EARLY**: the bar is read at
close 90.

**Why the costs check is now safe.** 17 of the 18 priced spreads are at or
under 1.9% (the highest of them 1.8981%). At most 10 more priced fills can land
by close 90 (§3), so at most 28 in all. Even if every one of the 10 came in
above 1.9%, the 14th and 15th values of the 28, whose average is the median,
would both be among the 17 low ones. The worst-case median is 1.892%. The
check can fail only if a fill lands that §3's spacing does not allow.

**What can still change the verdict:** the faithful check (a logged day that
disagrees with the replay), and a breakout trade, which would make the
in-range check real.

## 6. What else the log shows

- **The live account has still bought nothing.** The audit log holds **1,847**
  live proposals through 2026-12-09 19:00 UTC (BTC 601, ETH 623, SOL 623), all
  long-term buys, all passing risk, all `proposed`. No accept, no order, no
  fill. `rhca verdict` counts 1,787 since the test began as of the 12-08 close:
  1,774 never acted on, 13 declined.
- **The owner has declined 14 proposals on the dashboard** (13 of them from
  the test period): one on 2026-10-07, three on 11-24, one on 11-25, three on
  11-30, and since the last sheet three on 2026-12-01 05:45–05:46 UTC and
  three on 2026-12-03 07:13 UTC. The log does not say why.
- **XRP still has no live proposal**, though the paper account has bought 6
  XRP tranches. The cause is still unknown.
- **The loop is up**, process started 2026-11-14 00:47 UTC, last cycle
  2026-12-09 19:21 UTC. 3 errors this run, the last a dashboard sync timeout on
  2026-12-04.
- **The running gate still refuses fresh buys.** The installed gate compares
  the proposal's ask with the live mid. At a 1.55–1.89% spread (the range on
  the 2026-12-09 18:00 and 19:00 UTC proposals), a fresh buy already reads
  0.77–0.95% drift against the 0.5% tolerance.

## 7. The owner's three decisions for 2026-12-27

Before deciding: pull `main` into the live checkout and restart `rhca run`
(`docs/update-run-checkout.md`, PR #52). Then on 12-27 run
`rhca verdict --as-of 2026-12-26` and `rhca shadow`, and check them against the
evidence column.

| # | Decision | Evidence as of the 2026-12-08 close | If the answer is yes | If the answer is no |
|---|---|---|---|---|
| 1 | **Does the bar pass?** (`rhca verdict --as-of 2026-12-26` says MET on all three checks) | 18 priced fills, floor met. Faithful 68/68. Costs median 1.889%, and it cannot exceed 1.9% by close 90 (§5). In range +0.0%/0.0%, vacuous | **Passed** under the criteria as written. It stops being a pending signal. Nothing changes in the live account and no order follows from it | Most likely cause now: a faithful-check mismatch. Per `docs/roadmap.md` step 1, **stop approving the split's proposals** until the cause is found. Decision 3 becomes "keep declining" |
| 2 | **Does a pass with zero breakout trades count for the breakout half?** | 0 breakout fills in 72 closes. Every coin needs a 57–60% rise to trigger one. All 18 priced fills are long-term tranches | The split is treated as proven on paper, both halves | Pass the long-term half only. The in-range check stays open until the breakout has 3 priced fills or close 180 (2027-03-26). `rhca run` keeps recording either way. Do not edit `config/shadow.yaml`: that restarts the test |
| 3 | **Start accepting live long-term tranches by id?** | Paper holds 20 tranches, live holds 0. 1,847 live proposals, none accepted, 14 declined. Had the 18 priced paper fills been approved they would be worth $89.88 on $112.50 (−20.1%). No XRP live proposals. The live checkout runs the old gate, which refuses every fresh buy | **Pull and restart first**, or every accept is refused. Then the live account starts tracking paper at $6.25 a tranche. Under the merged gate an accept fills at once if the live ask is at or below the proposal's price. If the ask has risen by up to 0.5% the gtc limit rests inside the spread until the ask comes back, or until it is cancelled by hand in the Robinhood app. While it rests, its $6.25 stays out of the sleeve's cash | The live account stays all cash and the live-vs-paper gap keeps widening (up to 30 paper tranches by close 90). The "once it trades" evidence in `docs/autonomy.md` never starts. No code change needed |

### 7.1 The owner's answers (2026-12-13, Grid command c49 answering handoff h59)

The owner answered: "Count both halves; start live tranches."

- **Decision 1** is still open. It is scored on 2026-12-27 from
  `rhca verdict --as-of 2026-12-26`. The answers below apply if it passes.
  If any check fails, `docs/roadmap.md` step 1 overrides them: stop approving
  the split's proposals, and Decision 3 becomes "keep declining".
- **Decision 2: yes.** A pass with zero breakout trades counts for the
  breakout half too. The split is treated as proven on paper, both halves,
  and the in-range check is not held open to close 180.
- **Decision 3: start accepting live long-term tranches by id** (the "yes"
  column above). The precondition is met: the owner pulled `main` into the
  live checkout and restarted `rhca run` on 2026-12-12, and `rhca status`
  reads `drift gate : installed _check_drift compares ask-to-ask`.

What this does and does not change:

- **Every accept is still the owner's**, one proposal at a time, by typing
  its id on the dashboard. No agent accepts, approves or places an order, and
  unattended (`auto`) execution stays off the table.
- Accept the **newest row per coin, within the hour it was logged**. The desk
  refuses an id that is superseded or more than 75 minutes old.
- An accept fills at once if the live ask is at or below the proposal's
  price. If the ask has risen by up to 0.5%, the `gtc` limit rests until the
  ask comes back or it is cancelled by hand in the Robinhood app; its $6.25
  stays out of the sleeve's cash while it rests. Past 0.5% it is refused
  ("price has moved"): wait for the next hourly proposal. Never widen the
  tolerance.
- Accepts reach Robinhood only while `rhca run` is up, because the desk runs
  inside it. Check that `rhca status` says the pipeline is running before
  accepting.
- XRP still has no live proposal, so the live account cannot buy XRP
  tranches until that is fixed (its own task; it does not block the others).

Not on the table on 12-27: promoting to unattended (`auto`) execution. A pass
is one input to `docs/autonomy.md`'s promotion criteria, and the others are
still unmet. Also still open but not 12-27 decisions: why the live loop
proposes no XRP tranche, and hardening against missed closes (each its own
task; neither changes the verdict).

`docs/verdict-day-checklist-2026-12-26.md` (PR #46) gives the order of steps
for the day.
