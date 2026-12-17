"""Edge-case tests for sla_config_service (#1250, app/services/sla/config.py) and
sla_tier_config (#1251, app/services/sla/tiers.py)."""
import pytest

from app.services.sla.config import get_config_for_severity
from app.services.sla.tiers import SLATier, classify_availability, get_tier_config


def test_config_lookup_is_case_insensitive():
    config = get_config_for_severity("CRITICAL")
    assert config.threshold_minutes == 15 and config.asset_code == "USDC"


def test_config_returns_copies_not_shared_state():
    first = get_config_for_severity("medium")
    second = get_config_for_severity("medium")
    assert first == second and first is not second


def test_unknown_severity_raises():
    with pytest.raises(ValueError):
        get_config_for_severity("catastrophic")


@pytest.mark.parametrize(
    "availability,tier",
    [(100.0, SLATier.TIER_1), (99.99, SLATier.TIER_1), (99.95, SLATier.TIER_2), (99.0, SLATier.TIER_3)],
)
def test_classify_availability_boundaries(availability, tier):
    assert classify_availability(availability) == tier


def test_availability_below_lowest_tier_raises():
    with pytest.raises(ValueError):
        classify_availability(98.99)


def test_tier_config_lookup_and_unknown_tier():
    assert get_tier_config(SLATier.TIER_2).penalty_rate == 50.0
    with pytest.raises(ValueError):
        get_tier_config("tier_9")
