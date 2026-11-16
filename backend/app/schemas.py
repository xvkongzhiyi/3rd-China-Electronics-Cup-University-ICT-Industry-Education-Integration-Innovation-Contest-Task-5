from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class BatchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    batch_type: str = "user"

    @field_validator("batch_type")
    @classmethod
    def validate_batch_type(cls, value: str) -> str:
        allowed = {"baseline", "evaluation", "user"}
        if value not in allowed:
            raise ValueError(f"batch_type 必须是 {sorted(allowed)} 之一")
        return value


class BatchRead(ORMModel):
    id: int
    name: str
    batch_type: str
    status: str
    is_active: bool
    is_hidden: bool


class BatchUploadResponse(BaseModel):
    batch_id: int
    job_id: int
    status: str
    html_count: int
    attachment_count: int
    missing_attachment_count: int


class SupplierIdsRequest(BaseModel):
    batch_id: int
    supplier_ids: list[int] = Field(min_length=2, max_length=20)
    page: int = Field(default=1, ge=1)
    size: int = Field(default=20, ge=1, le=200)

    @field_validator("supplier_ids")
    @classmethod
    def unique_supplier_ids(cls, value: list[int]) -> list[int]:
        ordered = list(dict.fromkeys(value))
        if len(ordered) < 2:
            raise ValueError("至少需要两个不同的供应商")
        return ordered


class AnalyticsResponse(BaseModel):
    batch_id: int
    metric_definition: str
    query_ms: float
    data: Any


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorDetail

