"""Guard: OpenAPI error examples must match the real error payloads.

Issues #1208 (audit) and #1211 (transactions). Every example documented under
``responses`` is replayed against the live API and compared byte-for-byte with
the documented value, so the docs cannot drift from actual behavior.
"""

import pytest

from app.main import app

ADMIN = {"Authorization": "Bearer test-admin-token"}
ENGINEER = {"Authorization": "Bearer test-engineer-token"}

AUDIT = "/api/v1/audit"
AUDIT_TRACE = "/api/v1/audit/trace"
TX_PROVENANCE = "/api/v1/transactions/{tx_hash}/provenance"
TX_VERIFY = "/api/v1/transactions/{tx_hash}/verify"
TX_HASH = "no-such-tx-hash"
PROVENANCE_URL = TX_PROVENANCE.format(tx_hash=TX_HASH)
VERIFY_URL = TX_VERIFY.format(tx_hash=TX_HASH)
JSON_HEADER = {"Content-Type": "application/json"}

# Endpoints whose error examples are guarded: (openapi path, method).
DOCUMENTED_ENDPOINTS = [
    (AUDIT, "get"),
    (AUDIT_TRACE, "get"),
    (TX_PROVENANCE, "get"),
    (TX_VERIFY, "post"),
]

# (path, method, status, example key) -> request that reproduces it.
CASES = {
    (AUDIT, "get", 401, "missing_authorization"): {"url": AUDIT},
    (AUDIT, "get", 401, "invalid_scheme"): {"url": AUDIT, "headers": {"Authorization": "Basic abc"}},
    (AUDIT, "get", 401, "invalid_token"): {"url": AUDIT, "headers": {"Authorization": "Bearer nope"}},
    (AUDIT, "get", 403, "insufficient_role"): {"url": AUDIT, "headers": ENGINEER},
    (AUDIT, "get", 422, "limit_too_small"): {"url": f"{AUDIT}?limit=0", "headers": ADMIN},
    (AUDIT, "get", 422, "limit_too_large"): {"url": f"{AUDIT}?limit=501", "headers": ADMIN},
    (AUDIT, "get", 422, "offset_negative"): {"url": f"{AUDIT}?offset=-1", "headers": ADMIN},
    (AUDIT_TRACE, "get", 400, "missing_filter"): {"url": AUDIT_TRACE, "headers": ADMIN},
    (AUDIT_TRACE, "get", 401, "missing_authorization"): {"url": AUDIT_TRACE},
    (AUDIT_TRACE, "get", 401, "invalid_scheme"): {"url": AUDIT_TRACE, "headers": {"Authorization": "Basic abc"}},
    (AUDIT_TRACE, "get", 401, "invalid_token"): {"url": AUDIT_TRACE, "headers": {"Authorization": "Bearer nope"}},
    (AUDIT_TRACE, "get", 403, "insufficient_role"): {"url": f"{AUDIT_TRACE}?outage_id=x", "headers": ENGINEER},
    (AUDIT_TRACE, "get", 404, "chain_not_found"): {
        "url": f"{AUDIT_TRACE}?payment_id=no-such-payment",
        "headers": ADMIN,
    },
    (TX_PROVENANCE, "get", 401, "missing_authorization"): {"url": PROVENANCE_URL},
    (TX_PROVENANCE, "get", 401, "invalid_scheme"): {"url": PROVENANCE_URL, "headers": {"Authorization": "Basic abc"}},
    (TX_PROVENANCE, "get", 401, "invalid_token"): {"url": PROVENANCE_URL, "headers": {"Authorization": "Bearer nope"}},
    (TX_PROVENANCE, "get", 404, "provenance_not_found"): {"url": PROVENANCE_URL, "headers": ADMIN},
    (TX_VERIFY, "post", 401, "missing_authorization"): {"url": VERIFY_URL, "json": {}},
    (TX_VERIFY, "post", 401, "invalid_scheme"): {
        "url": VERIFY_URL,
        "json": {},
        "headers": {"Authorization": "Basic abc"},
    },
    (TX_VERIFY, "post", 401, "invalid_token"): {
        "url": VERIFY_URL,
        "json": {},
        "headers": {"Authorization": "Bearer nope"},
    },
    (TX_VERIFY, "post", 404, "provenance_not_found"): {"url": VERIFY_URL, "json": {}, "headers": ADMIN},
    (TX_VERIFY, "post", 415, "unsupported_media_type"): {"url": VERIFY_URL, "content": b"{}", "headers": ADMIN},
    (TX_VERIFY, "post", 422, "force_not_boolean"): {"url": VERIFY_URL, "json": {"force": "maybe"}, "headers": ADMIN},
    (TX_VERIFY, "post", 422, "invalid_json"): {
        "url": VERIFY_URL,
        "content": b"{bad",
        "headers": {**ADMIN, **JSON_HEADER},
    },
}


def _documented_examples(path: str, method: str):
    operation = app.openapi()["paths"][path][method]
    for status, response in operation["responses"].items():
        examples = response.get("content", {}).get("application/json", {}).get("examples", {})
        for key, example in examples.items():
            yield int(status), key, example["value"]


@pytest.mark.parametrize("path,method,status,key", sorted(CASES), ids=lambda v: str(v))
def test_documented_example_matches_live_response(client, path, method, status, key):
    documented = {(s, k): value for s, k, value in _documented_examples(path, method)}
    assert (status, key) in documented, f"{method.upper()} {path} does not document {status}/{key}"

    request = CASES[(path, method, status, key)]
    options = {name: value for name, value in request.items() if name != "url"}
    response = client.request(method.upper(), request["url"], **options)

    assert response.status_code == status
    assert response.json() == documented[(status, key)]


@pytest.mark.parametrize("path,method", DOCUMENTED_ENDPOINTS, ids=lambda v: str(v))
def test_every_documented_example_is_verified(path, method):
    """A new example must come with a replay case, otherwise it is unchecked."""
    documented = {(path, method, status, key) for status, key, _ in _documented_examples(path, method)}
    assert documented, f"{method.upper()} {path} documents no error examples"
    assert documented <= set(CASES), f"unverified examples: {sorted(documented - set(CASES))}"


def test_transactions_documents_at_least_two_endpoints_with_error_examples():
    documented_paths = {
        path
        for path, method in DOCUMENTED_ENDPOINTS
        if path.startswith("/api/v1/transactions") and list(_documented_examples(path, method))
    }
    assert len(documented_paths) >= 2


def test_audit_documents_at_least_two_endpoints_with_error_examples():
    documented_paths = {
        path
        for path, method in DOCUMENTED_ENDPOINTS
        if path.startswith(AUDIT) and list(_documented_examples(path, method))
    }
    assert len(documented_paths) >= 2
