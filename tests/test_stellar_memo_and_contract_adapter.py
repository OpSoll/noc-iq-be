"""Edge-case tests for the Stellar client memo helpers (#1246) and the local
contract adapter, app/services/contracts/sla_adapter.py (#1247)."""
import pytest

from app.models.payment import RetryClass
from app.services.contracts.sla_adapter import check_blockchain_payment_status, classify_error
from app.services.stellar.memo import (
    MemoMismatchError,
    MemoValidationError,
    build_sla_memo,
    parse_sla_result_id,
    verify_sla_result_id,
    verify_transaction_memo,
)


def test_build_memo_picks_id_for_numeric_and_text_otherwise():
    assert build_sla_memo("42").memo_type == "id"
    memo = build_sla_memo("abc-1")
    assert memo.memo_type == "text" and memo.text == "SLA:abc-1"


def test_build_memo_rejects_empty_and_too_long_ids():
    with pytest.raises(MemoValidationError):
        build_sla_memo("  ")
    with pytest.raises(MemoValidationError):
        build_sla_memo("x" * 30)


def test_parse_and_verify_round_trip_and_mismatch():
    memo = build_sla_memo("r-7")
    tx = {"memo_type": "text", "memo": "SLA:r-7"}
    assert parse_sla_result_id("SLA:r-7") == "r-7" and parse_sla_result_id("hello") is None
    assert verify_sla_result_id(tx, "r-7") is True
    with pytest.raises(MemoMismatchError):
        verify_transaction_memo({"memo_type": "text", "memo": "SLA:other"}, memo)
    with pytest.raises(MemoMismatchError):
        verify_transaction_memo({}, memo)


@pytest.mark.parametrize(
    "message,expected",
    [
        ("Connection reset by peer", RetryClass.network),
        ("HTTP 429 Too Many Requests", RetryClass.rate_limit),
        ("Invalid asset", RetryClass.semantic),
        ("something odd", RetryClass.unknown),
    ],
)
def test_classify_error(message, expected):
    assert classify_error(Exception(message)) == expected


def test_local_payment_status_lookup_returns_none():
    assert check_blockchain_payment_status("tx-unknown") is None
