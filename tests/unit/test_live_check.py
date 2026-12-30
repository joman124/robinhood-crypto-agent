"""``rhca live-check``: each live order beside its paper twin, from fixture history.

The fills are written by the order desk itself, following a faked Robinhood
order, so a partial fill is in the log exactly as the desk records it: as
deltas. Quotes are at the 1.9% spread Robinhood shows, so a gap measured from
the mid or the bid instead of the ask would be off by about 1% and fail here.
"""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from robinhood_crypto_agent import audit as audit_mod
from robinhood_crypto_agent import live_check as lc
from robinhood_crypto_agent import shadow as sh
from robinhood_crypto_agent.audit import (
    KIND_EXECUTION,
    KIND_NOTE,
    KIND_PROPOSAL,
    KIND_SHADOW_DAY,
    AuditLog,
)
from robinhood_crypto_agent.cli import EXIT_OK, main
from robinhood_crypto_agent.config import AgentConfig, RiskLimits, ShadowConfig
from robinhood_crypto_agent.execution import desk as desk_mod
from robinhood_crypto_agent.execution.desk import OrderDesk
from robinhood_crypto_agent.execution.orders import client_order_id
from robinhood_crypto_agent.files import write_json_atomic

D = Decimal
NOW = datetime(2026, 12, 28, 0, 10, tzinfo=timezone.utc)
DAY = "2026-12-27"
#: close (the mid), bid, ask: 1.9% apart. Paper pays the close plus half of it.
QUOTES = {
    "BTC-USD": ("80000", "79240", "80760"),
    "ETH-USD": ("2000", "1981", "2019"),
    "SOL-USD": ("100", "99.05", "100.95"),
    "XRP-USD": ("1", "0.9905", "1.0095"),
}
FULL, PART, REST, DECLINED = "a" * 12, "b" * 12, "c" * 12, "d" * 12


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(audit_mod, "utcnow", lambda: NOW)
    monkeypatch.setattr(desk_mod, "utcnow", lambda: NOW)


@pytest.fixture
def config(tmp_path):
    return AgentConfig(
        watchlist=tuple(QUOTES),
        data_dir=tmp_path / "data",
        risk=RiskLimits(min_notional_per_trade_usd=D(5)),
        shadow=ShadowConfig(
            start=datetime(2026, 9, 28, tzinfo=timezone.utc), symbols=tuple(QUOTES)
        ),
    )


@pytest.fixture
def audit(config):
    return AuditLog(config.audit_path)


def propose(audit, pid, symbol, quantity, *, day=DAY, side="buy", sleeve="long-term"):
    _, bid, ask = QUOTES[symbol]
    price = ask if side == "buy" else bid
    rule = "tranche" if sleeve == "long-term" else "stop"
    audit.append(
        KIND_PROPOSAL,
        {
            "strategy": "split", "proposal_id": pid, "symbol": symbol, "side": side,
            "quantity": quantity, "reference_price": price, "status": "proposed",
            "notional": str(D(quantity) * D(price)),
            "proposal": {
                "sizing_detail": {
                    "split": {"sleeve": sleeve, "rule": rule, "day": f"{day}T00:00:00+00:00"}
                }
            },
        },
    )


def follow(config, audit, pid, *rows):
    """The desk's records for one sent order as Robinhood answers with each
    ``(state, filled so far, average price so far)`` in turn."""
    [proposal] = [p for p in audit.events(kind=KIND_PROPOSAL) if p["proposal_id"] == pid]
    audit.append(
        KIND_EXECUTION,
        {
            "proposal_id": pid, "symbol": proposal["symbol"], "side": proposal["side"],
            "requested_quantity": proposal["quantity"], "filled_quantity": "0", "notional": "0",
            "order_id": None, "state": "submitting", "ref_id": client_order_id(pid),
            "tranche_index": 0,
        },
    )
    for state, filled, average in rows:
        row = {
            "id": f"order-{pid}", "symbol": proposal["symbol"], "side": proposal["side"],
            "state": state, "average_price": average, "filled_asset_quantity": filled,
            "executions": [],
        }

        class Broker:
            def find_order(self, *args, answer=row, **kwargs):
                return answer

            def get_order(self, order_id, answer=row):
                return answer if order_id == answer["id"] else {**answer, "state": "open"}

        # Only this order: the desk also reads back every other one still open.
        desk = OrderDesk(config, audit, Broker())
        desk._follow_one(desk._sent()[pid])


def paper(symbol, *, side="buy", sleeve="long-term", dollars="6.25"):
    close, bid, ask = QUOTES[symbol]
    price = D(close) * (D("1.0095") if side == "buy" else D("0.9905"))
    return {
        "sleeve": sleeve, "symbol": symbol, "side": side, "dollars": dollars,
        "quantity": str(D(dollars) / price), "close": close, "bid": bid, "ask": ask,
        "spread_pct": "1.9",
    }


def shadow_day(audit, config, *fills, day=DAY):
    audit.append(KIND_SHADOW_DAY, {"day": day, "setup": sh.setup(config), "fills": list(fills)})


def history(config, audit):
    """A full fill, a partial fill, a resting order with no twin, a declined proposal."""
    shadow_day(audit, config, paper("BTC-USD"), paper("ETH-USD"), paper("XRP-USD"))
    propose(audit, FULL, "BTC-USD", "0.00007738")
    propose(audit, PART, "ETH-USD", "0.00309")
    propose(audit, REST, "SOL-USD", "0.06191")
    propose(audit, DECLINED, "XRP-USD", "6.191")
    follow(config, audit, FULL, ("open", "0", None), ("filled", "0.00007738", "80600"))
    follow(
        config, audit, PART,
        ("open", "0", None),
        ("partially_filled", "0.001", "2010"),
        ("partially_filled", "0.002", "2015"),
    )
    follow(config, audit, REST, ("open", "0", None))
    audit.append(
        KIND_NOTE,
        {
            "decision": {
                "proposal_id": DECLINED, "decision": "decline",
                "decided_at": "2026-12-28T00:05:00+00:00",
            }
        },
    )


def block(out, pid):
    """The lines printed for one order."""
    return out.split(f"  {pid}  ")[1].split("\n\n")[0]


def test_a_full_fill_reads_its_gap_from_the_ask_and_its_paper_twin(config, audit):
    history(config, audit)
    text = block(lc.render(config, audit), FULL)
    assert "buy BTC-USD  [filled]" in text
    assert "0.00007738 of 0.00007738 filled, $6.24" in text
    assert "ask 80760" in text
    # 80600 against 80760, at Robinhood's average and not the rounded dollars.
    assert "80600, gap -0.20% (-$0.0124)" in text
    assert "paper    : 80760, $6.25 (Robinhood's ask then 80760)" in text


def test_a_partial_fill_is_the_sum_of_the_desks_deltas(config, audit):
    history(config, audit)
    deltas = [r["filled_quantity"] for r in audit.executions_for(PART)]
    assert deltas == ["0", "0", "0.001", "0.001"]
    out = lc.render(config, audit)
    text = block(out, PART)
    assert "0.002 of 0.00309 filled, $4.03" in text
    assert "2015, gap -0.20% (-$0.0080)" in text
    assert "fills                : 2, 1 of them partial" in out


def test_a_resting_order_and_one_with_no_twin(config, audit):
    history(config, audit)
    out = lc.render(config, audit)
    text = block(out, REST)
    assert "[open]" in text and "nothing yet, resting" in text and "no paper twin" in text
    # The whole SOL order, and what is left of the ETH one.
    assert "orders still resting : 2, $8.45 not yet filled" in out


def test_totals_match_their_rows(config, audit):
    history(config, audit)
    out = lc.render(config, audit)
    assert "live money in        : $10.27" in out  # 6.24 + 4.03
    assert "average gap          : -0.20% a fill, -$0.0204 in all, over 2 fill(s)" in out


def test_a_declined_proposal_is_a_paper_buy_not_taken(config, audit):
    history(config, audit)
    out = lc.render(config, audit)
    assert f"  {DECLINED}  " not in out  # no order, so no row
    assert "paper buys not taken : 1 of 3, $6.25 on paper (1 declined)" in out


def test_no_fills_says_so_and_exits_cleanly_writing_nothing(config, audit, capsys):
    assert main(["--data-dir", str(config.data_dir), "live-check"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "No live fills yet." in out and "fills                : 0" in out
    assert not config.audit_path.exists()

    propose(audit, REST, "SOL-USD", "0.06191")
    follow(config, audit, REST, ("open", "0", None))
    before = config.audit_path.read_bytes()
    assert main(["--data-dir", str(config.data_dir), "live-check"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "No live fills yet." in out and "orders still resting : 1" in out
    assert config.audit_path.read_bytes() == before


def test_a_canceled_or_refused_order_is_not_resting(config, audit):
    propose(audit, FULL, "BTC-USD", "0.00007738")
    propose(audit, PART, "ETH-USD", "0.00309")
    follow(config, audit, FULL, ("open", "0", None), ("canceled", "0", None))
    # A dead order that had filled some: the desk books the fill on its own first.
    follow(config, audit, PART, ("open", "0", None), ("failed", "0.001", "2010"))
    out = lc.render(config, audit)
    assert "orders still resting : 0" in out
    assert "live money in        : $2.01" in out


def test_a_paper_fill_on_another_close_is_not_a_twin(config, audit):
    shadow_day(audit, config, paper("BTC-USD"), day="2026-12-24")
    propose(audit, FULL, "BTC-USD", "0.00007738")
    follow(config, audit, FULL, ("filled", "0.00007738", "80600"))
    out = lc.render(config, audit)
    assert "no paper twin" in block(out, FULL)
    assert "paper buys not taken : 1 of 1, $6.25 on paper (1 no live proposal)" in out
    assert "0 of them since the 2026-12-27 close" in out


def test_a_missed_close_takes_its_paper_buy_from_the_snapshot(config, audit):
    buy = {"day": DAY, "sleeve": "long-term", "symbol": "BTC-USD", "cost": "6.25"}
    config.data_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(config.shadow_path, {"setup": sh.setup(config), "what_if": [buy]})
    propose(audit, FULL, "BTC-USD", "0.00007738")
    follow(config, audit, FULL, ("filled", "0.00007738", "80600"))
    out = lc.render(config, audit)
    assert "$6.25, price not logged (rhca run missed that close)" in block(out, FULL)
    assert "average against paper: none to compare" in out
    assert "paper buys not taken : 0 of 1" in out


def test_a_sell_that_got_less_than_the_bid_is_worse(config, audit):
    shadow_day(audit, config, paper("BTC-USD", side="sell", sleeve="short-term"))
    propose(audit, FULL, "BTC-USD", "0.0001", side="sell", sleeve="short-term")
    follow(config, audit, FULL, ("filled", "0.0001", "79000"))
    out = lc.render(config, audit)
    assert "bid 79240" in out and "79000, gap +0.30% (+$0.0240)" in out
    assert "live money in        : $0.00" in out and "live money out       : $7.90" in out


def test_a_fill_with_no_dollars_or_proposal_is_shown_not_guessed(config, audit):
    audit.append(
        KIND_EXECUTION,
        {"proposal_id": "e" * 12, "symbol": "BTC-USD", "side": "buy",
         "requested_quantity": "0.0001", "filled_quantity": "0.0001", "state": "filled"},
    )
    out = lc.render(config, audit)
    assert "ask not in the log" in out
    assert "price not recorded, gap not known" in out
    assert "average gap          : none to compare" in out
