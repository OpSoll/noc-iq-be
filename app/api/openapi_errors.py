"""Reusable OpenAPI documentation for error responses.

Documentation only: nothing in this module changes runtime behavior. Each
helper returns a dict suitable for the ``responses=`` argument of a route
decorator, so the generated OpenAPI schema carries concrete error examples.

The documented shapes mirror what the API actually returns:

* ``HTTPException`` responses (400, 401, 403, 404) use FastAPI's default
  ``{"detail": "..."}`` body.
* Request validation failures (422) use the envelope produced by
  ``app.api.validation.format_validation_errors``. The 422 examples are built
  with that same function so the documented shape cannot drift from it.
"""

from typing import Any, Dict, List, Mapping, Sequence, Tuple, Union

from pydantic import BaseModel, Field

from app.api.validation import format_validation_errors


class HTTPErrorBody(BaseModel):
    """Body returned for errors raised through ``HTTPException``."""

    detail: str = Field(..., description="Human readable error message")


class ValidationErrorDetail(BaseModel):
    """A single request validation problem."""

    loc: List[Union[str, int]] = Field(..., description="Location of the offending input, e.g. ['query', 'limit']")
    msg: str = Field(..., description="Description of what is wrong with the input")
    type: str = Field(..., description="Machine readable validation error type")


class ValidationErrorBody(BaseModel):
    """Envelope returned with HTTP 422 for request validation failures."""

    code: str = Field(..., description="Always VALIDATION_ERROR")
    message: str = Field(..., description="Always 'Request validation failed'")
    details: List[ValidationErrorDetail] = Field(..., description="One entry per validation problem")


# key -> (summary, detail message)
HTTPErrorExamples = Mapping[str, Tuple[str, str]]
# key -> (summary, list of {"loc": [...], "msg": "...", "type": "..."})
ValidationErrorExamples = Mapping[str, Tuple[str, Sequence[Mapping[str, Any]]]]


def _build(model: type, description: str, examples: Mapping[str, Tuple[str, Any]]) -> Dict[str, Any]:
    return {
        "model": model,
        "description": description,
        "content": {
            "application/json": {
                "examples": {
                    key: {"summary": summary, "value": value}
                    for key, (summary, value) in examples.items()
                }
            }
        },
    }


def http_error_response(description: str, examples: HTTPErrorExamples) -> Dict[str, Any]:
    """Document an ``HTTPException`` error response with named examples."""
    return _build(
        HTTPErrorBody,
        description,
        {key: (summary, {"detail": detail}) for key, (summary, detail) in examples.items()},
    )


def validation_error_response(description: str, examples: ValidationErrorExamples) -> Dict[str, Any]:
    """Document the 422 validation envelope with named examples."""
    return _build(
        ValidationErrorBody,
        description,
        {
            key: (summary, format_validation_errors([dict(error) for error in errors]))
            for key, (summary, errors) in examples.items()
        },
    )


def unauthorized_response() -> Dict[str, Any]:
    """401 raised by the bearer token dependency (``get_current_user``)."""
    return http_error_response(
        "Missing, malformed, or invalid bearer token",
        {
            "missing_authorization": ("No Authorization header was sent", "Missing Authorization header"),
            "invalid_scheme": ("Authorization header is not a Bearer token", "Invalid Authorization header"),
            "invalid_token": ("Token is unknown or expired", "Invalid or expired token"),
        },
    )


def forbidden_response(required_role: str) -> Dict[str, Any]:
    """403 raised by the role dependency (``require_role``)."""
    return http_error_response(
        f"Authenticated user does not have the {required_role} role",
        {
            "insufficient_role": (
                f"Caller is authenticated but lacks the {required_role} role",
                f"Insufficient permissions. Required role: {required_role}",
            ),
        },
    )
