"""Edge-case tests for outage_service (#1240) and analytics_exporter (#1241)."""
from datetime import datetime
from types import SimpleNamespace

import pytest

from app.services.analytics_exporter import AnalyticsExporter, generate_accounting_report_csv
from app.services.outage_service import OutageService


def _payment(**overrides):
    base = dict(
        id="tx-1", status="confirmed", type="sla_reward", amount=10.5,
        asset_code="USDC", asset_issuer="GISSUER", created_at=datetime(2024, 1, 1),
        confirmed_at=None, outage_id="out-1",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_list_outages_echoes_region():
    outages = OutageService().list_outages("eu-west")
    assert outages and all(o["region"] == "eu-west" for o in outages)


def test_list_outages_accepts_empty_region():
    assert OutageService().list_outages("")[0]["region"] == ""


def test_csv_includes_issuer_and_na_for_unconfirmed():
    csv_text = generate_accounting_report_csv([_payment()])
    lines = csv_text.strip().splitlines()
    assert lines[0].startswith("Transaction ID,Status")
    assert "USDC:GISSUER" in lines[1] and "N/A" in lines[1]


def test_csv_without_issuer_uses_bare_asset_code():
    row = generate_accounting_report_csv([_payment(asset_issuer=None)]).splitlines()[1]
    assert ",USDC," in row and "USDC:" not in row


def test_csv_with_no_payments_is_header_only():
    assert len(generate_accounting_report_csv([]).strip().splitlines()) == 1


def test_export_pdf_not_implemented_and_unknown_format_rejected():
    exporter = AnalyticsExporter()
    with pytest.raises(NotImplementedError):
        exporter.export("pdf", [], datetime(2024, 1, 1), datetime(2024, 1, 2))
    with pytest.raises(ValueError):
        exporter.export("xml", [], datetime(2024, 1, 1), datetime(2024, 1, 2))
