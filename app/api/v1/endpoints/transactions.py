from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.tx_provenance import (
    TxProvenanceResponse,
    TxVerifyRequest,
    TxVerifyResponse,
)
from app.services.tx_provenance import TxProvenanceService
from app.core.security import get_current_user
from app.api.openapi_errors import (
    http_error_response,
    unauthorized_response,
    validation_error_response,
)

router = APIRouter()


def _provenance_not_found_response():
    return http_error_response(
        "No provenance record exists for the transaction hash",
        {
            "provenance_not_found": (
                "Unknown transaction hash",
                "Transaction provenance not found",
            ),
        },
    )


@router.get(
    "/{tx_hash}/provenance",
    response_model=TxProvenanceResponse,
    responses={
        401: unauthorized_response(),
        404: _provenance_not_found_response(),
    },
)
def get_tx_provenance(
    tx_hash: str,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    svc = TxProvenanceService(db)
    provenance = svc.get_status(tx_hash)
    if not provenance:
        raise HTTPException(status_code=404, detail="Transaction provenance not found")
    return TxProvenanceResponse(
        tx_hash=provenance.tx_hash,
        network=provenance.network,
        status=provenance.status,
        submitted_at=provenance.submitted_at,
        confirmed_at=provenance.confirmed_at,
        verified_at=provenance.verified_at,
        block_number=provenance.block_number,
    )


@router.post(
    "/{tx_hash}/verify",
    response_model=TxVerifyResponse,
    responses={
        401: unauthorized_response(),
        404: _provenance_not_found_response(),
        415: http_error_response(
            "Request body is not sent as application/json",
            {
                "unsupported_media_type": (
                    "Content-Type header is missing or is not application/json",
                    "Unsupported Media Type. Expected one of: application/json.",
                ),
            },
        ),
        422: validation_error_response(
            "Request body failed validation",
            {
                "force_not_boolean": (
                    "force cannot be interpreted as a boolean",
                    [{"loc": ["body", "force"], "msg": "Input should be a valid boolean, unable to interpret input",
                      "type": "bool_parsing"}],
                ),
                "invalid_json": (
                    "Body is not valid JSON",
                    [{"loc": ["body", 1], "msg": "JSON decode error", "type": "json_invalid"}],
                ),
            },
        ),
    },
)
def verify_tx(
    tx_hash: str,
    payload: TxVerifyRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    svc = TxProvenanceService(db)
    provenance = svc.get_status(tx_hash)
    if not provenance:
        raise HTTPException(status_code=404, detail="Transaction provenance not found")

    if provenance.status == "verified" and not payload.force:
        return TxVerifyResponse(
            tx_hash=tx_hash,
            status="verified",
            verified_at=provenance.verified_at,
            message="Transaction already verified",
        )

    updated = svc.verify(tx_hash)
    return TxVerifyResponse(
        tx_hash=tx_hash,
        status=updated.status,
        verified_at=updated.verified_at,
        message="Transaction verification completed",
    )
