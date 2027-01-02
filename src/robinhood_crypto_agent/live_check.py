"""``rhca live-check``: each live order beside its paper twin.

Read-only and offline. It reads what ``rhca run`` already wrote -- the
proposals, decisions, executions and ``shadow_day`` records in the audit log,
and ``data/shadow.json`` for paper buys on closes the loop missed -- and prints
what each live order was proposed at, what it filled at, and what the paper
account paid for the same signal. It decides nothing and writes nothing.

A paper twin is the paper fill for the same coin, sleeve and side, decided on
the same daily close. The two accounts buy on their own weekly clocks, so a
live tranche can have none.

Execution records carry deltas (``execution/desk.py``), so an order's fill is
their sum, as the ledger and the daily caps read it.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Mapping

from .audit import KIND_EXECUTION, KIND_PROPOSAL, AuditLog
from .backtest import money
from .config import AgentConfig
from .errors import AgentError
from .ledger import DEAD_STATES, FINAL_STATES, split_info
from .numeric import ZERO, format_decimal, opt_decimal, to_decimal
from .shadow import _price_text, _shadow, logged_days, setup
from .verdict import proposal_endings

#: Coin, sleeve, side and the daily close decided on.
Signal = tuple[str, str, str, str]

#: A signal is proposed afresh each hour under a new id: how it ended is the
#: furthest any of them got, in this order (``verdict.proposal_endings``).
ENDINGS = (
    "filled",
    "order sent, not filled",
    "accepted, refused by the desk",
    "declined",
    "never acted on",
    "blocked by risk",
)
NO_PROPOSAL = "no live proposal"
CENT = Decimal("0.01")


@dataclass
class LiveOrder:
    """One order, summed from its execution records."""

    proposal_id: str
    symbol: str
    side: str
    requested: Decimal
    sent_at: str
    #: The ask when proposed (the bid, for a sell); ``None`` if not in the log.
    proposed: Decimal | None
    signal: Signal | None
    state: str = ""
    filled: Decimal = ZERO
    notional: Decimal = ZERO
    records: int = 0
    #: Robinhood's average over the whole order, from the latest fill record.
    average: Decimal | None = None
    #: The limit price sent; ``None`` for a market order, or if not in the log.
    limit: Decimal | None = None
    #: When the latest record was logged. The desk logs changes only, so this
    #: is when the state or the fill last changed, not when it was last read.
    status_at: str = ""

    @property
    def sent_on(self) -> str:
        return self.sent_at[:10]

    @property
    def resting(self) -> bool:
        return self.state not in FINAL_STATES

    @property
    def price(self) -> Decimal | None:
        """The price filled. The recorded dollars are rounded to the cent, which
        is 0.1% of a $6 order, so Robinhood's own average is used where it
        agrees with them."""
        if self.filled <= ZERO:
            return None
        if self.average and abs(self.average * self.filled - self.notional) <= CENT * self.records:
            return self.average
        return self.notional / self.filled if self.notional > ZERO else None

    @property
    def dollars(self) -> Decimal:
        """What it moved; at the proposed price if the dollars were not
        recorded, as the ledger values it."""
        return self.notional if self.notional > ZERO else self.filled * (self.proposed or ZERO)

    def worse_than(self, reference: Decimal | None) -> Decimal | None:
        """How much worse a unit filled than ``reference``: a buy that paid
        more or a sell that got less is positive."""
        if self.price is None or not reference:
            return None
        return self.price - reference if self.side == "buy" else reference - self.price


@dataclass(frozen=True)
class Paper:
    """The paper account's fill for one signal."""

    dollars: Decimal
    #: Spread included. ``None`` when ``rhca run`` missed the close.
    price: Decimal | None
    ask: Decimal | None


def live_orders(audit: AuditLog, proposals: Mapping[str, Mapping[str, Any]]) -> list[LiveOrder]:
    """Every order sent, oldest first. Each tranche of a staged plan is its own."""
    orders: dict[tuple[str, int], LiveOrder] = {}
    for record in audit.events(kind=KIND_EXECUTION):
        proposal_id = str(record.get("proposal_id", ""))
        key = (proposal_id, record.get("tranche_index") or 0)
        order = orders.get(key)
        if order is None:
            proposal = proposals.get(proposal_id, {})
            order = orders[key] = LiveOrder(
                proposal_id=proposal_id,
                symbol=str(record.get("symbol", "")),
                side=str(record.get("side", "")),
                requested=to_decimal(record.get("requested_quantity") or 0),
                sent_at=str(record.get("recorded_at", "")),
                proposed=opt_decimal(proposal.get("reference_price")),
                signal=_signal(proposal),
            )
        order.state = str(record.get("state", "")).lower()
        order.status_at = str(record.get("recorded_at", ""))
        order.limit = order.limit or _limit(record.get("raw_response"))
        filled = to_decimal(record.get("filled_quantity") or 0, field="filled_quantity")
        if order.state in DEAD_STATES or filled <= ZERO:
            continue
        order.filled += filled
        order.notional += to_decimal(record.get("notional") or 0, field="notional")
        order.records += 1
        order.average = _average(record.get("raw_response"))
    return list(orders.values())


def _average(raw: Any) -> Decimal | None:
    try:
        return opt_decimal(raw.get("average_price")) if isinstance(raw, dict) else None
    except AgentError:
        return None


def _limit(raw: Any) -> Decimal | None:
    """The limit in the request the desk sent, or in Robinhood's answer."""
    if not isinstance(raw, dict):
        return None
    order = raw.get("request") if isinstance(raw.get("request"), dict) else raw
    terms = order.get("limit_order_config")
    try:
        return opt_decimal(terms.get("limit_price")) if isinstance(terms, dict) else None
    except AgentError:
        return None


def _signal(proposal: Mapping[str, Any]) -> Signal | None:
    info = split_info(dict(proposal))
    if info is None:
        return None
    return (info.symbol, info.sleeve, info.side.value, info.day.date().isoformat())


def paper_fills(config: AgentConfig, audit: AuditLog) -> dict[Signal, Paper]:
    """Every paper fill, by signal: the logged ones, and the buys on closes
    ``rhca run`` missed, which only its snapshot has."""
    logged = logged_days(audit, config)
    fills: dict[Signal, Paper] = {}
    for day, record in logged.items():
        for fill in record.get("fills") or []:
            dollars = to_decimal(fill["dollars"], field="dollars")
            quantity = to_decimal(fill["quantity"], field="quantity")
            fills[(fill["symbol"], fill["sleeve"], fill["side"], day)] = Paper(
                dollars,
                dollars / quantity if quantity > ZERO else None,
                opt_decimal(fill.get("ask")),
            )
    for row in _snapshot_buys(config):
        if row["day"] not in logged:
            fills[(row["symbol"], row["sleeve"], "buy", row["day"])] = Paper(
                to_decimal(row["cost"], field="cost"), None, None
            )
    return fills


def _snapshot_buys(config: AgentConfig) -> list[dict[str, Any]]:
    try:
        snapshot = json.loads(config.shadow_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as exc:
        raise AgentError(f"cannot read {config.shadow_path}: {exc}") from exc
    return snapshot.get("what_if") or [] if snapshot.get("setup") == setup(config) else []


def _signal_endings(
    proposals: Mapping[str, Mapping[str, Any]], audit: AuditLog, start: date
) -> dict[Signal, str]:
    endings: dict[Signal, str] = {}
    for proposal_id, ending in proposal_endings(audit, start, date.max).items():
        signal = _signal(proposals[proposal_id])
        if signal is not None:
            endings[signal] = min(ending, endings.get(signal, ending), key=ENDINGS.index)
    return endings


def _gap(each: Decimal | None, reference: Decimal | None, quantity: Decimal) -> str:
    if each is None or not reference:
        return "not known"
    return f"{each / reference * 100:+.2f}% ({_fine(each * quantity)})"


def _fine(value: Decimal) -> str:
    """Signed dollars to a hundredth of a cent: a gap on a $6 order is cents."""
    return f"{'-' if value < 0 else '+'}${abs(value):.4f}"


def _order_lines(order: LiveOrder, paper: Paper | None) -> list[str]:
    quote = "ask" if order.side == "buy" else "bid"
    lines = [
        f"  {order.proposal_id}  {order.sent_on}  {order.side} {order.symbol}  [{order.state}]",
        f"    size     : {format_decimal(order.filled)} of {format_decimal(order.requested)} filled"
        + (f", {money(order.dollars)}" if order.filled > ZERO else ""),
        f"    proposed : {quote} {_price_text(order.proposed) or 'not in the log'}",
    ]
    if order.filled > ZERO:
        lines.append(
            f"    filled   : {_price_text(order.price) or 'price not recorded'}, gap "
            + _gap(order.worse_than(order.proposed), order.proposed, order.filled)
        )
    else:
        lines.append("    filled   : nothing" + (" yet, resting" if order.resting else ""))
    if paper is None:
        return lines + ["    paper    : no paper twin"]
    if paper.price is None:
        return lines + [
            f"    paper    : {money(paper.dollars)}, price not logged (rhca run missed that close)"
        ]
    line = f"    paper    : {_price_text(paper.price)}, {money(paper.dollars)}"
    if paper.ask is not None:
        line += f" (Robinhood's ask then {_price_text(paper.ask)})"
    if order.price is not None:
        line += "; live against paper " + _gap(
            order.worse_than(paper.price), paper.price, order.filled
        )
    return lines + [line]


def _average_gap(pairs: list[tuple[LiveOrder, Decimal | None]]) -> str:
    """The plain mean of each fill's gap to its reference, and the dollars in all."""
    known = [(o, each, ref) for o, ref in pairs if ref and (each := o.worse_than(ref)) is not None]
    if not known:
        return "none to compare"
    mean = sum((each / ref * 100 for _, each, ref in known), ZERO) / len(known)
    total = sum((each * o.filled for o, each, _ in known), ZERO)
    return f"{mean:+.2f}% a fill, {_fine(total)} in all, over {len(known)} fill(s)"


def _untaken_lines(
    paper: Mapping[Signal, Paper], endings: Mapping[Signal, str], orders: list[LiveOrder]
) -> list[str]:
    buys = {s: p for s, p in paper.items() if s[2] == "buy"}
    # An order sent is the owner taking it, whether or not it filled.
    sent = {o.signal for o in orders}
    untaken = {s: p for s, p in buys.items() if s not in sent}
    why = Counter(endings.get(s, NO_PROPOSAL) for s in untaken)
    dollars = sum((p.dollars for p in untaken.values()), ZERO)
    lines = [
        f"  paper buys not taken : {len(untaken)} of {len(buys)}, {money(dollars)} on paper"
        + (" (" + ", ".join(f"{n} {k}" for k, n in why.most_common()) + ")" if why else "")
    ]
    first = min((o.signal[3] for o in orders if o.signal), default=None)
    if first is not None:
        since = sum(1 for s in untaken if s[3] >= first)
        lines.append(
            f"{'':25}{since} of them since the {first} close, the first you took live"
        )
    return lines


def render(config: AgentConfig, audit: AuditLog) -> str:
    start = _shadow(config).start.date()
    proposals = {str(p.get("proposal_id")): p for p in audit.events(kind=KIND_PROPOSAL)}
    orders = live_orders(audit, proposals)
    paper = paper_fills(config, audit)
    twins = {id(o): paper.get(o.signal) if o.signal else None for o in orders}
    fills = [o for o in orders if o.filled > ZERO]
    resting = [o for o in orders if o.resting]

    lines = [
        "=" * 72,
        "LIVE AGAINST PAPER  (read-only; from the log, not from Robinhood)",
        "=" * 72,
    ]
    if not fills:
        lines.append("  No live fills yet.")
    for order in orders:
        lines += ["", *_order_lines(order, twins[id(order)])]

    lines += ["", "  totals"]
    bought = sum((o.dollars for o in fills if o.side == "buy"), ZERO)
    lines.append(f"  live money in        : {money(bought)}")
    if any(o.side == "sell" for o in fills):
        sold = sum((o.dollars for o in fills if o.side == "sell"), ZERO)
        lines.append(f"  live money out       : {money(sold)}")
    partial = sum(1 for o in fills if o.filled < o.requested)
    lines.append(
        f"  fills                : {len(fills)}"
        + (f", {partial} of them partial" if partial else "")
    )
    if fills:
        matched = [(o, t.price) for o in fills if (t := twins[id(o)]) is not None]
        lines += [
            f"  average gap          : {_average_gap([(o, o.proposed) for o in fills])}",
            f"  average against paper: {_average_gap(matched)}",
        ]
    held = sum(((o.requested - o.filled) * (o.proposed or ZERO) for o in resting), ZERO)
    lines.append(
        f"  orders still resting : {len(resting)}"
        + (f", {money(held)} not yet filled" if resting else "")
    )
    lines += _untaken_lines(paper, _signal_endings(proposals, audit, start), orders)
    lines += [
        "",
        "  Gap: price filled against the price proposed; + is worse for you. A paper twin",
        "  is the paper fill for the same coin, sleeve and side on the same daily close.",
    ]
    return "\n".join(lines)
