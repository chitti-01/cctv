from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


class ImageProcessingSummaryOut(BaseModel):
    job_id: str
    status: str
    processing_method: str
    provider_id: str
    model_name: Optional[str] = None
    model_version: Optional[str] = None
    output_width: Optional[int] = None
    output_height: Optional[int] = None
    output_file_size_bytes: Optional[int] = None
    output_sha256_hash: Optional[str] = None
    duration_ms: Optional[int] = None
    completed_at: Optional[datetime] = None


class AssociatedInvestigationRef(BaseModel):
    id: str
    case_number: str
    title: str
    status: str


class ImageOut(BaseModel):
    id: str
    original_filename: str
    mime_type: str
    image_format: str
    file_size_bytes: int
    width: int
    height: int
    sha256_hash: str
    uploaded_by_id: str
    uploaded_by_name: Optional[str] = None
    status: str
    is_archived: bool
    archived_at: Optional[datetime] = None
    camera_label: Optional[str] = None
    captured_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    latest_completed_job: Optional[ImageProcessingSummaryOut] = None
    investigations: List[AssociatedInvestigationRef] = []


class ImageListResponse(BaseModel):
    items: List[ImageOut]
    total: int


class ImageVerifyResponse(BaseModel):
    image_id: str
    expected_sha256: str
    actual_sha256: str
    intact: bool
    verified_at: datetime
