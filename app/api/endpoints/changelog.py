from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api import deps
from app.core.security import require_admin
from app.schemas.changelog import ChangelogEntryCreate, ChangelogEntryResponse
from app.services.changelog import ChangelogService

DEFAULT_CHANGELOG_LIMIT = 10
MAX_CHANGELOG_LIMIT = 100

router = APIRouter()
service = ChangelogService()


@router.get("/", response_model=list[ChangelogEntryResponse])
def get_changelog(
    limit: int = Query(
        default=DEFAULT_CHANGELOG_LIMIT,
        ge=1,
        le=MAX_CHANGELOG_LIMIT,
        description="Maximum number of changelog entries to return.",
    ),
    db: Session = Depends(deps.get_db),
) -> list[ChangelogEntryResponse]:
    """Retrieve API changelog entries for client compatibility checks."""
    return service.get_latest_changes(db, limit=limit)


@router.post(
    "/",
    response_model=ChangelogEntryResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
def add_changelog_entry(
    *,
    db: Session = Depends(deps.get_db),
    entry_in: ChangelogEntryCreate,
) -> ChangelogEntryResponse:
    """Add a new API changelog entry (Admin only)."""
    return service.add_entry(db, entry_in=entry_in)