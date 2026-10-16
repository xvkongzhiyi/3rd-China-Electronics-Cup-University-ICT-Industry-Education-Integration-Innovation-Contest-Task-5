from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from app.core.config import get_settings
from pathlib import Path
import json
from app.parsers.registry import resolve_visual_path
from app.extraction.normalizer import yuan_text
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.database import get_db
from app.models import (
    Award,
    DocumentFragment,
    LineItem,
    Organization,
    OrganizationAlias,
    ProcurementPackage,
    Project,
    SourceDocument,
)

router = APIRouter(tags=["resources"])


@router.get("/items")
def list_items(
    batch_id: int,
    q: str | None = None,
    category: str | None = None,
    brand: str | None = None,
    package: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    conditions = [Project.batch_id == batch_id]
    if q:
        conditions.append(LineItem.raw_name.ilike(f"%{q}%"))
    if category:
        conditions.append(LineItem.category.ilike(f"%{category}%"))
    if brand:
        conditions.append(LineItem.brand_raw.ilike(f"%{brand}%"))
    if package:
        conditions.append(
            or_(
                ProcurementPackage.package_key.ilike(f"%{package}%"),
                ProcurementPackage.raw_name.ilike(f"%{package}%"),
            )
        )

    base = (
        select(LineItem, ProcurementPackage, Project)
        .join(ProcurementPackage, ProcurementPackage.id == LineItem.package_id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(*conditions)
    )
    total = db.scalar(
        select(func.count())
        .select_from(LineItem)
        .join(ProcurementPackage, ProcurementPackage.id == LineItem.package_id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(*conditions)
    ) or 0
    rows = db.execute(
        base.order_by(Project.id, ProcurementPackage.id, LineItem.id).offset((page - 1) * size).limit(size)
    ).all()
    return {
        "batch_id": batch_id,
        "page": page,
        "size": size,
        "total": total,
        "items": [
            {
                "id": item.id,
                "project_id": project_row.id,
                "project_name": project_row.raw_name,
                "package_id": package_row.id,
                "package_key": package_row.package_key,
                "product_service_name": item.raw_name,
                "category": item.category,
                "brand": item.brand_raw,
                "model": item.model_raw,
                "unit_price_fen": item.unit_price_fen,
                "unit_price_yuan": yuan_text(item.unit_price_raw,item.price_amount_unit),
                "quantity": item.quantity_raw,
                "total_price_fen": item.total_price_fen,
                "total_price_yuan": yuan_text(item.amount_raw,item.price_amount_unit),
                "record_type": item.record_type,
            }
            for item, package_row, project_row in rows
        ],
    }


@router.get("/items/{item_id}")
def get_item(item_id: int, db: Session = Depends(get_db)):
    row = db.execute(
        select(LineItem, ProcurementPackage, Project)
        .join(ProcurementPackage, ProcurementPackage.id == LineItem.package_id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(LineItem.id == item_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="标的不存在")
    item, package_row, project_row = row
    return {
        "batch_id": project_row.batch_id,
        "id": item.id,
        "project": {"id": project_row.id, "source_uuid": project_row.source_uuid, "name": project_row.raw_name},
        "package": {"id": package_row.id, "key": package_row.package_key, "name": package_row.raw_name},
        "fields": {
            "product_service_name": item.raw_name,
            "category": item.category,
            "brand": item.brand_raw,
            "model": item.model_raw,
            "unit_price_fen": item.unit_price_fen,
            "unit_price_raw": item.unit_price_raw,
            "unit_price_yuan": yuan_text(item.unit_price_raw,item.price_amount_unit),
            "quantity_value": item.quantity_value,
            "quantity_unit": item.quantity_unit,
            "quantity_raw": item.quantity_raw,
            "total_price_fen": item.total_price_fen,
            "total_price_yuan": yuan_text(item.amount_raw,item.price_amount_unit),
            "amount_raw": item.amount_raw,
        },
        "record_type": item.record_type,
        "evidence_id": item.evidence_id,
    }


@router.get("/projects")
def list_projects(
    batch_id: int,
    q: str | None = None,
    purchaser: str | None = None,
    supplier: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
):
    purchaser_org = aliased(Organization)
    conditions = [Project.batch_id == batch_id]
    if q:
        conditions.append(Project.raw_name.ilike(f"%{q}%"))
    if purchaser:
        conditions.append(purchaser_org.canonical_name.ilike(f"%{purchaser}%"))
    if supplier:
        supplier_org = aliased(Organization)
        project_ids = (
            select(ProcurementPackage.project_id)
            .join(Award, Award.package_id == ProcurementPackage.id)
            .join(supplier_org, supplier_org.id == Award.supplier_org_id)
            .where(supplier_org.canonical_name.ilike(f"%{supplier}%"))
        )
        conditions.append(Project.id.in_(project_ids))

    base = (
        select(Project, purchaser_org.canonical_name)
        .outerjoin(purchaser_org, purchaser_org.id == Project.purchaser_org_id)
        .where(*conditions)
    )
    total = db.scalar(
        select(func.count())
        .select_from(Project)
        .outerjoin(purchaser_org, purchaser_org.id == Project.purchaser_org_id)
        .where(*conditions)
    ) or 0
    rows = db.execute(base.order_by(Project.id).offset((page - 1) * size).limit(size)).all()
    return {
        "batch_id": batch_id,
        "page": page,
        "size": size,
        "total": total,
        "items": [
            {
                "id": project.id,
                "source_uuid": project.source_uuid,
                "name": project.raw_name,
                "purchaser_id": project.purchaser_org_id,
                "purchaser_name": purchaser_name,
                "notice_type": project.notice_type,
            }
            for project, purchaser_name in rows
        ],
    }


@router.get("/organizations/suggest")
def suggest_organizations(
    batch_id: int,
    q: str = Query(min_length=1, max_length=200),
    type: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    alias_org_ids = select(OrganizationAlias.organization_id).where(OrganizationAlias.normalized_name.ilike(f"%{q}%"))
    conditions = [
        Organization.batch_id == batch_id,
        or_(Organization.canonical_name.ilike(f"%{q}%"), Organization.id.in_(alias_org_ids)),
    ]
    if type:
        conditions.append(Organization.org_type == type)
    organizations = db.scalars(
        select(Organization).where(*conditions).order_by(Organization.canonical_name).limit(limit)
    ).all()
    return {
        "batch_id": batch_id,
        "items": [
            {"id": organization.id, "name": organization.canonical_name, "type": organization.org_type}
            for organization in organizations
        ],
    }


@router.get("/evidence/{fragment_id}")
def get_evidence(fragment_id: int, db: Session = Depends(get_db)):
    fragment = db.get(DocumentFragment, fragment_id)
    if fragment is None:
        raise HTTPException(status_code=404, detail="证据不存在")
    document = db.get(SourceDocument, fragment.document_id)
    bbox=fragment.bbox_json
    metadata={}
    try:
        metadata=json.loads(bbox or '{}')
        if isinstance(metadata,dict) and metadata.get('visual'):
            bbox=json.dumps({'visual':True,'source_name':metadata.get('source_name')},ensure_ascii=False)
    except ValueError:pass
    return {
        "id": fragment.id,
        "document_id": fragment.document_id,
        "batch_id": document.batch_id,
        "source_uuid": document.source_uuid,
        "filename": document.filename,
        "source_kind": document.kind,
        "page_no": fragment.page_no,
        "dom_path": fragment.dom_path,
        "table_no": fragment.table_no,
        "row_no": fragment.row_no,
        "text": fragment.text,
        "bbox_json": bbox,
        "image_url": f'/api/v1/evidence/{fragment.id}/image' if isinstance(metadata,dict) and metadata.get('visual') else None,
    }


@router.get('/evidence/{fragment_id}/image')
def evidence_image(fragment_id:int,db:Session=Depends(get_db)):
    fragment=db.get(DocumentFragment,fragment_id)
    if fragment is None:raise HTTPException(404,'证据不存在')
    try:
        metadata=json.loads(fragment.bbox_json or '{}')
        document=db.get(SourceDocument,fragment.document_id)
        path=resolve_visual_path(metadata,get_settings().cache_dir,document.batch_id)
        if not metadata.get('visual') or path is None:raise ValueError()
    except (ValueError,KeyError,TypeError):raise HTTPException(404,'该证据没有原页图像')
    return FileResponse(path,media_type='image/png')

