from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.api import deps
from app.schemas.readiness import ReadinessResponse
from app.services.readiness import ReadinessService

router = APIRouter()
service = ReadinessService()


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_200_OK: {"description": "Service and all required dependencies are ready."},
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "One or more dependencies are unhealthy or not yet ready.",
        },
    },
)
def check_readiness(
    response: Response,
    db: Session = Depends(deps.get_db),
) -> ReadinessResponse:
    """Detailed readiness probe exposing dependency health."""
    result = service.check_dependencies(db)
    if result.status != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result