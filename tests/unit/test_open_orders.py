"""Open live orders on the dashboard, and the Accept they block.

The order desk itself writes every order here, against a faked Robinhood, and
each block is checked against what the desk then does with a real accept: the
page must refuse what the desk refuses, and offer what the desk would send.
Quotes are at the 1.9% spread Robinhood shows, so a gap measured from the mid
or the bid instead of the ask would be off by about 1% and fail.
"""

import json
from decimal import Decimal

import pytest

from robinhood_crypto_agent.audit import AuditLog
from robinhood_crypto_agent.config import AgentConfig, RiskLimits
from robinhood_crypto_agent.dashboard import build_payload
from robinhood_crypto_agent.decisions import Decision, DecisionKind
from robinhood_crypto_agent.execution.desk import OrderDesk
from robinhood_crypto_agent.models import (
    ExecutionPlan,
    OrderType,
    Proposal,
    ProposalStatus,
    Quote,
    RiskDecision,
    RiskFinding,
    Side,
    Tranche,
    utcnow,
)
from robinhood_crypto_agent.store import PriceStore

D = Decimal
ETH_ASK = "1440.07"
SOL_ASK = "55.34"
WORKING = "an order for ETH-USD in the long-term sleeve is working"


def quote_at(symbol, ask):
    """A quote 1.9% wide, as Robinhood's are, with this ask."""
    mark = D(ask) / D("1.0095")
    return Quote(symbol, bid=mark * D("0.9905"), ask=D(ask), mark=mark, observed_at=utcnow())


class Broker:
    def __init__(self):
        self.asks = {"ETH-USD": ETH_ASK, "SOL-USD": SOL_ASK}
        self.orders = {}

    def best_bid_ask(self, symbols):
        return [quote_at(s, self.asks[s]) for s in symbols]

    def place_order(self, body):
        order = {
            "id": f"SECRET-{len(self.orders)}", "account_number": "SECRET-ACCOUNT",
            "symbol": body["symbol"], "side": body["side"], "state": "open",
            "average_price": None, "filled_asset_quantity": "0", "executions": [],
            "limit_order_config": body["limit_order_config"],
        }
        self.orders[order["id"]] = order
        return order

    def get_order(self, order_id):
        return self.orders[order_id]

    def becomes(self, state, filled="0", price=None):
        """Robinhood's answer for the first order from now on."""
        first = next(iter(self.orders))
        self.orders[first] = {
            **self.orders[first], "state": state, "filled_asset_quantity": filled,
            "average_price": price,
        }


class Live:
    """The audit log, the desk and the dashboard over one data folder."""

    def __init__(self, data_dir, **limits):
        self.config = AgentConfig(
            watchlist=("ETH-USD", "SOL-USD"), data_dir=data_dir, risk=RiskLimits(**limits)
        )
        self.audit = AuditLog(self.config.audit_path)
        self.store = PriceStore(self.config.price_store_path)
        self.broker = Broker()
        self.desk = OrderDesk(self.config, self.audit, self.broker)

    def propose(self, pid, symbol, quantity, *, sleeve="long-term", rule="tranche"):
        price = D(self.broker.asks[symbol])
        plan = ExecutionPlan("PROMPT", [Tranche(0, D(quantity), price, OrderType.LIMIT)], "now")
        detail = {"sleeve": sleeve, "rule": rule, "day": "2026-12-17T00:00:00+00:00"}
        self.audit.record_proposal(
            Proposal(
                proposal_id=pid, symbol=symbol, side=Side.BUY, quantity=D(quantity),
                reference_price=price, notional=D(quantity) * price, created_at=utcnow(),
                reason="under the 200-day average", plan=plan,
                risk=RiskDecision([RiskFinding("spread", True, "1.9%")]),
                status=ProposalStatus.PROPOSED, sizing_detail={"split": detail},
            ),
            {"strategy": "split", "sleeve": sleeve, "rule": rule},
        )
        return pid

    def accept(self, pid):
        [event] = self.desk.act([Decision(pid, DecisionKind.ACCEPT, utcnow())])
        return event

    def payload(self, **kwargs):
        self.store.record_quotes(self.broker.best_bid_ask(list(self.broker.asks)))
        return build_payload(self.config, audit=self.audit, store=self.store, **kwargs)

    def row(self, pid):
        return next(r for r in self.payload()["proposals"] if r["proposal_id"] == pid)


@pytest.fixture
def live(tmp_path):
    return Live(tmp_path / "data")


@pytest.fixture
def resting(live):
    """An ETH tranche placed at the ask; the ask has since risen 10%."""
    assert live.accept(live.propose("a" * 12, "ETH-USD", "0.00434")).title == "Order placed"
    live.broker.asks["ETH-USD"] = "1584.08"
    return live


def test_a_resting_order_is_shown_with_its_gap_to_the_ask(resting):
    sent = resting.payload()["open_orders"]
    [order] = sent["orders"]
    assert (order["symbol"], order["side"], order["sleeve"]) == ("ETH-USD", "buy", "long-term")
    assert order["state"] == "open"
    assert (order["limit_price"], order["quote_price"]) == ("1440.07", "1584.08")
    assert (order["quantity"], order["filled_quantity"]) == ("0.00434", "0")
    # 1440.07 / 1584.08. Against the mid it would read -8.23, the bid -7.35.
    assert order["gap_pct"] == "-9.09"
    records = resting.audit.executions_for("a" * 12)
    assert order["sent_at"] == records[0]["recorded_at"]
    assert order["status_at"] == sent["last_status_at"] == records[-1]["recorded_at"]
    assert "SECRET" not in json.dumps(sent)


def test_an_open_order_is_sent_after_its_proposal_has_left_the_rows(resting):
    resting.propose("b" * 12, "SOL-USD", "0.1")
    payload = resting.payload(limit=1)
    assert [r["proposal_id"] for r in payload["proposals"]] == ["b" * 12]
    assert [o["proposal_id"] for o in payload["open_orders"]["orders"]] == ["a" * 12]


def test_a_partly_filled_order_is_still_open_and_still_blocks(resting):
    resting.broker.becomes("partially_filled", "0.001", ETH_ASK)
    resting.desk.follow()
    [order] = resting.payload()["open_orders"]["orders"]
    assert (order["state"], order["filled_quantity"]) == ("partially_filled", "0.001")
    newer = resting.propose("b" * 12, "ETH-USD", "0.00394")
    assert WORKING in resting.row(newer)["blocker"]
    assert WORKING in resting.accept(newer).message


def test_a_working_order_blocks_the_accept_in_the_desks_words(resting):
    newer = resting.propose("b" * 12, "ETH-USD", "0.00394")
    row = resting.row(newer)
    assert row["actionable"] is False
    assert row["blocker"] == f"The order desk would refuse this: {WORKING}."
    event = resting.accept(newer)
    assert event.title == "Accept not sent" and WORKING in event.message


@pytest.mark.parametrize(
    "state, filled, price", [("filled", "0.00434", ETH_ASK), ("canceled", "0", None)]
)
def test_an_ended_order_is_not_shown_and_frees_the_accept(resting, state, filled, price):
    resting.broker.becomes(state, filled, price)
    resting.desk.follow()
    newer = resting.propose("b" * 12, "ETH-USD", "0.00394")
    sent = resting.payload()["open_orders"]
    assert sent["orders"] == []
    assert sent["last_status_at"] == resting.audit.executions_for("a" * 12)[-1]["recorded_at"]
    row = resting.row(newer)
    assert row["actionable"] is True and row["blocker"] is None
    assert resting.accept(newer).title == "Order placed"


def test_one_coins_order_does_not_block_another_coin_or_sleeve(resting):
    sol = resting.propose("b" * 12, "SOL-USD", "0.1")
    breakout = resting.propose("c" * 12, "ETH-USD", "0.004", sleeve="short-term", rule="entry")
    for pid in (sol, breakout):
        assert resting.row(pid)["actionable"] is True
        assert resting.accept(pid).title == "Order placed"


def test_a_sleeve_short_of_cash_blocks_without_sending_the_amounts(live):
    """The desk refuses it, so it is not offered; its reason quotes the
    sleeve's cash, which the dashboard never receives."""
    cash = live.config.strategy.split_long_capital
    big = live.propose("a" * 12, "ETH-USD", str((cash + 50) / D(ETH_ASK)))
    row = live.row(big)
    assert row["actionable"] is False
    assert "$" not in row["blocker"] and "rhca status" in row["blocker"]
    assert "sleeve has $" in live.accept(big).message


def test_with_no_orders_the_payload_says_so(live):
    assert live.payload()["open_orders"] == {"last_status_at": None, "orders": []}


def test_an_order_with_no_saved_quote_has_no_gap(live):
    live.accept(live.propose("a" * 12, "ETH-USD", "0.00434"))
    [order] = build_payload(live.config, audit=live.audit, store=live.store)["open_orders"]["orders"]
    assert order["limit_price"] == ETH_ASK
    assert order["quote_price"] is None and order["gap_pct"] is None
