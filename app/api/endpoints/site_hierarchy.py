from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.schemas.site_hierarchy import SiteHierarchyCreate, SiteHierarchyResponse
from app.services.site_hierarchy import SiteHierarchyService

router = APIRouter()
service = SiteHierarchyService()


def _validate_parent_site(db: Session, parent_id: object) -> None:
    parent = service.get_site_by_id(db, site_id=parent_id)
    if parent is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent site not found.",
        )


@router.post(
    "/",
    response_model=SiteHierarchyResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_201_CREATED: {"description": "Site hierarchy entry created."},
        status.HTTP_404_NOT_FOUND: {"description": "Referenced parent site does not exist."},
    },
)
def create_site_hierarchy(
    *,
    db: Session = Depends(deps.get_db),
    site_in: SiteHierarchyCreate,
) -> SiteHierarchyResponse:
    """Create a new site hierarchy entry."""
    if site_in.parent_id is not None:
        _validate_parent_site(db, site_in.parent_id)

    return service.create_site(db, site_in=site_in)