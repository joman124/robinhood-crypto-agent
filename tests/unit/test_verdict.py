"""``rhca verdict``: the exit criteria as of a close, from fixture history.

What these pin down: closes are counted against 90 and 180 from the start
date, missed closes are listed, records after the as-of close are ignored, each
proposal's ending comes from decisions and executions, and every criterion
reads met, not met or too early per docs/forward-test-exit-criteria.md.
"""

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from robinhood_crypto_agent import shadow as sh
from robinhood_crypto_agent import verdict as vd
from robinhood_crypto_agent.audit import (
    KIND_EXECUTION,
    KIND_NOTE,
    KIND_PROPOSAL,
    KIND_SHADOW_DAY,
    AuditLog,
)
from robinhood_crypto_agent.cli import EXIT_OK, main
from robinhood_crypto_agent.config import AgentConfig, RiskLimits, ShadowConfig

D = Decimal
START = date(2026, 9, 28)


def _config(tmp_path):
    return AgentConfig(
        watchlist=("BTC-USD",),
        data_dir=tmp_path / "data",
        risk=RiskLimits(min_notional_per_trade_usd=D(5)),
        shadow=ShadowConfig(
            start=datetime(2026, 9, 28, tzinfo=timezone.utc), symbols=("BTC-USD", "ETH-USD")
        ),
    )


def _fill(spread="1.88", sleeve="long-term"):
    return {"sleeve": sleeve, "symbol": "BTC-USD", "side": "buy", "spread_pct": spread}


def _history(audit, config, closes, *, fills=None, skip=(), short="250.00", split="490.00"):
    """``closes`` days from START, each a shadow_day; ``fills`` maps close no -> fills."""
    fills = fills or {}
    for n in range(1, closes + 1):
        if n in skip:
            continue
        audit.append(
            KIND_SHADOW_DAY,
            {
                "day": str(START + timedelta(days=n - 1)),
                "setup": sh.setup(config),
                "fills": fills.get(n, []),
                "accounts": {
                    "long-term": {"capital": "250.00", "equity": "240.00"},
                    "short-term": {"capital": "250.00", "equity": short},
                    "split": {"capital": "500.00", "equity": split},
                    "hold": {"capital": "500.00", "equity": "314.00"},
                },
            },
        )


def _snapshot(config, through, passed=True):
    config.shadow_path.parent.mkdir(parents=True, exist_ok=True)
    config.shadow_path.write_text(
        json.dumps(
            {
                "through": str(through),
                "bar": {"checks": [{"name": "Faithful", "passed": passed, "detail": "9 of 9 logged days match"}]},
            }
        ),
        encoding="utf-8",
    )


def _status(rows, prefix):
    return next(r.status for r in rows if r.name.startswith(prefix))


def test_close_numbers_match_the_sheet():
    assert vd.close_number(START, date(2026, 11, 29)) == 63
    assert vd.nth_close(START, 90) == date(2026, 12, 26)
    assert vd.nth_close(START, 180) == date(2027, 3, 26)


def test_mid_test_is_too_early_and_lists_missed_closes(tmp_path):
    config = _config(tmp_path)
    audit = AuditLog(config.audit_path)
    _history(audit, config, 63, fills={30: [_fill()], 40: [_fill(), _fill(None)], 50: [_fill()]},
             skip={42, 43, 44, 59})
    out = vd.render(config, audit, date(2026, 11, 29))
    assert "closes          : 63 since 2026-09-28" in out
    assert "(27 to go)" in out and "(117 to go)" in out
    assert "paper fills     : 4, 3 priced" in out
    assert "59 of 63 closes logged live; missed 4: 2026-11-08 to 2026-11-10, 2026-11-25" in out
    assert "split $490.00 (-2.0%, -$10.00 on $500.00)" in out
    assert "[MET      ] Priced-fill floor" in out
    assert "[TOO EARLY] Read the bar at close 90 (2026-12-26)" in out
    assert "[TOO EARLY] Costs" in out
    assert "vacuous, the breakout has not traded" in out
    assert "overall: TOO EARLY" in out


def test_records_after_the_as_of_close_are_ignored(tmp_path):
    config = _config(tmp_path)
    audit = AuditLog(config.audit_path)
    _history(audit, config, 20, fills={15: [_fill()]})
    out = vd.render(config, audit, date(2026, 10, 7))  # close 10
    assert "closes          : 10 since" in out
    assert "paper fills     : 0, 0 priced" in out
    assert "10 of 10 closes logged live; none missed" in out


def test_close_90_with_snapshot_passes_all_checks(tmp_path):
    config = _config(tmp_path)
    audit = AuditLog(config.audit_path)
    _history(audit, config, 90, fills={10: [_fill("1.85")], 20: [_fill("1.88")], 30: [_fill("1.89")]})
    _snapshot(config, date(2026, 12, 26))
    rows, bar_end, overall = vd.criteria(
        config, sh.logged_days(audit, config), date(2026, 12, 26)
    )
    assert bar_end == date(2026, 12, 26)
    assert all(r.status == vd.MET for r in rows)
    assert overall.startswith("MET")


def test_close_90_without_matching_snapshot_does_not_claim_faithful(tmp_path):
    config = _config(tmp_path)
    audit = AuditLog(config.audit_path)
    _history(audit, config, 90, fills={10: [_fill()], 20: [_fill()], 30: [_fill()]})
    _snapshot(config, date(2026, 12, 20))
    rows, _, overall = vd.criteria(config, sh.logged_days(audit, config), date(2026, 12, 26))
    assert _status(rows, "Faithful") == vd.NOT_JUDGED
    assert "rhca shadow" in overall


def test_costs_over_the_limit_fail_the_bar(tmp_path):
    config = _config(tmp_path)
    audit = AuditLog(config.audit_path)
    _history(audit, config, 90, fills={10: [_fill("1.91")], 20: [_fill("1.92")], 30: [_fill("1.88")]})
    _snapshot(config, date(2026, 12, 26))
    rows, _, overall = vd.criteria(config, sh.logged_days(audit, config), date(2026, 12, 26))
    assert _status(rows, "Costs") == vd.NOT_MET
    assert overall.startswith("NOT MET: Costs")


def test_breakout_drawdown_out_of_range_fails(tmp_path):
    config = _config(tmp_path)
    audit = AuditLog(config.audit_path)
    _history(audit, config, 90, fills={10: [_fill()], 20: [_fill()], 30: [_fill("1.88", "short-term")]},
             short="200.00")
    rows, _, _ = vd.criteria(config, sh.logged_days(audit, config), date(2026, 12, 26))
    assert _status(rows, "In range") == vd.NOT_MET  # -20% < -5.7%


def test_bar_figures_stop_at_close_90(tmp_path):
    config = _config(tmp_path)
    audit = AuditLog(config.audit_path)
    _history(audit, config, 100, fills={10: [_fill()], 20: [_fill()], 30: [_fill()], 95: [_fill("5.0")]})
    rows, bar_end, _ = vd.criteria(config, sh.logged_days(audit, config), date(2027, 1, 5))
    assert bar_end == date(2026, 12, 26)
    assert _status(rows, "Costs") == vd.MET  # the 5% fill after close 90 is not in the bar


def test_too_few_priced_fills_extends_then_closes(tmp_path):
    config = _config(tmp_path)
    audit = AuditLog(config.audit_path)
    _history(audit, config, 180, fills={10: [_fill()], 20: [_fill(None)]})
    logged = sh.logged_days(audit, config)
    _, _, at_90 = vd.criteria(config, logged, date(2026, 12, 26))
    assert at_90.startswith("TOO EARLY")  # the extension window to 180 is open
    rows, bar_end, at_180 = vd.criteria(config, logged, date(2027, 3, 26))
    assert bar_end == date(2027, 3, 26)
    assert _status(rows, "Priced-fill floor") == vd.NOT_MET
    assert at_180.startswith("CLOSED, NO TRIGGER")


def test_each_proposal_ending(tmp_path):
    config = _config(tmp_path)
    audit = AuditLog(config.audit_path)
    for pid, status in [("a", "proposed"), ("b", "proposed"), ("c", "proposed"),
                        ("d", "rejected_by_risk"), ("e", "proposed"), ("f", "proposed")]:
        audit.append(KIND_PROPOSAL, {"proposal_id": pid, "symbol": "BTC-USD", "status": status})
    audit.append(KIND_NOTE, {"decision": {"proposal_id": "a", "decision": "decline",
                                          "decided_at": "2026-12-01T00:00:00+00:00"}})
    audit.append(KIND_NOTE, {"decision": {"proposal_id": "b", "decision": "accept",
                                          "decided_at": "2026-12-01T00:00:00+00:00"}})
    audit.append(KIND_EXECUTION, {"proposal_id": "c", "filled_quantity": "0.0001"})
    audit.append(KIND_EXECUTION, {"proposal_id": "f", "filled_quantity": "0"})
    today = datetime.now(timezone.utc).date()
    endings = vd.proposal_endings(audit, START, today)
    assert endings == {
        "a": "declined",
        "b": "accepted, refused by the desk",
        "c": "filled",
        "d": "blocked by risk",
        "e": "never acted on",
        "f": "order sent, not filled",
    }
    assert vd.proposal_endings(audit, START, today - timedelta(days=1)) == {}


def test_the_command_runs_and_rejects_a_bad_date(tmp_path, capsys):
    config = _config(tmp_path)
    _history(AuditLog(config.audit_path), config, 3)
    args = ["--data-dir", str(config.data_dir), "verdict", "--as-of", "2026-09-30"]
    assert main(args) == EXIT_OK
    out = capsys.readouterr().out
    assert "FORWARD TEST VERDICT as of the 2026-09-30 close" in out
    assert main(["--data-dir", str(config.data_dir), "verdict", "--as-of", "12/26"]) != EXIT_OK
