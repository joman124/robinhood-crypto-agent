# After the first accept: the next few minutes

One page for the owner, for the minutes after the first live accept on the
dashboard. It picks up where `docs/first-live-tranche.md` §3 ends: you typed
one proposal id and accepted it.

This page places no order, calls no broker tool, and changes no code or
config. Every quoted string is from `src/robinhood_crypto_agent/execution/desk.py`
unless another file is named.

All commands run in PowerShell from the run checkout:

```powershell
cd C:\Projects\robinhood-crypto-agent\robinhood-crypto-agent
```

## 1. Read the desk's result

`rhca run` reads the accept within about a minute. Its order desk answers with
one message: a push to your phone (the `STREAK_PUSH_WEBHOOK` channel) and a
line in `data\rhca-run.log`. The title tells you which case you are in.

| Title | Message | Means | Do |
|---|---|---|---|
| `Order placed` | `buy <qty> <coin> limit $<price> -- Robinhood says <state>.` | One limit order is at Robinhood. **Placed is not filled.** | Go to §2 |
| `Accept not sent` | `<id>: <reason>` | No order was placed. Nothing to undo. | `docs/first-live-tranche.md` §4 has every reason |
| `Order sent, no answer yet` | `buy <qty> <coin>: <error>. Looking it up at Robinhood next cycle.` | The send got no clear answer. The desk looks the order up by its id each minute. | Wait. Do not accept again. Go to §2 when a second message comes |
| `Order refused by Robinhood` | `buy <qty> <coin>: <error>` | Robinhood said no. No order exists; the desk booked it `failed`. | Read the error. Do not accept the same id again: the desk answers `an order was already sent for this proposal` |
| `Order not placed` | `… the send got no answer, and 30 minutes later Robinhood lists no order for it, so it is booked as never placed. Check the Robinhood app: if the order is there after all, cancel it.` | The follow-up to "no answer yet" when the order never shows up. | Do what it says: open the Robinhood app and look. See §4 if the order is there and already filled |

No message at all after two or three minutes means the loop did not read the
accept. Run pre-check 4 of `docs/first-live-tranche.md` §1 (the process is
alive and `pipeline : RUNNING`). An accept older than 15 minutes is refused,
so a late start cannot send it by surprise.

## 2. Filled, or resting?

Every split order is a `gtc` limit at the proposal's price. The gate lets a
buy through when the live ask is within 0.5% of that price, so the ask can sit
*above* your limit when the order goes in. Then the order does not fill: it
**rests** at Robinhood until the ask comes down to it, or until you cancel it.

| You see | It is |
|---|---|
| A second push, `Order filled`, with `buy <coin>: <qty> filled for $<amount>` | Filled. Done: go to §5 |
| `Order placed`, and no `Order filled` after a few minutes | Resting |
| A push `Order partially filled` (the title is `Order ` plus Robinhood's state word) | Part filled, the rest resting |

Confirm it with `rhca status`, in the long-term sleeve's line for that coin
(the wording is `_describe_holding` in `cli.py`):

```powershell
.venv\Scripts\rhca status
```

- **Filled:** `holding <qty>; … cost $<amount>; … 1 tranche(s) bought`, and
  the sleeve's `cash` is lower by the amount.
- **Resting:** `a buy is open`. The sleeve's `cash` is already lower by the
  order's unfilled dollars: they are held out while the order works.

For the record-by-record history of that one proposal:

```powershell
.venv\Scripts\rhca audit --proposal-id <id>
```

It lists each recorded step (`submitting`, then Robinhood's answer, then each
fill) and `total filled`. The desk reads the order back every minute, so a
later fill shows up without you doing anything.

## 3. A resting order: see it, and cancel it if it is stale

While an order rests:

- its unfilled dollars ($6.25 for a first tranche) stay out of the long-term
  sleeve's cash and count toward the day's $200 notional cap as "working";
- the split **does** propose that coin's long-term tranche again. Once a week
  has passed since the daily close the resting order was decided on, it logs a
  fresh proposal every hour while the coin's last daily close is under its
  200-day average. Each can read `proposed` with every risk rule passed
  (`strategy/split.py` checks for an open buy only on breakout entries);
- none of those can be placed: the desk refuses an accept with `an order for
  <coin> in the long-term sleeve is working` until the order ends. The
  dashboard gives the same reason and offers no Accept (§5). Other coins are
  not blocked by it, except through the cash and the cap above;
- it can still fill at any time, today or days from now. `gtc` does not
  expire.

**Where to see it.** `rhca status` says `a buy is open`. The dashboard's Open
orders card shows its limit, how far that is from the latest saved ask, what
has filled and how long ago it was sent (§5). The Robinhood app lists it under
the coin's open orders, in the main crypto account.

**When it is stale.** The code sets no time limit, so this is your call. A
plain rule: if the order has not filled within an hour or so, and the card
shows its limit well below the ask, it is waiting for the price to come back.
Cancel it if you would not place it again at that limit today. Waiting for a
fresh proposal does not help by itself: while the order is open, no fresh row
for that coin's long-term sleeve can be accepted.

**How to cancel.** Only in the Robinhood app: open the coin, open the pending
order, cancel it. Nothing in this repo cancels an order, on purpose
(`CLAUDE.md` rule 13). **Undo or Decline on the dashboard does not cancel a
sent order.** Do not ask an agent to cancel it with the RobinHood MCP tools:
they reach the Agentic account, not the account the split trades.

**After you cancel.** Within about a minute the desk reads the cancellation
and pushes `Order canceled` with `buy <coin>: <qty> filled for $<amount>`
(zero if nothing filled). Any part that filled before the cancel stays booked
as bought. `rhca status` then drops `a buy is open`, the held dollars return
to the sleeve's cash, and the next proposal for that coin can be accepted
through `docs/first-live-tranche.md` §1 to §3.

## 4. `rhca record-execution`: not for a dashboard accept

**You do not run it, and nobody does.** For an order placed by a dashboard
accept, the desk writes every execution record itself: `submitting` before
the send, Robinhood's answer, each fill, and the order's end. Each fill is
written as the amount filled since the last record, and the sleeves and the
daily caps add those amounts up. Recording the same order by hand would count
its fill twice.

`rhca record-execution <id> --file response.json` belongs to the older MCP
flow, where a Claude session places an order with `place_crypto_order` and
then records the tool's real response (`docs/runbook.md`, "Execute one
proposal"). That flow reaches the Agentic account, which the split no longer
trades. It is not part of a first live tranche.

**The one exception** is a fill the desk never recorded. The case that can
produce it is `Order not placed` (§1) when the Robinhood app shows the order
is there after all *and has already filled*, so it cannot be canceled. Then:

1. Engage the kill switch (§6).
2. Do not accept anything else.
3. Ask a Claude Code session in this repo to reconcile it. `docs/runbook.md`
   ("Incidents", "A fill was never recorded") says to record the missing
   execution against the proposal id from Robinhood's real order data, never
   retyped from memory (`CLAUDE.md` rule 10). The repo has no written steps
   for fetching that order's data from the main account, so that session has
   to work it out with you before anything is recorded.

## 5. What the dashboard shows afterwards

- **The row's fate.** `Accepted, not yet placed` from your accept until the
  desk records the send, then `Placed`. `Placed` means an order went to
  Robinhood, not that it filled. (The help text under `Placed` still says the
  order "was recorded with rhca record-execution"; for a dashboard accept the
  desk recorded it.)
- **The proposal's detail page, "Outcome" card**, three facts:
  - **State**: the last state recorded. `filled` is done. `submitting` means
    sent and awaiting Robinhood's answer. `canceled` or `failed` are ended
    without (more) filling. Any other word is Robinhood's name for an order
    that is still open, which is a resting order.
  - **Filled**: the quantity filled so far. `0` with an open state is a
    resting order.
  - **Tranches**: this counts execution *records*, not orders. One order
    that fills reads 2 or 3 here (the send, the answer, the fill). It does
    not mean two orders went out.
- **The Open orders card**, on the command center: each order sent and not
  ended, from the audit log. `Last status` is when the log last recorded a
  change to that order. The desk reads an order back every minute but logs
  only changes, so an old time on a resting order is normal. The card can lag
  Robinhood, and shows nothing that happened while `rhca run` was down.
- **A working order blocks Accept.** A row for the same coin and sleeve reads
  `The order desk would refuse this: an order for <coin> in the long-term
  sleeve is working.` The other blockers are the sleeve's cash and holdings, a
  superseded row, a row over an hour old, the kill switch and drift
  (`dashboard.py` `_desk_blocker`, `dashboard/lib/format.ts` `acceptBlocker`).
  The desk checks again at send time, and also refuses a buy past the daily
  cap, which the dashboard does not show as a blocker.
- **Both need the run checkout updated.** They come from `rhca run`, so they
  appear only after it is pulled and restarted (`docs/update-run-checkout.md`).
  Until then the card reads `Not synced` and a row may still offer an Accept
  that the desk refuses as in §3.
- **The kill-switch badge** in the top bar reads `Armed` in normal running
  and `Halted`, with a red banner, when the switch is engaged.

The dashboard reads what `rhca run` syncs, so it trails `rhca status` by up
to a cycle. When the two differ, `rhca status` is the newer one. When the
audit log and the Robinhood app differ, Robinhood is right
(`docs/runbook.md`, "Reconciling against Robinhood").

## 6. When to stop, and who decides

**You decide. Stopping is always allowed and never needs a reason.**

```powershell
.venv\Scripts\rhca kill-switch on --reason "first accept: checking"
```

`rhca status` then reads `kill switch: ENGAGED (…)`, the dashboard shows
`Halted`, and the desk refuses every accept.

**What the switch does not do:** it does not cancel an order already at
Robinhood. A resting order stays live and can still fill. If you want it
gone, cancel it in the Robinhood app (§3). The desk keeps reading the order
back and recording what happens to it while the switch is on.

Engage it and stop for the day if any of these is true:

- a push you cannot match to an accept you made;
- `Order not placed`, and the Robinhood app shows the order anyway;
- the Robinhood app and `rhca status` disagree about what is open or held;
- two orders for one accept (the desk is built so this cannot happen; if it
  does, stop);
- `rhca status` prints `DAILY LOSS CAP REACHED`. `rhca record-pnl` engages
  the switch by itself when the day's realized loss reaches the $40 cap.

**Releasing it is also yours, by hand:** `.venv\Scripts\rhca kill-switch off`,
after the cause is understood. No agent releases it, and nobody deletes
`data\KILL_SWITCH` to get past it (`CLAUDE.md` rule 7). If the loss cap
engaged it, leave it on for the day (`docs/runbook.md`, "The switch
auto-engaged").

## 7. Then

One accept at a time. When this order has filled, or you have canceled it and
seen `Order canceled`, read `rhca status` once more before the next coin's
row, and take that row through `docs/first-live-tranche.md` §1 to §3 again.
