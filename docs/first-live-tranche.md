# The first live tranche: the owner's accept sheet for 2026-12-27

One page for the morning after close 90. Follow it **only if**
`rhca verdict --as-of 2026-12-26` says the bar passed (verdict sheet
`docs/forward-test-verdict-2026-12-26.md`, Decision 1). If any check fails,
stop here: `docs/roadmap.md` step 1 applies, and you keep declining (§7.1).

This sheet places no order, calls no broker tool, and changes no code or
config. Every figure in it comes from the verdict sheet.

**Whose accept this is.** Every accept is yours: one proposal at a time, by
typing its id on the dashboard. No agent accepts, approves or places an order.
Unattended (`auto`) execution stays off; a pass does not unlock it
(`docs/autonomy.md`).

All commands run in PowerShell from the run checkout:

```powershell
cd C:\Projects\robinhood-crypto-agent\robinhood-crypto-agent
```

## 1. Pre-checks: all five, in order, or no accept today

| # | Run | Must read | If not |
|---|---|---|---|
| 1 | `.venv\Scripts\rhca status` | `checkout       : HEAD …; up to date with origin/main as of the last fetch` (run `git fetch origin` first so "last fetch" is today) | "commits behind" means merged fixes are not live: follow `docs/update-run-checkout.md`, then start again |
| 2 | same output | `drift gate     : installed _check_drift compares ask-to-ask` | "ask-vs-mid (old gate)" refuses every fresh buy: same fix as row 1 |
| 3 | same output | `kill switch: released` | "ENGAGED" means no accept today. Never delete `data\KILL_SWITCH` |
| 4 | `(Get-Process -Id (Get-Content data\heartbeat.json \| ConvertFrom-Json).pid).StartTime` and the `pipeline` line of `rhca status` | a start time (the process is alive) and `pipeline       : RUNNING` | No process, or "NOT RUNNING": the desk runs inside `rhca run`, so an accept goes nowhere. Restart it (`docs/runbook.md`) and re-check |
| 5 | `.venv\Scripts\rhca shadow` | `Counting from the 2026-09-28 daily close: 90 close(s) so far, through 2026-12-26` | Fewer than 90 means close 90 is not in yet: wait, and do not score the bar early |

Then `.venv\Scripts\rhca verdict --as-of 2026-12-26`: all three checks MET.

## 2. Pick one proposal id

On the dashboard, choose **one** row:

- **The newest row for its coin**, a long-term buy, accepted **within the hour
  it was logged** (proposals are logged on the hour). The desk refuses an id that is superseded or more than 75 minutes old.
- **Status `proposed`** with Accept offered (no blocker line on the row).
- **Not XRP.** The live loop logs no XRP proposal yet; that is its own task.
- Copy its `proposal_id` exactly. That id, and only that id, is what you accept.

## 3. Read before you accept

On that row's detail:

- **Every risk rule's verdict**, each one, not just the summary. All must
  pass. A blocked proposal is not accepted; the dashboard will not offer it,
  and overriding is a typed act in the terminal (`OVERRIDE RISK CHECK`), not
  part of this sheet.
- **The drift line.** It must be under the 0.5% tolerance, measured
  ask-to-ask. Over 0.5% shows "The price has moved …": wait for the next
  hourly proposal. Never widen the tolerance.
- **The size line.** One tranche is $6.25, one `gtc` limit at the proposal's
  ask. Also read `daily notional remaining` in `rhca status`: the tranche must
  fit inside it.
- **What happens next.** The accept fills at once if the live ask is at or
  below the proposal's price. If the ask has risen by up to 0.5%, the order
  rests until the ask comes back or you cancel it in the Robinhood app; while
  it rests, its $6.25 stays out of the sleeve's cash.

Then type the id and accept. Within about a minute `rhca run` pushes "Order
placed", then "Order filled" (or why not). Confirm with `rhca status`, which
shows the order and the long-term sleeve as the audit log has them.

## 4. What a refused accept means

A refusal arrives as **"Accept not sent"** with the reason. **No order was
placed**, nothing needs undoing, and the refusal is the gate working.

| Reason | Means | Do |
|---|---|---|
| `superseded by <id>; accept that one instead` | a newer hourly row exists for that coin | accept the newer id, after §3 on it |
| `this proposal is over an hour old …` | the id aged out | wait for the next hourly proposal |
| `accepted N minutes ago, longer than …` | the accept sat too long before `rhca run` read it | check pre-check 4, then accept the current proposal again |
| "price has moved" (drift past 0.5%) | the ask moved since logging | wait for the next hourly proposal |
| kill switch engaged | the gate refuses every execution | no accept today |
| `only a split proposal that passed every risk rule can be sent` | not `proposed`, or blocked by risk | pick another row; do not override |
| `an order was already sent for this proposal` | this id already went out | do not accept again; check `rhca status` |
| `no such proposal in the audit log` | the id was mistyped | copy it again from the row |
| `an order for <coin> in the long-term sleeve is working` | an earlier order for that coin is still open (for example, resting) | wait for it to fill, or cancel it in the Robinhood app |
| `… would pass the $… daily cap` | today's traded and working dollars are at the cap | stop for the day |

Never route around a refusal: no wider tolerance, no `rhca approve` on an old
id, no RobinHood MCP order tools (they reach the Agentic account, not the one
the split trades).

## 5. After the first one

One accept at a time. Let the first fill (or rest) and read `rhca status`
before accepting the next coin's row, each through §1 to §3 again.
