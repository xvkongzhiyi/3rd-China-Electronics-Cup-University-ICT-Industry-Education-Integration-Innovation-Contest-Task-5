from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
from time import perf_counter
from typing import Any

from sqlalchemy import distinct, func, select
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.orm import Session

from app.models import (
    Award,
    BidParticipation,
    DatasetBatch,
    LineItem,
    Organization,
    ProcurementPackage,
    ProductSupplier,
    Project,
)


class AnalyticsInputError(ValueError):
    pass


def _require_batch(db: Session, batch_id: int) -> None:
    if db.get(DatasetBatch, batch_id) is None:
        raise AnalyticsInputError(f"批次 {batch_id} 不存在")


def _require_org_in_batch(db: Session, batch_id: int, org_id: int) -> None:
    organization = db.get(Organization, org_id)
    if organization is None or organization.batch_id != batch_id:
        raise AnalyticsInputError(f"主体 {org_id} 不属于批次 {batch_id}")


def _names(db: Session, org_ids: set[int]) -> dict[int, str]:
    if not org_ids:
        return {}
    return dict(db.execute(select(Organization.id, Organization.canonical_name).where(Organization.id.in_(org_ids))).all())


def _package_totals(db, package_ids):
    """A shared consortium package amount is counted once, not once per winner."""
    if not package_ids: return {}
    rows = db.execute(select(ProcurementPackage.id, ProcurementPackage.award_amount_fen)
                      .where(ProcurementPackage.id.in_(package_ids))).all()
    awards = db.execute(select(Award.package_id, Award.amount_fen, Award.amount_scope, Award.is_joint)
                        .where(Award.package_id.in_(package_ids))).all()
    by_package = defaultdict(list)
    for pid, value, scope, joint in awards: by_package[pid].append((value, scope, joint))
    output = {}
    for pid, declared in rows:
        if declared is not None: output[pid] = declared; continue
        values = by_package[pid]
        shared = [v for v, scope, joint in values if joint and scope == "package" and v is not None]
        independent = [v for v, scope, joint in values if not (joint and scope == "package") and v is not None]
        # Equal repeated amounts are a shared total. Distinct disclosed allocations
        # remain additive (legacy rows may use package as their default scope).
        output[pid] = sum(set(shared)) + sum(independent)
    return output


def _response(batch_id: int, definition: str, started: float, data: Any) -> dict[str, Any]:
    return {
        "batch_id": batch_id,
        "metric_definition": definition,
        "query_ms": round((perf_counter() - started) * 1000, 3),
        "data": data,
    }


def purchaser_top_suppliers(
    db: Session,
    *,
    batch_id: int,
    purchaser_id: int,
    limit: int = 5,
) -> dict[str, Any]:
    started = perf_counter()
    _require_batch(db, batch_id)
    _require_org_in_batch(db, batch_id, purchaser_id)

    award_rows = db.execute(
        select(
            Organization.id,
            Organization.canonical_name,
            func.count(distinct(Award.package_id)).label("cooperation_count"),
            func.coalesce(func.sum(Award.amount_fen), 0).label("amount_fen"),
        )
        .join(Award, Award.supplier_org_id == Organization.id)
        .join(ProcurementPackage, ProcurementPackage.id == Award.package_id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(
            Project.batch_id == batch_id,
            Project.purchaser_org_id == purchaser_id,
        )
        .group_by(Organization.id, Organization.canonical_name)
        .order_by(func.coalesce(func.sum(Award.amount_fen), 0).desc(), func.count(distinct(Award.package_id)).desc())
        .limit(limit)
    ).all()

    product_rows = db.execute(
        select(
            Organization.id,
            Organization.canonical_name,
            func.count(distinct(LineItem.package_id)).label("cooperation_count"),
            func.coalesce(func.sum(LineItem.total_price_fen), 0).label("amount_fen"),
        )
        .join(ProductSupplier, ProductSupplier.organization_id == Organization.id)
        .join(LineItem, LineItem.id == ProductSupplier.line_item_id)
        .join(ProcurementPackage, ProcurementPackage.id == LineItem.package_id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(
            Project.batch_id == batch_id,
            Project.purchaser_org_id == purchaser_id,
            LineItem.record_type == "actual_award",
        )
        .group_by(Organization.id, Organization.canonical_name)
        .order_by(func.coalesce(func.sum(LineItem.total_price_fen), 0).desc(), func.count(distinct(LineItem.package_id)).desc())
        .limit(limit)
    ).all()

    def serialize(rows: list[Any]) -> list[dict[str, Any]]:
        return [
            {
                "organization_id": row[0],
                "organization_name": row[1],
                "cooperation_count": row[2],
                "amount_fen": row[3],
            }
            for row in rows
        ]

    return _response(
        batch_id,
        "按实际中标包去重计次，按对应金额求和；中标供应商与产品供应商分榜统计",
        started,
        {"award_suppliers": serialize(award_rows), "product_suppliers": serialize(product_rows)},
    )


def purchaser_frequent_bidders(
    db: Session,
    *,
    batch_id: int,
    purchaser_id: int,
    limit: int = 5,
    combo_limit: int = 5,
    project_scope: tuple[ColumnElement[bool], ...] = (),
) -> dict[str, Any]:
    started = perf_counter()
    _require_batch(db, batch_id)
    _require_org_in_batch(db, batch_id, purchaser_id)

    rows = db.execute(
        select(BidParticipation.package_id, BidParticipation.bidder_org_id)
        .join(ProcurementPackage, ProcurementPackage.id == BidParticipation.package_id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(Project.batch_id == batch_id, Project.purchaser_org_id == purchaser_id, *project_scope)
    ).all()
    by_package: dict[int, set[int]] = defaultdict(set)
    bidder_counts: Counter[int] = Counter()
    for package_id, bidder_id in rows:
        by_package[package_id].add(bidder_id)
    for bidders in by_package.values():
        bidder_counts.update(bidders)

    pair_counts: Counter[tuple[int, int]] = Counter()
    for bidders in by_package.values():
        pair_counts.update(combinations(sorted(bidders), 2))

    all_ids = set(bidder_counts)
    names = _names(db, all_ids)
    bidders = [
        {"organization_id": org_id, "organization_name": names[org_id], "package_count": count}
        for org_id, count in sorted(bidder_counts.items(), key=lambda item: (-item[1], names[item[0]]))[:limit]
    ]
    pairs = [
        {
            "organization_ids": list(pair),
            "organization_names": [names[pair[0]], names[pair[1]]],
            "common_package_count": count,
        }
        for pair, count in sorted(pair_counts.items(), key=lambda item: (-item[1], names[item[0][0]], names[item[0][1]]))[:combo_limit]
    ]
    return _response(
        batch_id,
        "同一采购包出现计一次；协同组合当前定义为无序二元主体组合",
        started,
        {"bidders": bidders, "pairs": pairs},
    )


def supplier_co_bidders(
    db: Session,
    *,
    batch_id: int,
    supplier_id: int,
    limit: int = 5,
    project_scope: tuple[ColumnElement[bool], ...] = (),
) -> dict[str, Any]:
    started = perf_counter()
    _require_batch(db, batch_id)
    _require_org_in_batch(db, batch_id, supplier_id)

    target_packages = select(BidParticipation.package_id).join(
        ProcurementPackage, ProcurementPackage.id == BidParticipation.package_id
    ).join(Project, Project.id == ProcurementPackage.project_id).where(
        Project.batch_id == batch_id,
        BidParticipation.bidder_org_id == supplier_id,
        *project_scope,
    )
    rows = db.execute(
        select(BidParticipation.package_id, BidParticipation.bidder_org_id)
        .where(
            BidParticipation.package_id.in_(target_packages),
            BidParticipation.bidder_org_id != supplier_id,
        )
    ).all()
    by_package: dict[int, set[int]] = defaultdict(set)
    for package_id, bidder_id in rows:
        by_package[package_id].add(bidder_id)
    counts: Counter[int] = Counter()
    for bidders in by_package.values():
        counts.update(bidders)
    package_ids = list(by_package)
    award_totals = _package_totals(db, package_ids)
    related_amounts: Counter[int] = Counter()
    for package_id, bidders in by_package.items():
        for bidder_id in bidders:
            related_amounts[bidder_id] += award_totals.get(package_id, 0)
    names = _names(db, set(counts))
    top = [
        {
            "organization_id": org_id,
            "organization_name": names[org_id],
            "common_package_count": count,
            "related_award_amount_fen": related_amounts[org_id],
        }
        for org_id, count in sorted(counts.items(), key=lambda item: (-item[1], names[item[0]]))[:limit]
    ]
    all_participants = [
        {
            "organization_id": org_id,
            "organization_name": names[org_id],
            "common_package_count": count,
            "related_award_amount_fen": related_amounts[org_id],
        }
        for org_id, count in sorted(counts.items(), key=lambda item: names[item[0]])
    ]
    return _response(
        batch_id,
        "目标主体与其他投标主体在同一采购包出现计一次；金额为共同出现包的全部中标金额",
        started,
        {"top_co_bidders": top, "all_participants": all_participants},
    )


def common_purchasers(db: Session, *, batch_id: int, supplier_ids: list[int],
                      project_scope: tuple[ColumnElement[bool], ...] = ()) -> dict[str, Any]:
    started = perf_counter()
    _require_batch(db, batch_id)
    supplier_ids = list(dict.fromkeys(supplier_ids))
    if len(supplier_ids) < 2:
        raise AnalyticsInputError("至少需要两个不同的供应商")
    for supplier_id in supplier_ids:
        _require_org_in_batch(db, batch_id, supplier_id)

    rows = db.execute(
        select(
            Project.purchaser_org_id,
            Award.supplier_org_id,
            Award.package_id,
            Award.amount_fen,
        )
        .join(ProcurementPackage, ProcurementPackage.id == Award.package_id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(Project.batch_id == batch_id, Project.purchaser_org_id.is_not(None),
               Award.supplier_org_id.in_(supplier_ids), *project_scope)
    ).all()
    by_purchaser: dict[int, dict[int, list[tuple[int, int | None]]]] = defaultdict(lambda: defaultdict(list))
    for purchaser_id, supplier_id, package_id, amount_fen in rows:
        by_purchaser[purchaser_id][supplier_id].append((package_id, amount_fen))

    common_ids = {purchaser_id for purchaser_id, supplier_map in by_purchaser.items() if set(supplier_map) == set(supplier_ids)}
    names = _names(db, common_ids | set(supplier_ids))
    all_event_ids = {event[0] for pid in common_ids for events in by_purchaser[pid].values() for event in events}
    package_totals = _package_totals(db, all_event_ids)
    result = []
    for purchaser_id in sorted(common_ids, key=lambda value: names[value]):
        per_supplier = []
        for supplier_id in supplier_ids:
            events = by_purchaser[purchaser_id][supplier_id]
            per_supplier.append(
                {
                    "supplier_id": supplier_id,
                    "supplier_name": names[supplier_id],
                    "cooperation_count": len({event[0] for event in events}),
                    "amount_fen": sum(event[1] or 0 for event in events),
                }
            )
        result.append(
            {
                "purchaser_id": purchaser_id,
                "purchaser_name": names[purchaser_id],
                "per_supplier": per_supplier,
                "selected_supplier_amount_fen": sum(package_totals.get(pid, 0) for pid in {event[0] for events in by_purchaser[purchaser_id].values() for event in events}),
            }
        )
    return _response(
        batch_id,
        "仅保留与全部输入中标供应商都存在实际中标合作的采购单位；金额逐供应商分别统计",
        started,
        result,
    )


def joint_bids(
    db: Session,
    *,
    batch_id: int,
    supplier_ids: list[int],
    page: int = 1,
    size: int = 20,
    project_scope: tuple[ColumnElement[bool], ...] = (),
) -> dict[str, Any]:
    started = perf_counter()
    _require_batch(db, batch_id)
    supplier_ids = list(dict.fromkeys(supplier_ids))
    if len(supplier_ids) < 2:
        raise AnalyticsInputError("至少需要两个不同的供应商")
    for supplier_id in supplier_ids:
        _require_org_in_batch(db, batch_id, supplier_id)

    rows = db.execute(
        select(
            BidParticipation.package_id,
            BidParticipation.bidder_org_id,
            BidParticipation.result,
            ProcurementPackage.package_key,
            Project.id,
            Project.raw_name,
            Project.purchaser_org_id,
        )
        .join(ProcurementPackage, ProcurementPackage.id == BidParticipation.package_id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(Project.batch_id == batch_id, BidParticipation.bidder_org_id.in_(supplier_ids), *project_scope)
    ).all()
    package_data: dict[int, dict[str, Any]] = {}
    for package_id, supplier_id, result, package_key, project_id, project_name, purchaser_id in rows:
        event = package_data.setdefault(
            package_id,
            {
                "package_id": package_id,
                "package_key": package_key,
                "project_id": project_id,
                "project_name": project_name,
                "purchaser_id": purchaser_id,
                "results": {},
            },
        )
        event["results"][supplier_id] = result
    events = [event for event in package_data.values() if set(event["results"]) == set(supplier_ids)]
    events.sort(key=lambda event: (event["project_name"], event["package_key"]))

    package_ids = [event["package_id"] for event in events]
    award_totals = _package_totals(db, package_ids)
    names = _names(db, set(supplier_ids) | {event["purchaser_id"] for event in events})

    start_index = (page - 1) * size
    paged = events[start_index : start_index + size]
    serialized = []
    for event in paged:
        serialized.append(
            {
                **{key: value for key, value in event.items() if key != "results"},
                "purchaser_name": names.get(event["purchaser_id"]),
                "award_amount_fen": award_totals.get(event["package_id"], 0),
                "supplier_results": [
                    {
                        "supplier_id": supplier_id,
                        "supplier_name": names[supplier_id],
                        "result": event["results"][supplier_id],
                    }
                    for supplier_id in supplier_ids
                ],
            }
        )
    return _response(
        batch_id,
        "同一采购包必须包含全部输入主体；项目数量按包去重，金额为这些包全部中标金额之和",
        started,
        {
            "total": len(events),
            "page": page,
            "size": size,
            "joint_package_count": len(events),
            "award_amount_fen": sum(award_totals.values()),
            "items": serialized,
        },
    )

