"""Edge-case tests for payment_tasks (#1264) and sla_tasks (#1265)."""
from types import SimpleNamespace

from app.services.stellar.friendbot import FriendbotError
from app.tasks import payment_tasks
from app.tasks.sla_tasks import _bulk_sla_lock_job_id, _hash_job_payload


def test_wallet_monitor_disabled_short_circuits(monkeypatch):
    monkeypatch.setattr(payment_tasks.settings, "WALLET_BALANCE_MONITOR_ENABLED", False)
    assert payment_tasks.monitor_wallet_balances() == {"status": "disabled"}


def test_auto_fund_returns_result_dict(monkeypatch):
    async def fund(address):
        return SimpleNamespace(as_dict=lambda: {"funded": True, "address": address})

    monkeypatch.setattr(payment_tasks, "friendbot_service", SimpleNamespace(fund_if_unfunded=fund))
    assert payment_tasks._auto_fund_testnet_wallet("GABC") == {"funded": True, "address": "GABC"}


def test_auto_fund_swallows_friendbot_errors(monkeypatch):
    async def fund(address):
        raise FriendbotError(FriendbotError.REASON_DISABLED, "off")

    monkeypatch.setattr(payment_tasks, "friendbot_service", SimpleNamespace(fund_if_unfunded=fund))
    result = payment_tasks._auto_fund_testnet_wallet("GABC")
    assert result == {"funded": False, "outcome": "error", "reason": "FRIENDBOT_DISABLED"}


def test_bulk_lock_id_ignores_device_order_and_handles_missing_args():
    a = _bulk_sla_lock_job_id({"device_ids": ["d2", "d1"], "period": "2024-01"})
    b = _bulk_sla_lock_job_id({"device_ids": ["d1", "d2"], "period": "2024-01"})
    assert a == b and a.startswith("bulk_sla:") and a.endswith(":2024-01")
    assert _bulk_sla_lock_job_id({}).endswith(":")


def test_job_payload_hash_canonicalises_json_and_tolerates_bad_input():
    pretty = SimpleNamespace(payload='{ "b": 1,  "a": 2 }')
    compact = SimpleNamespace(payload='{"a":2,"b":1}')
    assert _hash_job_payload(pretty) == _hash_job_payload(compact)
    assert _hash_job_payload(SimpleNamespace(payload="  not json ")) == _hash_job_payload(
        SimpleNamespace(payload="not json")
    )
    assert len(_hash_job_payload(SimpleNamespace(payload=None))) == 64
