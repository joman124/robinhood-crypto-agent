# Updating the `rhca run` checkout to merged main

One sitting, about 20 minutes, before 2026-12-27. This is the owner's step:
it changes the code on the path that sends real orders, so no agent does it.

**Your last steps, in order** (refreshed 2026-12-08, t408):

1. Pull `main` into the run checkout: §1 read-only checks, then §2.
2. Restart the loop: the `Start-ScheduledTask` line at the end of §2.
3. Confirm on the running code: §3, including the `checkout`, `drift gate`,
   `rhca verdict` and `rhca approve` checks.

Nothing is left to merge first. The three PRs that close the approve gap
all merged on 2026-12-08 in the verified order **#49, #50, #51** (they
landed #51 06:48, #50 06:49, #49 06:49 UTC), and CI passed on the result,
`cd9dcd8`. On that tree, 648 tests pass and ruff is clean. Until you pull,
none of them is live: the checkout still runs `96c6260`.

**Why.** PR #45 (merged 2026-11-27) makes the drift gate compare a buy with the
live **ask** and a sell with the live **bid**, via `Quote.price_for(side)`,
with the tolerance still 0.5%. But `rhca run`, its order desk, the dashboard
payload and the `rhca` CLI all run from an editable install of
`C:\Projects\robinhood-crypto-agent\robinhood-crypto-agent`, and that checkout
is at `96c6260` (2026-11-03): **29 commits behind `origin/main`** on
2026-12-08 (20 on 2026-11-30, before #48-#51 merged). So the old ask-vs-mid
gate is what runs, and it refuses every fresh buy (verdict sheet §1.1,
`docs/forward-test-verdict-2026-12-26.md`). Since 2026-12-08, main also has:

- **#49**: `rhca status` prints a `checkout` line (how far this checkout is
  behind `origin/main`) and a `drift gate` line (ask-to-ask or ask-vs-mid).
- **#50**: `rhca verdict`, the forward test's exit criteria as of any close,
  read-only.
- **#51**: `rhca approve` refuses what the order desk refuses: superseded,
  over-age and dashboard-declined proposals, a stale cached quote, a split
  book conflict and the daily cap. Until it is pulled, `rhca approve` still
  skips those checks.

**What the update changes.** Python only: `execution/gate.py`,
`dashboard.py` (`_drift`), `models.py` (`Quote.price_for`), `cli.py`
(`rhca approve` refuses superseded, over-age and declined ids and runs the
desk's quote-age, book and daily-cap checks; new `rhca timemachine` and
`rhca verdict`), `checkout.py` (new), `execution/desk.py` (a helper moved),
`shadow.py`, plus docs, skills and tests. No dependency changes, so no
`pip install`. No limit changes: `config/risk_limits.yaml` differs only in
comments, and so do `pyproject.toml`, `scripts/run-forever.cmd` and
`scripts/install-boot-task.ps1`. `run-forever.cmd` changes, so stop the loop
before the merge (§2 does): Windows reads a running batch file line by line,
and editing it under a live loop can run a half line. Nothing under
`data/` or `.env` is tracked, so the audit log, keys and kill switch are not
touched. The Vercel dashboard needs nothing: it already deploys from `main`,
and no file under `dashboard/` changed.

All commands run in PowerShell **from the checkout**:

```powershell
cd C:\Projects\robinhood-crypto-agent\robinhood-crypto-agent
```

## 1. Read-only checks first (change nothing)

Pick a time **at least two hours from 00:00 UTC** (a missed daily close is a
forward-test day that cannot be recovered) and **between :15 and :45 past
the hour** (proposals are logged on the hour). Accept nothing on the
dashboard until step 4.

```powershell
git status --short                         # must print nothing
git branch --show-current                  # must print: main
git rev-parse --short HEAD                 # expect 96c6260 -- write it down: it is the rollback point
git fetch origin                           # updates remote refs only, not your files
git rev-list --count origin/main..HEAD     # must print 0: no local commits to lose
git rev-list --count HEAD..origin/main     # 29 on 2026-12-08 (more if PRs merged since)
git log --oneline HEAD..origin/main        # must include 0acff01 (#45), cd9dcd8 (#49), c426bde (#50), ac91c53 (#51)
.venv\Scripts\rhca status                  # loop RUNNING; kill switch NOT engaged
```

Stop here if `git status` prints anything, the branch is not `main`, or
`origin/main..HEAD` is not 0: someone changed the checkout, and that needs
sorting out before an update.

## 2. Update

Stop the loop (the same commands as `docs/runbook.md` §3), fast-forward, start
it again:

```powershell
Stop-ScheduledTask -TaskName "rhca run"
Stop-Process -Id (Get-Content data\heartbeat.json | ConvertFrom-Json).pid
git merge --ff-only origin/main            # refuses, and changes nothing, if it is not a pure fast-forward
git rev-parse --short HEAD                 # must equal: git rev-parse --short origin/main
Start-ScheduledTask -TaskName "rhca run"
```

## 3. Confirm the live gate and the dashboard use the new measure

Wait two minutes, then:

```powershell
.venv\Scripts\rhca status                  # loop RUNNING again, heartbeat fresh, kill switch as before
(Get-Process -Id (Get-Content data\heartbeat.json | ConvertFrom-Json).pid).StartTime   # after the merge, not 2026-11-14
```

The two new status lines must read:

```
checkout       : HEAD cd9dcd8; up to date with origin/main as of the last fetch
drift gate     : installed _check_drift compares ask-to-ask
```

(a later HEAD is fine if PRs merged after 2026-12-08; "behind" or
"ask-vs-mid" means the pull did not take). Then:

```powershell
.venv\Scripts\rhca verdict                 # prints the FORWARD TEST VERDICT sheet; read-only
.venv\Scripts\python -c "import robinhood_crypto_agent.cli as c; print('approve has desk checks:', hasattr(c, '_refuse_what_the_desk_would') and hasattr(c, '_refuse_stale'))"
```

Expect the verdict sheet (closes, fills, the criteria) and `True`.

The installed package is the checkout, and both measures read the side's price:

```powershell
.venv\Scripts\python -c "import inspect, robinhood_crypto_agent.execution.gate as g, robinhood_crypto_agent.dashboard as d; print(g.__file__); print('gate uses price_for:', 'price_for(' in inspect.getsource(g.ApprovalGate._check_drift)); print('dashboard uses price_for:', 'price_for(' in inspect.getsource(d._drift))"
```

Expect the path to end in
`robinhood-crypto-agent\src\robinhood_crypto_agent\execution\gate.py` and two
`True`s.

The tolerance is still 0.5%:

```powershell
.venv\Scripts\python -c "from robinhood_crypto_agent.config import load_config; print(load_config('config').risk.price_drift_tolerance_pct)"
$p = .venv\Scripts\rhca dashboard-export | ConvertFrom-Json   # read-only: prints the payload, writes nothing
$p.limits.price_drift_tolerance_pct
```

Both must print `0.5`. If either prints anything else, roll back (§5): the
tolerance is never widened.

After the next hourly proposal (the following :00), the newest buys should
read **well under 0.5%** of drift, not the ~0.9% the old gate showed:

```powershell
$p = .venv\Scripts\rhca dashboard-export | ConvertFrom-Json
$p.proposals | Sort-Object proposed_at -Descending | Select-Object -First 6 proposal_id, symbol, side, proposed_at, drift_pct
```

On the dashboard, the newest rows should no longer show the "price has
moved" blocker. Old rows can still show it; that is the price having moved,
which is correct.

## 4. Before the first proposal is accepted

The loop places the order the moment an accept clears the gate, so check
these on the proposal you are about to accept:

- **It is the newest for its coin and rule, and under 75 minutes old.** The
  desk refuses anything else; accept the fresh one, not an old id.
- **Every risk rule's verdict passes** (all fourteen, on the row's detail).
  A blocked proposal is not accepted without the exact phrase
  `OVERRIDE RISK CHECK`, per `CLAUDE.md`.
- **Kill switch not engaged** (`rhca status`).
- **Drift is under 0.5%.** If it is over, wait for the next hourly
  proposal. Never raise the tolerance.
- **You accept the resting-order effect** (verdict sheet §7, Decision 3): a
  buy is a `gtc` limit at the proposal's ask; if the ask has risen by up to
  0.5% the order rests inside the spread until the ask comes back down, and
  the desk has no cancel. Cancel in the Robinhood app if needed.
- **Accept on the dashboard, by typing the id.** Do not use `rhca approve` or
  the MCP order tools for split orders: the MCP tools reach the Agentic
  account. (Since #51, `rhca approve` does refuse what the desk refuses, but
  only once this update is pulled, and it is still not the split's path.)
- **Optional, for the record:** add the written confirmation the verdict
  sheet §1 still lists as missing (that ask-to-ask corrects the measure and
  does not widen the tolerance) as a comment on PR #45.

## 5. Rollback

If any check in §3 fails, or the loop will not stay up:

```powershell
Stop-ScheduledTask -TaskName "rhca run"
Stop-Process -Id (Get-Content data\heartbeat.json | ConvertFrom-Json).pid
git reset --keep 96c6260                   # the SHA written down in step 1; --keep refuses if it would lose edits
git rev-parse --short HEAD                 # must print 96c6260
Start-ScheduledTask -TaskName "rhca run"
.venv\Scripts\rhca status                  # loop RUNNING
```

This puts back the old gate, which refuses fresh buys: the safe direction.
It does **not** cancel an order already sent; cancel any resting one in the
Robinhood app. To stop all orders at once without touching code, engage the
kill switch: `.venv\Scripts\rhca kill-switch on --reason "update rollback"`.
Never delete `data\KILL_SWITCH`.
