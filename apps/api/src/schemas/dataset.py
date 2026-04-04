from datetime import datetime

from pydantic import BaseModel, Field

from src.models.enums import DpoStatus


class DpoExportRecord(BaseModel):
    prompt: str
    chosen: str
    rejected: str


class DpoCandidateRead(BaseModel):
    id: int
    session_id: str
    prompt: str
    chosen: str
    rejected: str
    metadata: dict = Field(alias="record_metadata")
    status: DpoStatus
    created_at: datetime

    model_config = {"from_attributes": True, "populate_by_name": True}


class DpoApproveResponse(BaseModel):
    candidate_id: int
    status: DpoStatus
    approved_at: datetime


class DpoCandidateUpdate(BaseModel):
    prompt: str | None = None
    chosen: str | None = None
    rejected: str | None = None


class ExportParams(BaseModel):
    start_date: datetime | None = Field(default=None)
    end_date: datetime | None = Field(default=None)
