from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.api import deps
from app.schemas.idempotency import IdempotencyKeyCreate, IdempotencyKeyResponse
from app.services.idempotency import IdempotencyService

MAX_IDEMPOTENCY_KEY_LENGTH = 255

router = APIRouter()
service = IdempotencyService()


def _normalize_idempotency_key(raw_key: str) -> str:
    normalized = raw_key.strip()
    if not normalized:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Idempotency-Key header must not be blank.",
        )
    if len(normalized) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Idempotency-Key header must not exceed {MAX_IDEMPOTENCY_KEY_LENGTH} characters.",
        )
    return normalized


@router.post(
    "/financial-transaction",
    response_model=IdempotencyKeyResponse,
    status_code=status.HTTP_200_OK,
)
def process_financial_transaction(
    *,
    db: Session = Depends(deps.get_db),
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        min_length=1,
        max_length=MAX_IDEMPOTENCY_KEY_LENGTH,
        description="Unique client-generated key to guarantee idempotent financial transaction processing.",
    ),
) -> IdempotencyKeyResponse:
    """Process a financial transaction idempotently."""
    clean_key = _normalize_idempotency_key(idempotency_key)
    key_in = IdempotencyKeyCreate(
        key=clean_key,
        endpoint="/financial-transaction",
    )
    return service.process_key(db, key_in=key_in)