from typing import Literal

from pydantic import BaseModel, ConfigDict, Field,field_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Sourced(Contract):
    evidence_ids: list[int] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0, le=1)


class AwardData(Sourced):
    supplier: str
    amount_raw: str | None = None
    amount_unit: Literal["元", "万元", "亿元"] | None = None
    amount_scope: Literal["package", "supplier"] = "package"
    is_joint: bool = False

    @field_validator('supplier')
    @classmethod
    def nonblank_supplier(cls,value):
        if not value.strip():raise ValueError('Supplier must be an exact nonblank source name; do not emit an empty award')
        return value


class BidData(Sourced):
    name: str
    result: Literal["winner", "participant", "disqualified"] = "participant"
    review_status: str | None = None
    amount_raw: str | None = None
    amount_unit: Literal["元", "万元", "亿元"] | None = None
    score: str | None = None
    rank: int | None = None

    @field_validator('name')
    @classmethod
    def nonblank_bidder(cls,value):
        if not value.strip():raise ValueError('Bidder must be an exact nonblank source name')
        return value


class ItemData(Sourced):
    name: str | None = None
    category: str | None = None
    brand: str | None = None
    model: str | None = None
    quantity_raw: str | None = None
    unit_price_raw: str | None = None
    total_price_raw: str | None = None
    amount_unit: Literal["元", "万元", "亿元"] | None = None
    supplier: str | None = None
    manufacturer: str | None = None
    record_type: Literal["actual_award", "requirement", "framework", "unit_price", "discount", "summary"] = "actual_award"


class PackageData(Sourced):
    key: str
    name: str | None = None
    mapping_status: Literal["mapped", "unknown"] = "mapped"
    status: Literal["awarded", "failed", "framework", "requirement"] = "awarded"
    pricing_basis: Literal["total", "unit_price", "discount", "unknown"] = "unknown"
    awards: list[AwardData] = Field(default_factory=list)
    bids: list[BidData] = Field(default_factory=list)
    items: list[ItemData] = Field(default_factory=list)


class Extraction(Contract):
    project_name: str
    purchaser: str | None = None
    notice_type: Literal["award", "framework", "failed", "requirement"] = "award"
    packages: list[PackageData] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def strict_schema(contract: type[BaseModel] = Extraction):
    schema = contract.model_json_schema()
    def walk(v):
        if isinstance(v, dict):
            v.pop("default", None)
            if v.get("type") == "object":
                v["additionalProperties"] = False
                v["required"] = list(v.get("properties", {}))
            for value in v.values(): walk(value)
        elif isinstance(v, list):
            for value in v: walk(value)
    walk(schema)
    return schema
