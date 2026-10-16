from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base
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
from app.services.analytics import (
    common_purchasers,
    joint_bids,
    purchaser_frequent_bidders,
    purchaser_top_suppliers,
    supplier_co_bidders,
)


def add_org(db: Session, batch_id: int, name: str, org_type: str) -> Organization:
    organization = Organization(batch_id=batch_id, canonical_name=name, org_type=org_type)
    db.add(organization)
    db.flush()
    return organization


def add_package(
    db: Session,
    batch_id: int,
    purchaser_id: int,
    source_uuid: str,
    package_key: str,
) -> ProcurementPackage:
    project = Project(
        batch_id=batch_id,
        source_uuid=source_uuid,
        raw_name=f"项目-{source_uuid}",
        purchaser_org_id=purchaser_id,
    )
    project_package = ProcurementPackage(project=project, package_key=package_key, raw_name=package_key)
    db.add(project_package)
    db.flush()
    return project_package


def add_bid(db: Session, package_id: int, bidder_id: int, result: str) -> None:
    db.add(BidParticipation(package_id=package_id, bidder_org_id=bidder_id, result=result))


def seeded_session() -> tuple[Session, dict[str, int]]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = Session(engine)

    batch1 = DatasetBatch(name="基线", batch_type="baseline", status="completed", is_active=True)
    batch2 = DatasetBatch(name="评分", batch_type="evaluation", status="completed")
    db.add_all([batch1, batch2])
    db.flush()

    p = add_org(db, batch1.id, "采购单位P", "purchaser")
    q = add_org(db, batch1.id, "采购单位Q", "purchaser")
    a = add_org(db, batch1.id, "供应商A", "supplier")
    b = add_org(db, batch1.id, "供应商B", "supplier")
    c = add_org(db, batch1.id, "供应商C", "supplier")
    d = add_org(db, batch1.id, "供应商D", "supplier")
    product = add_org(db, batch1.id, "产品厂商E", "product_supplier")

    pkg1 = add_package(db, batch1.id, p.id, "uuid-1", "1")
    pkg2 = add_package(db, batch1.id, p.id, "uuid-2", "1")
    pkg3 = add_package(db, batch1.id, q.id, "uuid-3", "1")

    award1 = Award(package_id=pkg1.id, supplier_org_id=a.id, amount_fen=10_000)
    award2 = Award(package_id=pkg2.id, supplier_org_id=b.id, amount_fen=20_000)
    award3a = Award(package_id=pkg3.id, supplier_org_id=a.id, amount_fen=30_000, is_joint=True)
    award3b = Award(package_id=pkg3.id, supplier_org_id=b.id, amount_fen=5_000, is_joint=True)
    db.add_all([award1, award2, award3a, award3b])
    db.flush()

    item = LineItem(
        package_id=pkg1.id,
        award_id=award1.id,
        raw_name="设备X",
        total_price_fen=10_000,
        record_type="actual_award",
    )
    db.add(item)
    db.flush()
    db.add(ProductSupplier(line_item_id=item.id, organization_id=product.id, raw_name="产品厂商E"))

    for bidder, result in [(a, "winner"), (b, "not_winner"), (c, "not_winner")]:
        add_bid(db, pkg1.id, bidder.id, result)
    for bidder, result in [(a, "not_winner"), (b, "winner"), (d, "not_winner")]:
        add_bid(db, pkg2.id, bidder.id, result)
    for bidder, result in [(a, "winner"), (b, "winner"), (c, "not_winner")]:
        add_bid(db, pkg3.id, bidder.id, result)

    # 同名主体放入另一个批次，并给一个极大金额，确保任何查询都不能串批次。
    p2 = add_org(db, batch2.id, "采购单位P", "purchaser")
    a2 = add_org(db, batch2.id, "供应商A", "supplier")
    pkg4 = add_package(db, batch2.id, p2.id, "uuid-other", "1")
    db.add(Award(package_id=pkg4.id, supplier_org_id=a2.id, amount_fen=999_999_999))
    add_bid(db, pkg4.id, a2.id, "winner")
    db.commit()

    return db, {
        "batch1": batch1.id,
        "batch2": batch2.id,
        "p": p.id,
        "q": q.id,
        "a": a.id,
        "b": b.id,
        "c": c.id,
        "d": d.id,
        "product": product.id,
    }


def test_s1_top_suppliers_and_product_suppliers_are_separate() -> None:
    db, ids = seeded_session()
    result = purchaser_top_suppliers(db, batch_id=ids["batch1"], purchaser_id=ids["p"])
    awards = result["data"]["award_suppliers"]
    products = result["data"]["product_suppliers"]
    assert [row["organization_id"] for row in awards] == [ids["b"], ids["a"]]
    assert [row["amount_fen"] for row in awards] == [20_000, 10_000]
    assert products == [
        {
            "organization_id": ids["product"],
            "organization_name": "产品厂商E",
            "cooperation_count": 1,
            "amount_fen": 10_000,
        }
    ]
    db.close()


def test_s2_frequent_bidders_uses_package_level_pairs() -> None:
    db, ids = seeded_session()
    result = purchaser_frequent_bidders(db, batch_id=ids["batch1"], purchaser_id=ids["p"])
    pairs = result["data"]["pairs"]
    assert pairs[0]["organization_ids"] == [ids["a"], ids["b"]]
    assert pairs[0]["common_package_count"] == 2
    db.close()


def test_s3_co_bidders_returns_top_and_all() -> None:
    db, ids = seeded_session()
    result = supplier_co_bidders(db, batch_id=ids["batch1"], supplier_id=ids["a"])
    top = result["data"]["top_co_bidders"]
    assert top[0]["organization_id"] == ids["b"]
    assert top[0]["common_package_count"] == 3
    assert top[0]["related_award_amount_fen"] == 65_000
    assert {row["organization_id"] for row in result["data"]["all_participants"]} == {
        ids["b"],
        ids["c"],
        ids["d"],
    }
    db.close()


def test_s4_common_purchasers_requires_all_selected_suppliers() -> None:
    db, ids = seeded_session()
    result = common_purchasers(db, batch_id=ids["batch1"], supplier_ids=[ids["a"], ids["b"]])
    assert {row["purchaser_id"] for row in result["data"]} == {ids["p"], ids["q"]}
    assert all(len(row["per_supplier"]) == 2 for row in result["data"])
    db.close()


def test_s5_joint_bids_is_batch_scoped_and_sums_each_package_once() -> None:
    db, ids = seeded_session()
    result = joint_bids(db, batch_id=ids["batch1"], supplier_ids=[ids["a"], ids["b"]])
    data = result["data"]
    assert data["joint_package_count"] == 3
    assert data["award_amount_fen"] == 65_000
    assert all(len(event["supplier_results"]) == 2 for event in data["items"])
    db.close()

