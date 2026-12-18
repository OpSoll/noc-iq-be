"""Query parameter bounds for the jobs list endpoints.

Locks the min/max/invalid behavior of ``limit`` (shared ``app.api.pagination``
constraint: 1..200, default 50) on every jobs list endpoint, plus the enum
filters on ``GET /jobs``. Out-of-range or unparseable values must be rejected
with the standard 422 VALIDATION_ERROR envelope pointing at the parameter.
"""

import pytest

from app.models.job import JobStatus, JobType

JOBS = "/api/v1/jobs"
ADMIN = {"Authorization": "Bearer test-admin-token"}
ENGINEER = {"Authorization": "Bearer test-engineer-token"}

LIMIT_MIN = 1
LIMIT_MAX = 200

# (path, headers with the role the endpoint requires)
LIST_ENDPOINTS = [
    pytest.param(JOBS, ENGINEER, id="list_jobs"),
    pytest.param(f"{JOBS}/dead-letter", ADMIN, id="dead_letter"),
    pytest.param(f"{JOBS}/quarantined", ADMIN, id="quarantined"),
]

INVALID_LIMITS = [
    pytest.param(str(LIMIT_MIN - 1), "greater_than_equal", id="zero"),
    pytest.param("-1", "greater_than_equal", id="negative"),
    pytest.param(str(LIMIT_MAX + 1), "less_than_equal", id="above_max"),
    pytest.param("100000", "less_than_equal", id="far_above_max"),
    pytest.param("abc", "int_parsing", id="not_a_number"),
    pytest.param("1.5", "int_parsing", id="fractional"),
    pytest.param("", "int_parsing", id="empty"),
]


def _assert_validation_error(response, param: str, error_type: str) -> None:
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["message"] == "Request validation failed"
    problems = [d for d in body["details"] if d["loc"] == ["query", param]]
    assert problems, f"no validation detail for query.{param}: {body['details']}"
    assert problems[0]["type"] == error_type


@pytest.mark.parametrize("path,headers", LIST_ENDPOINTS)
@pytest.mark.parametrize("limit", [LIMIT_MIN, LIMIT_MAX], ids=["min", "max"])
def test_limit_accepts_inclusive_bounds(client, path, headers, limit):
    response = client.get(path, params={"limit": limit}, headers=headers)

    assert response.status_code == 200, response.text
    assert isinstance(response.json(), list)
    assert len(response.json()) <= limit


@pytest.mark.parametrize("path,headers", LIST_ENDPOINTS)
def test_limit_is_optional(client, path, headers):
    response = client.get(path, headers=headers)

    assert response.status_code == 200, response.text
    assert isinstance(response.json(), list)


@pytest.mark.parametrize("path,headers", LIST_ENDPOINTS)
@pytest.mark.parametrize("value,error_type", INVALID_LIMITS)
def test_limit_rejects_out_of_range_and_invalid_values(client, path, headers, value, error_type):
    response = client.get(f"{path}?limit={value}", headers=headers)

    _assert_validation_error(response, "limit", error_type)


@pytest.mark.parametrize("path,headers", LIST_ENDPOINTS)
def test_limit_bounds_are_published_in_openapi(client, path, headers):
    """The documented schema must advertise the same bounds that are enforced."""
    operation = client.app.openapi()["paths"][path]["get"]
    limit_param = next(p for p in operation["parameters"] if p["name"] == "limit")

    assert limit_param["in"] == "query"
    assert limit_param["required"] is False
    assert limit_param["schema"]["minimum"] == LIMIT_MIN
    assert limit_param["schema"]["maximum"] == LIMIT_MAX


@pytest.mark.parametrize("status", [s.value for s in JobStatus])
def test_list_jobs_accepts_every_status_filter(client, status):
    response = client.get(JOBS, params={"status": status}, headers=ENGINEER)

    assert response.status_code == 200, response.text
    assert all(job["status"] == status for job in response.json())


@pytest.mark.parametrize("job_type", [t.value for t in JobType])
def test_list_jobs_accepts_every_job_type_filter(client, job_type):
    response = client.get(JOBS, params={"job_type": job_type}, headers=ENGINEER)

    assert response.status_code == 200, response.text
    assert all(job["job_type"] == job_type for job in response.json())


@pytest.mark.parametrize(
    "param,value",
    [
        ("status", "bogus"),
        ("status", "SUCCESS"),
        ("status", ""),
        ("job_type", "bogus"),
        ("job_type", "SLA_COMPUTATION"),
        ("job_type", ""),
    ],
)
def test_list_jobs_rejects_unknown_enum_filters(client, param, value):
    response = client.get(f"{JOBS}?{param}={value}", headers=ENGINEER)

    _assert_validation_error(response, param, "enum")
