# First-live-tranche pre-checks: rehearsal, 2026-12-17

A dry run of the five pre-checks in `docs/first-live-tranche.md` §1 (PR #55),
nine days before they count. Run at **2026-12-18 06:58 UTC** (2026-12-17
23:58 local) in the run checkout, `C:\Projects\robinhood-crypto-agent\robinhood-crypto-agent`,
after `git fetch origin`.

Read-only: no order, no broker tool, no change to code, config, data or the
checkout, nothing restarted. `rhca shadow` ran without `--backfill`
(`data\shadow.json` mtime unchanged, 00:04:56 before and after). Every
command used was in the live install, so the worktree `PYTHONPATH` method was
not needed.

## Result

| # | Check | Today | Blocks 12-27? |
|---|---|---|---|
| 1 | checkout up to date | **FAIL** (4 commits behind, docs only) | Yes, as the sheet is worded. Owner pull clears it |
| 2 | drift gate ask-to-ask | PASS | No |
| 3 | kill switch released | PASS | No |
| 4 | heartbeat PID alive + pipeline RUNNING | PASS | No, if it still holds on the day |
| 5 | 90 closes through 2026-12-26 | **FAIL** (81, through 2026-12-17) | No: on schedule, 81 is the right count for 12-17 |

One real fix is due before 12-27: the owner's pull (check 1). The rest pass or
are waiting on the calendar.

## The five checks, with exact output

### 1. Checkout — FAIL

```
checkout       : HEAD d585d0b; 4 commits behind origin/main as of the last fetch -- stale: merged fixes are not live
```

`git diff --stat HEAD origin/main` (origin/main = 9385703):

```
 docs/forward-test-verdict-2026-12-26.md  | 431 ++++++++++++++++---------------
 docs/verdict-day-checklist-2026-12-26.md |   4 +-
 2 files changed, 218 insertions(+), 217 deletions(-)
```

No file under `src/`, `scripts/` or `config/` is missing, so the running loop
is **not** stale: the 4 commits are PRs #53 and #54, docs only.

- **Owner step:** `docs/update-run-checkout.md`, then run the pre-checks
  again. The pull touches no code and not `scripts\run-forever.cmd`, so the
  loop keeps running correct code either way; the pull is needed only so
  row 1 reads "up to date" on the day.
- **Learned-note fix (2026-12-13):** `rhca status` says "stale" for any behind
  count, docs included. Run `git diff --stat HEAD origin/main` and read the
  `drift gate` line before deciding a pull is due; only `src/`, `scripts/` or
  `config/` make the loop stale.
- **Timing:** PR #55 and this PR are docs too. Each one merged before 12-27
  puts the checkout behind again, so pull **after** the last pre-12-27 merge,
  or on the morning itself after `git fetch origin`.

### 2. Drift gate — PASS

```
drift gate     : installed _check_drift compares ask-to-ask
```

### 3. Kill switch — PASS

```
kill switch: released
```

`Test-Path data\KILL_SWITCH` → `False`.

### 4. Loop alive — PASS

```
pipeline       : RUNNING (live mode), last cycle 13s ago, 8509 cycles since 2026-12-17T00:44:30.024629+00:00
```

Heartbeat pid `15552`, last cycle `2026-12-17T23:58:36-07:00` (06:58 UTC,
current). `Get-Process -Id 15552`:

```
Id          : 15552
ProcessName : python
StartTime   : 12/16/2026 5:44:04 PM
```

Scheduled task `rhca run`: `Running`. The log tail shows the 22:00 and 23:00
(local) hourly proposals for BTC, ETH and SOL, so the loop is doing work, not
just alive.

- **If this fails on the day — owner step:** restart per `docs/runbook.md`.
- **Learned-note fix (2026-12-13):** a Ctrl+C in the loop's window leaves
  the task `Running` with the process dead. Recover with
  `Stop-ScheduledTask 'rhca run'`, kill any leftover `run-forever` `cmd.exe`,
  `Start-ScheduledTask 'rhca run'` (from a non-sandboxed session if an agent
  runs it), then confirm a **new** pid and rising cycles in
  `data\heartbeat.json`.

### 5. Close count — FAIL (on schedule)

```
Counting from the 2026-09-28 daily close: 81 close(s) so far, through 2026-12-17. The bar is read after 90 closes, on 2026-12-27.
```

Close *n* is 2026-09-28 plus *n*−1 days, so close 81 is 2026-12-17: the
count is exactly where it should be. Close 90 is 2026-12-26, read on 12-27.

- **Owner step:** none now. On 12-27, if it reads fewer than 90, wait; do not
  score the bar early.
- **Learned-note fix (2026-11-22):** use `rhca shadow`'s count, not
  `rhca report`'s, for the 90-close deadline; `shadow` also counts missed
  closes from Coinbase. Without `--backfill` it writes nothing.

## Seen along the way (not one of the five checks)

- **Missed closes:** `rhca run missed 2026-11-08 to 2026-11-10, 2026-11-25,
  2026-12-14 to 2026-12-15`. 12-14 and 12-15 line up with the 12-13
  dead-loop restart. They count toward 90 but have no Robinhood price.
- **No XRP proposals** in the log tail, as §2 of the sheet says.
- **Daily notional remaining:** `$200.00 of $200`, enough for a $6.25
  tranche.
- **`account: updated 95949.4 minutes ago`** (about 67 days). The sheet does
  not check this line, and this rehearsal did not look into what reads it.
- **Last error** (`getaddrinfo failed` on the quotes call, 2026-12-16 18:30
  local) is a one-off DNS failure; quotes were 0.9 minutes old at the run.
