# Live-money rules: pause, continue, add

**Decided by the owner, 2027-01-02 (c106): the limits stay blank, and the owner
decides case by case until the 2027-03-27 review.** So no limit in §3 is in
force, and no agent should fill one in or treat an example as one. The stops in
§1 still apply. Measured 2027-01-02, 02:35 UTC, through the
2027-01-01 close (close 96). It recommends no amount and forecasts no price.
Starting live tranches is settled (c49) and not reopened here.

**Today:** one live fill, $6.25 of BTC, worth $6.57 at the bid. The ETH and SOL
orders of 12-18 were canceled on 12-30 with nothing filled. None is resting.

## 1. What already limits a buy

| Limit | Value | Where |
|---|---|---|
| Your accept | one proposal, by id; "propose-only: a human must approve each proposal by id" | `risk.py`, `desk.py` |
| Risk rules | 14 run on every proposal; any blocking failure stops it | `risk.py` |
| Size | `max_notional_per_trade_usd: 50`; a tranche is $6.25 | `risk_limits.yaml` |
| Daily cap | `max_daily_notional_usd: 200`, resting orders included | `risk_limits.yaml`, `desk.py` |
| Daily loss | `max_daily_loss_usd: 40`, **realized** losses only | `risk_limits.yaml` |
| One coin | `max_position_pct_of_portfolio: 20`, of the whole account | `risk_limits.yaml` |
| Spacing | `every_days: int = 7`, `tranches: int = 10` per coin, only on a close under the 200-day average | `hodl.py` |
| Each half's cash | `split_capital: 500`, `split_long_pct: 50`; the desk refuses a buy past the half's cash | `strategy.yaml`, `desk.py` |
| Kill switch | while on, the desk refuses every accept | `gate.py` |

Some stops are already written and stay as they are: a failed forward-test
check (`roadmap.md`, Next, step 1), and mismatched or unexplained orders
(`after-first-accept.md` §6). Neither covers the gaps below.

## 2. What none of them covers (checked in code)

- **A. Total live money in: partly covered.** The long-term half stops at $250,
  because it never sells. Nothing makes you stop and look before that.
- **B. A loss on the live long-term half: not covered.** The $40 cap counts
  realized losses, and this half never sells, so a fall in its value can never
  trip it. The cap also sees only what `rhca record-pnl` is given, and the log
  holds no such record yet.
- **C. Live drifting from paper: not covered.** `rhca live-check` shows it;
  nothing acts on it.
- **D. A loop outage: reported, not acted on.** `rhca status`, the dashboard
  and the healthcheck ping can tell you. No rule says what you do next.
- **E. Unfilled orders: not covered.** They are `gtc` with no time limit.

## 3. Your limits

**Left blank by decision (c106).** Until the review, use the table as what to
look at when you decide, not as a stop.

The two examples show what a choice would have done on the log. They are not
suggestions. "Paper" is the $250 long-term half of the forward test.

| | Watch | Where | Paper or log so far | Tighter example | Looser example | **Your limit** |
|---|---|---|---|---|---|---|
| **A** | Live dollars in | `rhca live-check`, `live money in` | Paper $212.50 in 34 buys since 10-29. Live $6.25 | $62.50: reached 11-19, after 10 buys | $125: reached 12-06, after 20 buys | **$ ______** |
| **B** | Long-term loss, as % of dollars in | `rhca status`, `long-term` lines: (cost − worth) ÷ cost, all coins added | Paper −14.1% now; worst logged −28.5% (12-05) | 10%: hit 11-11, after 4 buys | 25%: hit 12-04, after 18 buys | **______ %** |
| **C** | Live price worse than paper's | `rhca live-check`, `average against paper` | Live 1.54% **better**, 1 fill. Robinhood's ask against the paper price: median +0.02%, worst +2.06%, 32 buys | 0.5%: 4 of 32 over, on 2 closes | 2%: 1 of 32 over | **______ %** |
| **D** | Daily closes missed in a row | `rhca status`, `rhca run missed`; dashboard, `closes missed` | 13 missed in 5 outages, longest 5 (10-02 to 10-06) | 1 missed: 5 stops | 3 in a row: 2 stops | **______ closes** |
| **E** | Age of a resting order | `rhca status`, `a buy is open`; age from the `Order placed` push | BTC filled in about 1 minute. ETH and SOL rested 11.7 days, unfilled | 1 hour: both canceled 12-18 | 7 days: both canceled 12-25 | **______** |

**If paper had stopped for good at each example** (all 34 buys: $212.50 in,
worth $182.53, −$29.97):

| Stop | Kept | Result at the 01-01 close | Not bought | Those buys' result |
|---|---:|---:|---:|---:|
| B at 10% | $25.00 | −$9.05 | $187.50 | −$20.92 |
| A at $62.50 | $62.50 | −$18.72 | $150.00 | −$11.24 |
| B at 25% | $112.50 | −$27.05 | $100.00 | −$2.92 |
| A at $125 | $125.00 | −$27.04 | $87.50 | −$2.93 |

Reading the figures:

- **B:** this half buys only under the 200-day average, so a loss on paper
  comes with the rule. The limit says how much is too much for you.
- **C:** a buy's limit is its proposed ask, rounded down, so it cannot fill
  above it. Watch the paper line, not `average gap`. Only buys on the same close are
  compared, so many live buys have no twin. The two widest gaps (11-26) were
  priced 5 hours late, after an outage.
- **D:** `rhca shadow` and `rhca status` say 6 missed. Seven more, in October,
  had no fills and were backfilled. Shorter outages do not show as misses.
- **Dashboard money figures:** do not use `At work` or `Trades you took` for A
  or B. The dashboard is sent only the newest 25 proposals, so an older fill
  drops off it, and a canceled order that is still listed counts as $6.25.

## 4. What to do when a limit is hit

With A to E blank, those rows cannot trigger by themselves; they are the
suggested action if you judge that one has gone too far. The last row needs no
limit: that stop is already written in `after-first-accept.md` §6.

| Hit | Do | Why |
|---|---|---|
| **A** or **B** | **Stop accepting**, then review | Nothing is broken. Not accepting is enough; no order goes out without you |
| **C** | **Stop accepting**, then review | Find the cause first: a late quote, a wide spread, a moved price |
| **D** | **Stop accepting** until `rhca status` reads `RUNNING` and a new close is logged | An accept is sent only while the loop runs, and expires after 15 minutes |
| **E** | **Cancel it in the Robinhood app**, then wait for `Order canceled` | Nothing in this repo cancels an order |
| The app and `rhca status` disagree, or an order you did not accept | **Kill switch**: `rhca kill-switch on --reason "..."` | The records cannot be trusted |

- **The kill switch does not cancel a resting order.** That order can still
  fill. Cancel it in the app too.
- **It also blocks sells.** If the breakout half ever holds a coin, its stop
  cannot be sent while the switch is on.
- **Continue** after a review only when you can name the cause and have written
  down whether the limit stays or changes. Releasing the switch is yours alone.

## 5. Before adding money

Adding money means raising `split_capital`, a config change only you start.
A deposit alone does not change what the split buys. `split_capital` has no
hard ceiling in code, and raising it makes each later tranche bigger.

Suggested conditions, not in force. The two blanks here stay open too (c106):

- [ ] No limit in §3 is currently hit, and every hit since the last review has a
      written cause.
- [ ] At least ______ live fills, with C inside your limit.
- [ ] The log and the Robinhood app agree on every order and holding.
- [ ] No missed close in the last ______ days.
- [ ] You could accept the §3 B loss on the **new** total, in dollars.

**What still has no evidence:**

- **The breakout half: 0 trades**, on paper and live. Its pass was accepted
  (c49), but it is not a track record. Re-proving its edge takes 30 closed
  trades, roughly two years (`forward-test-exit-criteria.md` §2).
- **Any live sell**, so a breakout stop has never been tested with real money.
- **Live fills:** one. It cannot show typical cost or drift.
- **Profit:** paper is down 6.0% (worst drawdown 7.2%). Holding the four coins
  was down 47.9%. Losing less than that is not a gain.
- **Cost headroom:** the median spread was 1.890% at close 90 against the 1.9%
  check. The live `spread` rule blocks only above 2.0%.

## 6. Review date

**2027-03-27, set by the owner (c106)**, when the 180th close (2027-03-26) can
be read. Decide then whether to set A to E and the two §5 blanks or keep
deciding case by case. You can set any of them sooner. Paper's long-term half
has 6 buys left and could finish by the 2027-01-14 close. After that, its buys
add no new price evidence.

## Reproduce it

```
rhca live-check                     # A and C; needs PR #59 pulled into the run checkout
rhca status                         # B, D, E
rhca shadow                         # paper; never add --backfill. Moves on daily
rhca verdict --as-of 2026-12-26     # the close-90 figures, same on any day
```

At close 90 `verdict` read: split −4.2%, drawdown 7.2%, 28 priced fills, 0
breakout. B's history, C's 32-buy range and D's backfilled closes come from the
`shadow_day` records in `data/audit_log.jsonl`: dollars in are $6.25 per buy,
and the loss is $250 less the long-term equity. The §3 stop table values each
buy at the 01-01 close less half the 1.9% round trip, as `rhca shadow` does.
It was read from the log, not from Robinhood. No order, broker call, config or
code change was made.
