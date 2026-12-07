"""``rhca verdict``: the forward test's exit criteria, scored as of any close.

Read-only and offline. It reads what ``rhca run`` already wrote -- the
``shadow_day`` records, the proposals, the dashboard decisions and the order
desk's executions in the audit log, and ``data/shadow.json`` -- and prints one
screen: closes against the 90 and 180 thresholds, paper P&L and drawdown, how
every proposal ended, the closes the loop missed, and one line per criterion of
``docs/forward-test-exit-criteria.md`` saying met, not met or too early.

It decides nothing and writes nothing. Only the "faithful" check needs a
Coinbase replay; this command takes it from the snapshot ``rhca run`` wrote for
that same close, and otherwise says to run ``rhca shadow``.
"""

from __future__ import annotations

import json
import statistics
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Mapping, Sequence

from .audit import KIND_EXECUTION, KIND_NOTE, KIND_PROPOSAL, AuditLog
from .backtest import DEFAULT_ROUND_TRIP_PCT, money, pct
from .config import AgentConfig
from .numeric import ZERO, to_decimal
from .shadow import (
    LONG_TERM,
    SHORT_TERM,
    WORST_WINDOW_DRAWDOWN_PCT,
    WORST_WINDOW_RETURN_PCT,
    _shadow,
    day_ranges,
    logged_days,
)
from .summary import max_drawdown_pct

FIRST_READ = 90
EXTENSION = 180
MIN_PRICED_FILLS = 3

MET, NOT_MET, TOO_EARLY = "MET", "NOT MET", "TOO EARLY"
#: Only for the faithful check, when no snapshot covers the close: it needs a
#: Coinbase replay, which this offline command does not fetch.
NOT_JUDGED = "NOT JUDGED"


@dataclass(frozen=True)
class Criterion:
    status: str
    name: str
    detail: str


def close_number(start: date, day: date) -> int:
    """The close ``day`` is, counting the start date's close as 1."""
    return (day - start).days + 1


def nth_close(start: date, n: int) -> date:
    return start + timedelta(days=n - 1)


def _priced(fill: Mapping[str, Any]) -> bool:
    return fill.get("spread_pct") is not None


def _fills(logged: Mapping[str, Mapping[str, Any]], through: date) -> list[Mapping[str, Any]]:
    return [
        f
        for day, record in sorted(logged.items())
        if date.fromisoformat(day) <= through
        for f in record.get("fills") or []
    ]


def _equity(logged: Mapping[str, Mapping[str, Any]], through: date, account: str) -> list[Decimal]:
    return [
        to_decimal(record["accounts"][account]["equity"], field="equity")
        for day, record in sorted(logged.items())
        if date.fromisoformat(day) <= through
    ]


def _recorded_on(record: Mapping[str, Any]) -> date | None:
    try:
        return date.fromisoformat(str(record.get("recorded_at", ""))[:10])
    except ValueError:
        return None


def proposal_endings(audit: AuditLog, start: date, through: date) -> dict[str, str]:
    """How each proposal logged from ``start`` to ``through`` ended, by id."""

    def in_range(record: Mapping[str, Any]) -> bool:
        day = _recorded_on(record)
        return day is not None and start <= day <= through

    proposals = {
        str(p.get("proposal_id")): p
        for p in audit.events(kind=KIND_PROPOSAL)
        if in_range(p)
    }
    decisions: dict[str, tuple[str, str]] = {}
    for note in audit.events(kind=KIND_NOTE):
        decision = note.get("decision")
        if not isinstance(decision, dict) or not in_range(note):
            continue
        pid, when = str(decision.get("proposal_id")), str(decision.get("decided_at"))
        if pid not in decisions or when > decisions[pid][1]:
            decisions[pid] = (str(decision.get("decision")), when)
    filled: set[str] = set()
    sent: set[str] = set()
    for execution in audit.events(kind=KIND_EXECUTION):
        if not in_range(execution):
            continue
        pid = str(execution.get("proposal_id"))
        sent.add(pid)
        if to_decimal(execution.get("filled_quantity") or "0", field="filled_quantity") > ZERO:
            filled.add(pid)

    endings: dict[str, str] = {}
    for pid, proposal in proposals.items():
        if pid in filled:
            endings[pid] = "filled"
        elif pid in sent:
            endings[pid] = "order sent, not filled"
        elif pid in decisions and decisions[pid][0] == "accept":
            endings[pid] = "accepted, refused by the desk"
        elif pid in decisions:
            endings[pid] = "declined"
        elif proposal.get("status") == "rejected_by_risk":
            endings[pid] = "blocked by risk"
        else:
            endings[pid] = "never acted on"
    return endings


def _snapshot(config: AgentConfig) -> Mapping[str, Any]:
    try:
        return json.loads(config.shadow_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _faithful(config: AgentConfig, as_of: date, reached: bool) -> Criterion:
    name = "Faithful: every logged day matches the replay"
    snap = _snapshot(config)
    checks = (snap.get("bar") or {}).get("checks") or []
    if snap.get("through") == as_of.isoformat() and checks:
        passed, detail = checks[0].get("passed"), str(checks[0].get("detail"))
        if not reached:
            return Criterion(TOO_EARLY, name, f"{detail} so far")
        return Criterion({True: MET, False: NOT_MET}.get(passed, TOO_EARLY), name, detail)
    return Criterion(
        TOO_EARLY if not reached else NOT_JUDGED,
        name,
        f"data/shadow.json is not for the {as_of} close; run `rhca shadow` for this check",
    )


def criteria(
    config: AgentConfig, logged: Mapping[str, Mapping[str, Any]], as_of: date
) -> tuple[list[Criterion], date, str]:
    """Every exit criterion as of ``as_of``, the bar's last close, and the overall line."""
    start = _shadow(config).start.date()
    closes = close_number(start, as_of)
    read90 = nth_close(start, FIRST_READ)
    priced_by_90 = sum(1 for f in _fills(logged, min(as_of, read90)) if _priced(f))
    floor_met_by_90 = priced_by_90 >= MIN_PRICED_FILLS
    horizon = FIRST_READ if floor_met_by_90 or closes < FIRST_READ else EXTENSION
    bar_end = min(as_of, nth_close(start, horizon))
    reached = closes >= horizon
    fills = _fills(logged, bar_end)
    priced = [f for f in fills if _priced(f)]
    rows: list[Criterion] = []

    floor = f"Priced-fill floor: >= {MIN_PRICED_FILLS} paper fills at a Robinhood quote"
    if len(priced) >= MIN_PRICED_FILLS:
        rows.append(Criterion(MET, floor, f"{len(priced)} priced of {len(fills)} fills"))
    else:
        rows.append(
            Criterion(
                NOT_MET if reached else TOO_EARLY, floor,
                f"{len(priced)} priced of {len(fills)} fills by close {horizon}",
            )
        )

    read = f"Read the bar at close {horizon} ({nth_close(start, horizon)})"
    rows.append(
        Criterion(MET if reached else TOO_EARLY, read, f"close {closes} of {horizon}")
    )

    rows.append(_faithful(config, as_of, reached))

    costs = f"Costs: median Robinhood spread at fill <= {DEFAULT_ROUND_TRIP_PCT}%"
    if not priced:
        rows.append(Criterion(NOT_MET if reached else TOO_EARLY, costs, "no priced fill"))
    else:
        spreads = [to_decimal(f["spread_pct"], field="spread_pct") for f in priced]
        median = statistics.median(spreads)
        ok = median <= DEFAULT_ROUND_TRIP_PCT
        detail = (
            f"{median:.3f}% over {len(spreads)} fill(s), range {min(spreads):.3f}% to "
            f"{max(spreads):.3f}%; margin {DEFAULT_ROUND_TRIP_PCT - median:+.3f} points"
        )
        status = (MET if ok else NOT_MET) if reached else TOO_EARLY
        rows.append(Criterion(status, costs, detail + ("" if reached else " so far")))

    short = _equity(logged, bar_end, SHORT_TERM)
    in_range = (
        f"In range: breakout sleeve return >= {WORST_WINDOW_RETURN_PCT}%, "
        f"max drawdown <= {WORST_WINDOW_DRAWDOWN_PCT}%"
    )
    if not short:
        rows.append(Criterion(TOO_EARLY, in_range, "no close recorded"))
    else:
        capital = to_decimal(
            logged[max(d for d in logged if date.fromisoformat(d) <= bar_end)]["accounts"][
                SHORT_TERM
            ]["capital"],
            field="capital",
        )
        ret = (short[-1] / capital - 1) * 100 if capital > ZERO else ZERO
        drawdown = max_drawdown_pct(short)
        ok = ret >= WORST_WINDOW_RETURN_PCT and drawdown <= WORST_WINDOW_DRAWDOWN_PCT
        trades = sum(1 for f in fills if f.get("sleeve") == SHORT_TERM)
        detail = f"{pct(ret)}, drawdown {drawdown:.1f}%; {trades} breakout fill(s)"
        if not trades:
            detail += " -- vacuous, the breakout has not traded"
        status = (MET if ok else NOT_MET) if reached else TOO_EARLY
        rows.append(Criterion(status, in_range, detail))

    return rows, bar_end, _overall(rows, reached, horizon, len(priced))


def _overall(rows: Sequence[Criterion], reached: bool, horizon: int, priced: int) -> str:
    if priced < MIN_PRICED_FILLS:
        if not reached:
            return f"TOO EARLY: {priced} priced fill(s) so far; the bar is read at close {horizon}."
        if horizon == FIRST_READ:
            return "INCONCLUSIVE (no trigger) at close 90: extend once, to close 180."
        return "CLOSED, NO TRIGGER at close 180: the test never got data to speak."
    if not reached:
        return f"TOO EARLY: the bar is read at close {horizon}; the lines above are provisional."
    failed = [r.name.split(":")[0] for r in rows if r.status == NOT_MET]
    if failed:
        return f"NOT MET: {', '.join(failed)}. Per docs/roadmap.md, stop approving the split."
    if any(r.status == NOT_JUDGED for r in rows):
        return "MET on costs and in-range; faithful not judged here: run `rhca shadow`."
    return "MET: all three bar checks pass under the criteria as written."


def render(config: AgentConfig, audit: AuditLog, as_of: date) -> str:
    start = _shadow(config).start.date()
    if as_of < start:
        return f"The forward test counts from the {start} close; {as_of} is before it."
    logged = {d: r for d, r in logged_days(audit, config).items() if date.fromisoformat(d) <= as_of}
    closes = close_number(start, as_of)
    expected = [str(nth_close(start, n)) for n in range(1, closes + 1)]
    missed = [d for d in expected if d not in logged]
    fills = _fills(logged, as_of)
    priced = sum(1 for f in fills if _priced(f))
    by_sleeve = Counter(str(f.get("sleeve")) for f in fills)

    lines = [
        "=" * 72,
        f"FORWARD TEST VERDICT as of the {as_of} close  (read-only; decides nothing)",
        "=" * 72,
        f"  closes          : {closes} since {start}  |  90 at {nth_close(start, FIRST_READ)}"
        f" ({max(0, FIRST_READ - closes)} to go)  |  180 at {nth_close(start, EXTENSION)}"
        f" ({max(0, EXTENSION - closes)} to go)",
        f"  paper fills     : {len(fills)}, {priced} priced  "
        f"(long-term {by_sleeve[LONG_TERM]}, breakout {by_sleeve[SHORT_TERM]})",
    ]
    if missed:
        lines.append(
            "                    on logged closes only; a fill on a missed close is unpriced "
            "and only `rhca shadow` sees it"
        )
    split = _equity(logged, as_of, "split")
    if split:
        last = logged[max(logged)]["accounts"]
        capital = to_decimal(last["split"]["capital"], field="capital")
        hold = to_decimal(last["hold"]["equity"], field="equity")
        ret = (split[-1] / capital - 1) * 100 if capital > ZERO else ZERO
        hold_ret = (hold / capital - 1) * 100 if capital > ZERO else ZERO
        lines += [
            f"  paper P&L       : split {money(split[-1])} ({pct(ret)}, "
            f"{money(split[-1] - capital)} on {money(capital)}); hold {money(hold)} "
            f"({pct(hold_ret)})",
            f"  max drawdown    : split {max_drawdown_pct(split):.1f}%  "
            f"(over the {len(split)} logged closes)",
        ]
    else:
        lines.append("  paper P&L       : no close recorded yet")

    endings = proposal_endings(audit, start, as_of)
    counts = Counter(endings.values())
    lines.append(
        f"  proposals       : {len(endings)} since {start}"
        + (": " + ", ".join(f"{n} {k}" for k, n in counts.most_common()) if endings else "")
    )
    lines.append(
        f"  loop health     : {len(logged)} of {closes} closes logged live"
        + (f"; missed {len(missed)}: {day_ranges(missed)}" if missed else "; none missed")
    )

    rows, bar_end, overall = criteria(config, logged, as_of)
    lines += ["", f"  criteria (bar figures through the {bar_end} close):"]
    lines += [f"    [{r.status:<9}] {r.name}\n                {r.detail}" for r in rows]
    lines += ["", f"  overall: {overall}"]
    return "\n".join(lines)
