from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas import AnalyticsResponse, SupplierIdsRequest
from app.services import analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/purchasers/{org_id}/top-suppliers", response_model=AnalyticsResponse)
def top_suppliers(
    org_id: int,
    batch_id: int,
    limit: int = Query(default=5, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return analytics.purchaser_top_suppliers(db, batch_id=batch_id, purchaser_id=org_id, limit=limit)


@router.get("/purchasers/{org_id}/frequent-bidders", response_model=AnalyticsResponse)
def frequent_bidders(
    org_id: int,
    batch_id: int,
    limit: int = Query(default=5, ge=1, le=100),
    combo_limit: int = Query(default=5, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return analytics.purchaser_frequent_bidders(
        db,
        batch_id=batch_id,
        purchaser_id=org_id,
        limit=limit,
        combo_limit=combo_limit,
    )


@router.get("/suppliers/{org_id}/co-bidders", response_model=AnalyticsResponse)
def co_bidders(
    org_id: int,
    batch_id: int,
    limit: int = Query(default=5, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return analytics.supplier_co_bidders(db, batch_id=batch_id, supplier_id=org_id, limit=limit)


@router.post("/common-purchasers", response_model=AnalyticsResponse)
def common_purchaser_list(request: SupplierIdsRequest, db: Session = Depends(get_db)):
    return analytics.common_purchasers(db, batch_id=request.batch_id, supplier_ids=request.supplier_ids)


@router.post("/joint-bids", response_model=AnalyticsResponse)
def joint_bid_list(request: SupplierIdsRequest, db: Session = Depends(get_db)):
    return analytics.joint_bids(
        db,
        batch_id=request.batch_id,
        supplier_ids=request.supplier_ids,
        page=request.page,
        size=request.size,
    )

