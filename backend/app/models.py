from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class BatchType(str, Enum):
    BASELINE = "baseline"
    EVALUATION = "evaluation"
    USER = "user"


class BatchStatus(str, Enum):
    CREATED = "created"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class DatasetBatch(Base):
    __tablename__ = "dataset_batch"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    batch_type: Mapped[str] = mapped_column(String(32), default=BatchType.USER.value)
    status: Mapped[str] = mapped_column(String(32), default=BatchStatus.CREATED.value)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IngestionJob(Base):
    __tablename__ = "ingestion_job"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("dataset_batch.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(32), default=BatchStatus.QUEUED.value)
    total: Mapped[int] = mapped_column(Integer, default=0)
    processed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    import_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_stage: Mapped[str | None] = mapped_column(String(64))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    worker_token: Mapped[str | None] = mapped_column(String(64))


class SourceDocument(Base):
    __tablename__ = "source_document"
    __table_args__ = (
        UniqueConstraint("batch_id", "kind", "filename", name="uq_source_document_batch_kind_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("dataset_batch.id", ondelete="CASCADE"), index=True)
    source_uuid: Mapped[str | None] = mapped_column(String(128), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    filename: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size: Mapped[int] = mapped_column(Integer)
    parse_status: Mapped[str] = mapped_column(String(32), default="pending")


class DocumentFragment(Base):
    __tablename__ = "document_fragment"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("source_document.id", ondelete="CASCADE"), index=True)
    page_no: Mapped[int | None] = mapped_column(Integer)
    dom_path: Mapped[str | None] = mapped_column(String(1000))
    table_no: Mapped[int | None] = mapped_column(Integer)
    row_no: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    bbox_json: Mapped[str | None] = mapped_column(Text)


class Organization(Base):
    __tablename__ = "organization"
    __table_args__ = (
        UniqueConstraint("batch_id", "canonical_name", name="uq_organization_batch_name"),
        Index("ix_organization_batch_type", "batch_id", "org_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("dataset_batch.id", ondelete="CASCADE"), index=True)
    canonical_name: Mapped[str] = mapped_column(String(500))
    org_type: Mapped[str] = mapped_column(String(32), default="unknown")
    unified_credit_code: Mapped[str | None] = mapped_column(String(32))


class OrganizationAlias(Base):
    __tablename__ = "organization_alias"
    __table_args__ = (
        UniqueConstraint("organization_id", "raw_name", name="uq_org_alias_raw_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id", ondelete="CASCADE"), index=True)
    raw_name: Mapped[str] = mapped_column(String(500))
    normalized_name: Mapped[str] = mapped_column(String(500), index=True)
    source: Mapped[str] = mapped_column(String(32), default="exact")
    approved: Mapped[bool] = mapped_column(Boolean, default=False)


class Project(Base):
    __tablename__ = "project"
    __table_args__ = (
        UniqueConstraint("batch_id", "source_uuid", name="uq_project_batch_uuid"),
        Index("ix_project_batch_purchaser", "batch_id", "purchaser_org_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("dataset_batch.id", ondelete="CASCADE"), index=True)
    source_uuid: Mapped[str] = mapped_column(String(128))
    raw_name: Mapped[str] = mapped_column(String(1000))
    canonical_name: Mapped[str | None] = mapped_column(String(1000))
    purchaser_org_id: Mapped[int | None] = mapped_column(ForeignKey("organization.id"), index=True)
    notice_type: Mapped[str] = mapped_column(String(64), default="award")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    packages: Mapped[list[ProcurementPackage]] = relationship(back_populates="project", cascade="all, delete-orphan")


class ProcurementPackage(Base):
    __tablename__ = "procurement_package"
    __table_args__ = (
        UniqueConstraint("project_id", "package_key", name="uq_package_project_key"),
        Index("ix_package_project_key", "project_id", "package_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("project.id", ondelete="CASCADE"), index=True)
    package_key: Mapped[str] = mapped_column(String(128))
    raw_name: Mapped[str | None] = mapped_column(String(1000))
    mapping_status: Mapped[str] = mapped_column(String(32), default="mapped")
    status: Mapped[str] = mapped_column(String(32), default="awarded")
    award_amount_fen: Mapped[int | None] = mapped_column(Integer)
    award_amount_raw: Mapped[str | None] = mapped_column(String(200))

    project: Mapped[Project] = relationship(back_populates="packages")


class Award(Base):
    __tablename__ = "award"
    __table_args__ = (
        UniqueConstraint("package_id", "supplier_org_id", name="uq_award_package_supplier"),
        CheckConstraint("amount_fen IS NULL OR amount_fen >= 0", name="ck_award_amount_nonnegative"),
        Index("ix_award_supplier_package", "supplier_org_id", "package_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("procurement_package.id", ondelete="CASCADE"), index=True)
    supplier_org_id: Mapped[int] = mapped_column(ForeignKey("organization.id"), index=True)
    amount_fen: Mapped[int | None] = mapped_column(Integer)
    amount_raw: Mapped[str | None] = mapped_column(String(200))
    amount_scope: Mapped[str] = mapped_column(String(32), default="package")
    is_joint: Mapped[bool] = mapped_column(Boolean, default=False)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("document_fragment.id"))


class BidParticipation(Base):
    __tablename__ = "bid_participation"
    __table_args__ = (
        UniqueConstraint("package_id", "bidder_org_id", name="uq_bid_package_bidder"),
        CheckConstraint("bid_amount_fen IS NULL OR bid_amount_fen >= 0", name="ck_bid_amount_nonnegative"),
        Index("ix_bid_bidder_package", "bidder_org_id", "package_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("procurement_package.id", ondelete="CASCADE"), index=True)
    bidder_org_id: Mapped[int] = mapped_column(ForeignKey("organization.id"), index=True)
    result: Mapped[str] = mapped_column(String(32), default="participant")
    review_status: Mapped[str | None] = mapped_column(String(64))
    bid_amount_fen: Mapped[int | None] = mapped_column(Integer)
    bid_amount_raw: Mapped[str | None] = mapped_column(String(200))
    score: Mapped[str | None] = mapped_column(String(64))
    rank: Mapped[int | None] = mapped_column(Integer)
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("document_fragment.id"))


class LineItem(Base):
    __tablename__ = "line_item"
    __table_args__ = (
        CheckConstraint("unit_price_fen IS NULL OR unit_price_fen >= 0", name="ck_item_unit_price_nonnegative"),
        CheckConstraint("total_price_fen IS NULL OR total_price_fen >= 0", name="ck_item_total_price_nonnegative"),
        Index("ix_item_package_name_brand", "package_id", "raw_name", "brand_raw"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    package_id: Mapped[int] = mapped_column(ForeignKey("procurement_package.id", ondelete="CASCADE"), index=True)
    award_id: Mapped[int | None] = mapped_column(ForeignKey("award.id", ondelete="SET NULL"), index=True)
    raw_name: Mapped[str] = mapped_column(String(1000))
    category: Mapped[str | None] = mapped_column(String(1000))
    brand_raw: Mapped[str | None] = mapped_column(String(1000))
    model_raw: Mapped[str | None] = mapped_column(String(1000))
    quantity_value: Mapped[str | None] = mapped_column(String(100))
    quantity_unit: Mapped[str | None] = mapped_column(String(100))
    quantity_raw: Mapped[str | None] = mapped_column(String(200))
    unit_price_fen: Mapped[int | None] = mapped_column(Integer)
    unit_price_raw: Mapped[str | None] = mapped_column(Text)
    price_amount_unit: Mapped[str | None] = mapped_column(String(32))
    total_price_fen: Mapped[int | None] = mapped_column(Integer)
    amount_raw: Mapped[str | None] = mapped_column(String(200))
    record_type: Mapped[str] = mapped_column(String(32), default="actual_award")
    evidence_id: Mapped[int | None] = mapped_column(ForeignKey("document_fragment.id"))


class ProductSupplier(Base):
    __tablename__ = "product_supplier"
    __table_args__ = (
        UniqueConstraint("line_item_id", "organization_id", "relation_type", name="uq_product_supplier_relation"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    line_item_id: Mapped[int] = mapped_column(ForeignKey("line_item.id", ondelete="CASCADE"), index=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organization.id"), index=True)
    raw_name: Mapped[str] = mapped_column(String(1000))
    relation_type: Mapped[str] = mapped_column(String(32), default="brand_or_manufacturer")


class ExtractionRun(Base):
    __tablename__ = "extraction_run"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("source_document.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(64))
    parser: Mapped[str | None] = mapped_column(String(128))
    model: Mapped[str | None] = mapped_column(String(256))
    prompt_version: Mapped[str | None] = mapped_column(String(64))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(32))
    metrics_json: Mapped[str | None] = mapped_column(Text)


class AnnouncementResult(Base):
    """Durable checkpoints make a worker restart idempotent per announcement."""
    __tablename__ = "announcement_result"
    __table_args__ = (UniqueConstraint("batch_id", "source_uuid", name="uq_result_batch_uuid"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("dataset_batch.id", ondelete="CASCADE"), index=True)
    source_uuid: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(32))
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[str | None] = mapped_column(String(64))


class ReviewIssue(Base):
    __tablename__ = "review_issue"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("dataset_batch.id", ondelete="CASCADE"), index=True)
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(String(16), default="warning")
    detail: Mapped[str] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)

