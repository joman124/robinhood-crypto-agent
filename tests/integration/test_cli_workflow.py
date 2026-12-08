"""End-to-end CLI tests over the whole ingest -> analyze -> approve -> record loop.

These run entirely offline against JSON fixtures shaped like real MCP responses.
That is the architectural claim being tested: the decision path, the risk
limits, and the audit trail are all exercisable without an account.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
import yaml

from robinhood_crypto_agent import cli as cli_mod
from robinhood_crypto_agent.audit import AuditLog
from robinhood_crypto_agent.cli import EXIT_BLOCKED, EXIT_ERROR, EXIT_OK, main
from robinhood_crypto_agent.daily import latest_close
from robinhood_crypto_agent.decisions import Decision, DecisionKind
from robinhood_crypto_agent.execution.kill_switch import KillSwitch
from robinhood_crypto_agent.ledger import split_info
from robinhood_crypto_agent.models import ExecutionRecord, Side, utcnow
from tests.conftest import FakeCoinbaseDaily


def envelope(results, **extra):
    return {"data": {"results": results, **extra}, "guide": "ignored"}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """A config dir, a data dir, and fixture files shaped like MCP responses."""
    monkeypatch.setenv("RHCA_RHS_ACCOUNT_NUMBER", "123456789")
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "agent.yaml").write_text(
        yaml.safe_dump(
            {"execution_mode": "propose_only", "watchlist": ["BTC-USD", "ETH-USD"]}
        )
    )
    (config_dir / "risk_limits.yaml").write_text(
        yaml.safe_dump(
            {
                "limits": {
                    "max_notional_per_trade_usd": 250,
                    "max_daily_notional_usd": 1000,
                    "max_daily_loss_usd": 200,
                    "min_notional_per_trade_usd": 5,
                    "max_spread_pct": 0.75,
                }
            }
        )
    )
    (config_dir / "strategy.yaml").write_text(
        yaml.safe_dump({"strategy": {"split_capital": 500, "split_long_pct": 50}})
    )
    data_dir = tmp_path / "data"

    now = datetime.now(timezone.utc)
    hour = now.replace(minute=0, second=0, microsecond=0)
    price = 60000.0
    bars = []
    # A steady climb, then two closes 3% lower each: 5.9% under the high,
    # still above the one-day average -- the ladder's $5 step.
    for index in range(80):
        start = hour - timedelta(hours=80 - index)
        close = price * (1.01 if index < 78 else 0.97)
        bars.append(
            {
                "start": start.isoformat(),
                "open": f"{price:.2f}",
                "high": f"{max(price, close) * 1.002:.2f}",
                "low": f"{min(price, close) * 0.998:.2f}",
                "close": f"{close:.2f}",
            }
        )
        price = close

    # Coinbase's daily closes, as the split reads them: BTC climbs for months
    # and closes 5% over its 20-day high on the last close -- a breakout --
    # at the price quoted below. ETH goes nowhere.
    climb = [price / 1.05 / 1.001 ** (239 - i) for i in range(239)]
    monkeypatch.setattr(
        "robinhood_crypto_agent.daily.fetch_coinbase_history",
        FakeCoinbaseDaily(
            {"BTC-USD": [*climb, price], "ETH-USD": [3000] * 240}, last=latest_close(now)
        ),
    )

    files = {
        "bars.json": bars,
        "quotes.json": envelope(
            [
                {
                    "symbol": "BTCUSD",
                    "bid_price": f"{price * 0.999:.2f}",
                    "ask_price": f"{price * 1.001:.2f}",
                    "mark_price": f"{price:.2f}",
                    "open_price": f"{price * 0.98:.2f}",
                    "updated_at": now.isoformat(),
                }
            ]
        ),
        "wide_quotes.json": envelope(
            [
                {
                    "symbol": "BTCUSD",
                    "bid_price": f"{price * 0.985:.2f}",
                    "ask_price": f"{price * 1.015:.2f}",
                    "mark_price": f"{price:.2f}",
                    "updated_at": now.isoformat(),
                }
            ]
        ),
        "moved_quotes.json": envelope(
            [
                {
                    "symbol": "BTCUSD",
                    "bid_price": f"{price * 1.029:.2f}",
                    "ask_price": f"{price * 1.031:.2f}",
                    "mark_price": f"{price * 1.03:.2f}",
                    "updated_at": now.isoformat(),
                }
            ]
        ),
        "pairs.json": envelope(
            [
                {
                    "id": "pair-1",
                    "symbol": "BTC-USD",
                    "tradability": "tradable",
                    "min_order_size": "0.000001",
                    "max_order_size": "100",
                    "min_order_quantity_increment": "0.00000001",
                    "min_order_price_increment": "0.01",
                    "market_orders_only": False,
                    "halted": False,
                    "halted_regions": [],
                }
            ]
        ),
        "accounts.json": envelope(
            [{"account_number": "RH12345678", "rhs_account_number": "123456789"}]
        ),
        "portfolio.json": envelope([{"total_market_value": "12500.00"}]),
    }
    for name, payload in files.items():
        (tmp_path / name).write_text(json.dumps(payload))

    class Workspace:
        def __init__(self):
            self.root = tmp_path
            self.config_dir = config_dir
            self.data_dir = data_dir
            self.reference_price = price

        def run(self, *args):
            return main(
                ["--config-dir", str(config_dir), "--data-dir", str(data_dir), *args]
            )

        def path(self, name):
            return str(tmp_path / name)

        def bootstrap(self):
            assert self.run("ingest", "accounts", "-f", self.path("accounts.json")) == EXIT_OK
            assert self.run("ingest", "pairs", "-f", self.path("pairs.json")) == EXIT_OK
            assert self.run("ingest", "portfolio", "-f", self.path("portfolio.json")) == EXIT_OK
            assert self.run("ingest", "quotes", "-f", self.path("quotes.json")) == EXIT_OK
            assert self.run("import-history", "BTC-USD", "-f", self.path("bars.json")) == EXIT_OK

        def first_proposal_id(self, capsys):
            capsys.readouterr()
            self.run("analyze", "--json")
            payload = json.loads(capsys.readouterr().out)
            assert payload["proposals"], "expected at least one proposal"
            return payload["proposals"][0]["proposal_id"]

        @property
        def audit(self):
            return AuditLog(self.data_dir / "audit_log.jsonl")

    return Workspace()


def test_status_on_an_empty_workspace_reports_no_history(workspace, capsys):
    assert workspace.run("status") == EXIT_OK
    out = capsys.readouterr().out
    assert "propose_only" in out
    assert "kill switch: released" in out
    assert "no observations recorded" in out
    assert "split          : $250.00 long-term (buy low) + $250.00 short-term (breakout)" in out
    assert "long-term    : cash $250.00 of $250.00" in out
    assert "short-term   : cash $250.00 of $250.00" in out


def test_analyze_without_quotes_fails_with_guidance(workspace, capsys):
    assert workspace.run("analyze") == EXIT_ERROR
    assert "ingest quotes" in capsys.readouterr().err


def test_analyze_explains_symbols_it_skipped(workspace, capsys):
    workspace.bootstrap()
    workspace.run("analyze")
    out = capsys.readouterr().out
    assert "NO PROPOSAL" in out
    assert "ETH-USD" in out and "short-term: no breakout" in out


def test_full_happy_path(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)

    assert workspace.run("plan-order", proposal_id) == EXIT_OK
    plan_output = capsys.readouterr().out
    assert "preview_crypto_order" in plan_output
    assert '"rhs_account_number": "123456789"' in plan_output

    assert (
        workspace.run(
            "approve",
            proposal_id,
            "--approval",
            f"approved, execute {proposal_id}",
            "--quote",
            workspace.path("quotes.json"),
        )
        == EXIT_OK
    )
    approve_output = capsys.readouterr().out
    assert "place_crypto_order" in approve_output
    assert '"ref_id"' in approve_output

    payload = json.loads(
        approve_output[approve_output.index("{") : approve_output.rindex("}") + 1]
    )
    response = envelope(
        [
            {
                "id": "ord-1",
                "symbol": "BTC-USD",
                "side": payload["side"],
                "state": "filled",
                "quantity": payload["quantity"],
                "average_price": payload["limit_price"],
                "ref_id": payload["ref_id"],
                "executions": [{"quantity": payload["quantity"]}],
            }
        ]
    )
    (workspace.root / "response.json").write_text(json.dumps(response))

    assert (
        workspace.run(
            "record-execution", proposal_id, "--tranche", "0", "-f", workspace.path("response.json")
        )
        == EXIT_OK
    )
    assert "filled" in capsys.readouterr().out

    activity = workspace.audit.daily_activity()
    assert activity.execution_count == 1
    assert activity.executed_notional > Decimal("0")

    # The fill opens the short-term position: status shows it, and the entry
    # is not proposed again -- the rule now watches its stop.
    assert workspace.run("status") == EXIT_OK
    status = capsys.readouterr().out
    assert "short-term   : cash $2" in status and "BTC-USD    : holding" in status
    assert workspace.run("analyze") == EXIT_BLOCKED
    out = capsys.readouterr().out
    assert "short-term: holding" in out and "stop at" in out


def test_vague_approval_is_refused(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    assert (
        workspace.run(
            "approve", proposal_id, "--approval", "looks good to me",
            "--quote", workspace.path("quotes.json"),
        )
        == EXIT_ERROR
    )
    assert "is not approval" in capsys.readouterr().err


def test_price_drift_refuses_a_stale_proposal(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    assert (
        workspace.run(
            "approve", proposal_id, "--approval", f"execute {proposal_id}",
            "--quote", workspace.path("moved_quotes.json"),
        )
        == EXIT_ERROR
    )
    assert "price has moved" in capsys.readouterr().err


def _approve(workspace, proposal_id):
    return workspace.run(
        "approve", proposal_id, "--approval", f"execute {proposal_id}",
        "--quote", workspace.path("quotes.json"),
    )


def test_approve_refuses_a_superseded_split_proposal(workspace, capsys):
    """The desk's superseded check, on the terminal path too (PR #43 section 4)."""
    workspace.bootstrap()
    old_id = workspace.first_proposal_id(capsys)
    audit = workspace.audit
    record = {k: v for k, v in audit.find_proposal(old_id).items() if k not in ("kind", "recorded_at")}
    split = {**record, "strategy": "split", "sleeve": "long_term", "rule": "tranche"}
    audit.append("proposal", split)
    audit.append("proposal", {**split, "proposal_id": "f" * 12})

    assert _approve(workspace, old_id) == EXIT_ERROR
    assert f"superseded by {'f' * 12}" in capsys.readouterr().err


def test_approve_refuses_a_proposal_past_the_desks_age_limit(workspace, capsys, monkeypatch):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    later = cli_mod.utcnow() + timedelta(minutes=76)
    monkeypatch.setattr(cli_mod, "utcnow", lambda: later)

    assert _approve(workspace, proposal_id) == EXIT_ERROR
    assert "past the 75 the order desk allows" in capsys.readouterr().err


def test_approve_still_takes_the_newest_fresh_proposal(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    assert _approve(workspace, proposal_id) == EXIT_OK


# -- the desk's refusals, on `rhca approve` (t399) ---------------------------
#
# Each approves against a quote at the spread Robinhood really quotes (the
# ``wide_quote`` fixture's 1.9% of the mark), with the ask where the proposal
# priced it -- so the drift gate passes and only the check under test refuses.


def _approve_wide(workspace, proposal_id, *, age=timedelta(0)):
    ask = Decimal(f"{workspace.reference_price * 1.001:.2f}")
    mark = ask / Decimal("1.0095")
    payload = envelope(
        [
            {
                "symbol": "BTCUSD",
                "bid_price": f"{ask - mark * Decimal('0.019'):.2f}",
                "ask_price": f"{ask}",
                "mark_price": f"{mark:.2f}",
                "updated_at": (datetime.now(timezone.utc) - age).isoformat(),
            }
        ]
    )
    path = workspace.root / "wide_spread_quotes.json"
    path.write_text(json.dumps(payload))
    return workspace.run(
        "approve", proposal_id, "--approval", f"execute {proposal_id}", "--quote", str(path)
    )


def _execution(proposal_id, *, state, notional, symbol="BTC-USD"):
    return ExecutionRecord(
        proposal_id=proposal_id,
        symbol=symbol,
        side=Side.BUY,
        recorded_at=utcnow(),
        requested_quantity=Decimal("0.001"),
        filled_quantity=Decimal("0.001") if state == "filled" else Decimal(0),
        notional=notional,
        order_id="order-1",
        state=state,
        ref_id="ref-1",
        tranche_index=0,
        overridden=False,
        raw_response={},
    )


def test_wide_spread_quote_alone_does_not_refuse(workspace, capsys):
    """The baseline the refusals below are measured from."""
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    assert _approve_wide(workspace, proposal_id) == EXIT_OK


def test_approve_refuses_superseded_at_a_wide_spread(workspace, capsys):
    workspace.bootstrap()
    old_id = workspace.first_proposal_id(capsys)
    record = workspace.audit.find_proposal(old_id)
    newer = {k: v for k, v in record.items() if k not in ("kind", "recorded_at")}
    workspace.audit.append("proposal", {**newer, "proposal_id": "e" * 12})

    assert _approve_wide(workspace, old_id) == EXIT_ERROR
    assert f"superseded by {'e' * 12}" in capsys.readouterr().err


def test_approve_refuses_an_old_proposal_at_a_wide_spread(workspace, capsys, monkeypatch):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    later = cli_mod.utcnow() + timedelta(minutes=76)
    monkeypatch.setattr(cli_mod, "utcnow", lambda: later)

    assert _approve_wide(workspace, proposal_id) == EXIT_ERROR
    assert "past the 75 the order desk allows" in capsys.readouterr().err


def test_approve_refuses_a_proposal_declined_on_the_dashboard(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    decline = Decision(proposal_id, DecisionKind.DECLINE, utcnow())
    workspace.audit.append("note", {"message": "dashboard decision", "decision": decline.to_dict()})

    assert _approve_wide(workspace, proposal_id) == EXIT_ERROR
    assert "declined on the dashboard" in capsys.readouterr().err


def test_a_later_accept_on_the_dashboard_lifts_the_decline(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    now = utcnow()
    for kind, at in ((DecisionKind.DECLINE, now - timedelta(minutes=2)), (DecisionKind.ACCEPT, now)):
        decision = Decision(proposal_id, kind, at)
        workspace.audit.append("note", {"message": "dashboard decision", "decision": decision.to_dict()})

    assert _approve_wide(workspace, proposal_id) == EXIT_OK


def test_approve_refuses_a_stale_quote(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    config = cli_mod.load_config(workspace.config_dir, data_dir=workspace.data_dir)
    stale = timedelta(seconds=config.risk.max_quote_age_seconds + 60)

    assert _approve_wide(workspace, proposal_id, age=stale) == EXIT_ERROR
    err = capsys.readouterr().err
    assert f"(limit {config.risk.max_quote_age_seconds}s)" in err and "Re-fetch" in err


def test_approve_refuses_a_buy_past_its_sleeves_cash(workspace, capsys):
    """Another coin's fill in the same sleeve spent its cash. The gate alone
    never sees that: it checks only this proposal's own fills."""
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    record = workspace.audit.find_proposal(proposal_id)
    assert split_info(record) is not None
    other = {k: v for k, v in record.items() if k not in ("kind", "recorded_at")}
    workspace.audit.append("proposal", {**other, "proposal_id": "c" * 12, "symbol": "ETH-USD"})
    workspace.audit.record_execution(
        _execution("c" * 12, state="filled", notional=Decimal("250"), symbol="ETH-USD")
    )

    assert _approve_wide(workspace, proposal_id) == EXIT_ERROR
    assert "sleeve has $0.00" in capsys.readouterr().err


def test_approve_refuses_a_buy_past_the_daily_cap(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    workspace.audit.record_execution(
        _execution("d" * 12, state="filled", notional=Decimal("999"))
    )

    assert _approve_wide(workspace, proposal_id) == EXIT_ERROR
    assert "daily cap" in capsys.readouterr().err


def test_kill_switch_blocks_approval_then_releases(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)

    assert workspace.run("kill-switch", "on", "--reason", "testing") == EXIT_OK
    assert (
        workspace.run(
            "approve", proposal_id, "--approval", f"execute {proposal_id}",
            "--quote", workspace.path("quotes.json"),
        )
        == EXIT_ERROR
    )
    assert "ENGAGED" in capsys.readouterr().err

    assert workspace.run("kill-switch", "off") == EXIT_OK
    capsys.readouterr()
    assert (
        workspace.run(
            "approve", proposal_id, "--approval", f"execute {proposal_id}",
            "--quote", workspace.path("quotes.json"),
        )
        == EXIT_OK
    )


def test_wide_spread_blocks_the_proposal(workspace, capsys):
    """A 3% market-maker spread must not become a tradable proposal."""
    workspace.bootstrap()
    assert workspace.run("ingest", "quotes", "-f", workspace.path("wide_quotes.json")) == EXIT_OK
    capsys.readouterr()
    assert workspace.run("analyze") == EXIT_BLOCKED
    out = capsys.readouterr().out
    assert "[FAIL] spread" in out
    assert "BLOCKED BY RISK" in out


def test_daily_loss_cap_auto_engages_the_kill_switch(workspace, capsys):
    workspace.bootstrap()
    assert workspace.run("record-pnl", "--amount", "-250") == EXIT_OK
    assert "kill switch engaged automatically" in capsys.readouterr().out
    assert KillSwitch(workspace.data_dir / "KILL_SWITCH").engaged


def test_risk_rejected_proposals_are_still_logged(workspace, capsys):
    """The record of what was blocked is the evidence the controls work."""
    workspace.bootstrap()
    workspace.run("ingest", "quotes", "-f", workspace.path("wide_quotes.json"))
    capsys.readouterr()
    workspace.run("analyze")
    proposals = [
        event for event in workspace.audit.events(kind="proposal")
        if not event["risk_passed"]
    ]
    assert proposals
    assert "spread" in proposals[-1]["risk_failures"]


def test_audit_command_reports_a_proposal_and_its_fills(workspace, capsys):
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)
    assert workspace.run("audit", "--proposal-id", proposal_id) == EXIT_OK
    out = capsys.readouterr().out
    assert proposal_id in out
    assert "0 execution(s) recorded" in out


def test_unknown_proposal_id_is_reported(workspace, capsys):
    workspace.bootstrap()
    assert workspace.run("plan-order", "deadbeefcafe") == EXIT_ERROR
    assert "no proposal deadbeefcafe" in capsys.readouterr().err


def test_validate_order_accepts_and_rejects(workspace, capsys, tmp_path):
    good = tmp_path / "good.json"
    good.write_text(
        json.dumps(
            {
                "rhs_account_number": "123456789",
                "symbol": "BTC-USD",
                "side": "buy",
                "type": "market",
                "dollar_amount": "100",
            }
        )
    )
    assert workspace.run("validate-order", "-f", str(good)) == EXIT_OK
    assert "valid" in capsys.readouterr().out

    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {
                "rhs_account_number": "RH123",
                "symbol": "BTC-USD",
                "side": "buy",
                "type": "market",
                "dollar_amount": "100",
            }
        )
    )
    assert workspace.run("validate-order", "-f", str(bad)) == EXIT_ERROR
    assert "numeric account number" in capsys.readouterr().err


def test_describe_tools_flags_the_mutating_ones(workspace, capsys):
    assert workspace.run("describe-tools") == EXIT_OK
    out = capsys.readouterr().out
    assert "!! MUTATING  place_crypto_order" in out
    assert "read-only  get_crypto_quotes" in out


def test_malformed_json_input_is_reported(workspace, capsys, tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    assert workspace.run("ingest", "quotes", "-f", str(broken)) == EXIT_ERROR
    assert "not valid JSON" in capsys.readouterr().err


def test_missing_input_file_is_reported(workspace, capsys):
    assert workspace.run("ingest", "quotes", "-f", "/nope/absent.json") == EXIT_ERROR
    assert "does not exist" in capsys.readouterr().err


#: get_portfolio for the Agentic account, trimmed from a live response
#: (values changed). No "results" list: the data object is the portfolio.
LIVE_PORTFOLIO = {
    "data": {
        "total_value": "512.40",
        "crypto_value": "172.40",
        "cash": "340.00",
        "currency": "USD",
        "buying_power": {"buying_power": "680.0000", "display_currency": "USD"},
        "crypto_buying_power": {"buying_power": "340.0000"},
    },
    "guide": "ignored",
}


def test_ingest_portfolio_reads_the_live_shape_and_crypto_buying_power(
    workspace, capsys, tmp_path
):
    from robinhood_crypto_agent.store import StateCache

    path = tmp_path / "live_portfolio.json"
    path.write_text(json.dumps(LIVE_PORTFOLIO))
    assert workspace.run("ingest", "portfolio", "-f", str(path)) == EXIT_OK
    assert "crypto buying power $340.00" in capsys.readouterr().out

    state = StateCache(workspace.data_dir / "market_state.json")
    assert state.portfolio_value() == Decimal("512.40")
    # Not the top-level figure: crypto is cash-only, and that one can include margin.
    assert state.crypto_buying_power() == Decimal("340.0000")

    # Robinhood omits crypto_buying_power when unavailable: keep the last one.
    data = {k: v for k, v in LIVE_PORTFOLIO["data"].items() if k != "crypto_buying_power"}
    path.write_text(json.dumps({"data": data}))
    assert workspace.run("ingest", "portfolio", "-f", str(path)) == EXIT_OK
    assert "cached one is unchanged" in capsys.readouterr().err
    assert state.crypto_buying_power() == Decimal("340.0000")


@pytest.mark.parametrize(
    "encoding",
    ["utf-8", "utf-8-sig", "utf-16"],  # plain; Notepad's BOM; Windows PowerShell 5.1's `>`
)
def test_ingest_reads_a_hand_saved_response_in_any_windows_encoding(
    workspace, capsys, tmp_path, encoding
):
    from robinhood_crypto_agent.cli import _read_json

    guide = "Use crypto buying power — not the top-level figure."
    text = json.dumps({**LIVE_PORTFOLIO, "guide": guide}, ensure_ascii=False)
    path = tmp_path / "saved.json"
    path.write_bytes(text.encode(encoding))
    assert _read_json(str(path))["guide"] == guide  # no cp1252 mojibake
    assert workspace.run("ingest", "portfolio", "-f", str(path)) == EXIT_OK
    assert "crypto buying power $340.00" in capsys.readouterr().out


def test_a_code_page_file_is_refused_with_a_hint_to_save_as_utf8(workspace, capsys, tmp_path):
    text = json.dumps({**LIVE_PORTFOLIO, "guide": "a — b"}, ensure_ascii=False)
    path = tmp_path / "ansi.json"
    path.write_bytes(text.encode("cp1252"))  # Notepad's "ANSI"
    assert workspace.run("ingest", "portfolio", "-f", str(path)) == EXIT_ERROR
    assert "save it as UTF-8" in capsys.readouterr().err


def test_ingest_accounts_caches_the_account_the_agent_can_trade(workspace, capsys, tmp_path):
    from robinhood_crypto_agent.store import StateCache

    path = tmp_path / "live_accounts.json"
    path.write_text(
        json.dumps(
            {
                "data": {
                    "accounts": [
                        {"account_number": "5AB12345", "rhs_account_number": "111111111",
                         "is_default": True, "agentic_allowed": False},
                        {"account_number": "222222222", "rhs_account_number": "222222222",
                         "nickname": "Agentic", "agentic_allowed": True},
                    ]
                }
            }
        )
    )
    assert workspace.run("ingest", "accounts", "-f", str(path)) == EXIT_OK
    out = capsys.readouterr().out
    assert "rhs_account_number (for order tools): 222222222" in out
    assert "cached the one this agent can trade" in out
    cached = StateCache(workspace.data_dir / "market_state.json").account()
    assert cached.rhs_account_number == "222222222"

    # Naming the default account anyway caches it, with a warning.
    assert (
        workspace.run(
            "ingest", "accounts", "--rhs-account-number", "111111111", "-f", str(path)
        )
        == EXIT_OK
    )
    assert "cannot trade this account" in capsys.readouterr().err


def test_status_names_the_account_the_api_key_reads(workspace, capsys, monkeypatch):
    heartbeat = {
        "mode": "shadow",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "last_cycle_at": datetime.now(timezone.utc).isoformat(),
        "robinhood_account": "****1977",
    }
    workspace.data_dir.mkdir(parents=True, exist_ok=True)
    (workspace.data_dir / "heartbeat.json").write_text(json.dumps(heartbeat))

    monkeypatch.setenv("RHCA_CRYPTO_ACCOUNT", "1977")
    assert workspace.run("status") == EXIT_OK
    out = capsys.readouterr().out
    assert "API key reads crypto account ****1977 (matches the pin)" in out
    assert "crypto_buying_power: never ingested" in out

    monkeypatch.setenv("RHCA_CRYPTO_ACCOUNT", "3958")
    workspace.run("status")
    assert "DOES NOT MATCH the pinned ****3958" in capsys.readouterr().out


def test_the_account_number_in_dotenv_reaches_every_command(workspace, capsys, monkeypatch):
    """plan-order, approve and status need RHCA_RHS_ACCOUNT_NUMBER as much as
    run does. It lives in .env, which only run used to load in time."""
    monkeypatch.delenv("RHCA_RHS_ACCOUNT_NUMBER")  # restored at teardown
    (workspace.root / ".env").write_text("RHCA_RHS_ACCOUNT_NUMBER=986352052\n")
    workspace.bootstrap()
    proposal_id = workspace.first_proposal_id(capsys)

    monkeypatch.delenv("RHCA_RHS_ACCOUNT_NUMBER", raising=False)  # each command loads it
    assert workspace.run("plan-order", proposal_id) == EXIT_OK
    assert '"rhs_account_number": "986352052"' in capsys.readouterr().out

    monkeypatch.delenv("RHCA_RHS_ACCOUNT_NUMBER", raising=False)
    assert workspace.run("status") == EXIT_OK
    out = capsys.readouterr().out
    assert "rhs_account_number 986352052" in out
    assert "NOT CONFIGURED" not in out
