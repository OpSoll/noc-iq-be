"""Edge-case tests for the Soroban RPC bridge error mapper (#1248,
app/services/contracts/bridge_error_mapper.py) and sla_calculator (#1249)."""
import pytest

from app.services.contracts.bridge_error_mapper import (
    BridgeErrorCode,
    BridgeTimeoutConfig,
    http_status_for_bridge_code,
    map_bridge_error,
)
from app.services.sla.errors import InvalidMTTRError
from app.services.sla.sla_calculator import (
    compute_uptime_percentage,
    deduct_maintenance_window,
    deduplicate_outage_ids,
    sla_warning_threshold_reached,
    validate_mttr,
)


def test_soroban_errors_map_to_contract_error_and_timeouts_are_retryable():
    contract = map_bridge_error("soroban invoke failed: wasm trap")
    assert contract.code == BridgeErrorCode.CONTRACT_ERROR and contract.retryable is False
    timeout = map_bridge_error(TimeoutError("read timed out"))
    assert timeout.code == BridgeErrorCode.TIMEOUT and timeout.retryable is True
    assert map_bridge_error("???").code == BridgeErrorCode.UNKNOWN


def test_unknown_code_and_operation_fall_back():
    assert http_status_for_bridge_code("NOT_A_CODE") == 500
    assert BridgeTimeoutConfig().for_operation("unknown-op") == 30000


def test_validate_mttr_bounds_and_type():
    assert validate_mttr(0) == 0
    with pytest.raises(InvalidMTTRError):
        validate_mttr(525601)
    with pytest.raises(InvalidMTTRError):
        validate_mttr("abc")


def test_uptime_percentage_empty_window_and_clamping():
    assert compute_uptime_percentage(0, 0) == "100.0000%"
    assert compute_uptime_percentage(999, 1000) == "99.9000%"
    assert compute_uptime_percentage(5000, 1000) == "100.0000%"


def test_maintenance_deduction_never_negative_and_dedupe_keeps_order():
    assert deduct_maintenance_window(10, 25) == (0, 10)
    assert deduct_maintenance_window(10, -5) == (10, 0)
    assert deduplicate_outage_ids(["a", "b", "a"]) == (["a", "b"], ["a"])


def test_warning_threshold_boundaries():
    assert sla_warning_threshold_reached(24, 30) is True
    assert sla_warning_threshold_reached(30, 30) is False
    assert sla_warning_threshold_reached(10, 0) is False
