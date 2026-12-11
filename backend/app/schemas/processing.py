from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel

from app.services.processing.schemas.provider import ProcessingParameters


class ProviderInfoOut(BaseModel):
    id: str
    provider_name: str
    model_name: str
    display_name: str
    group_label: str
    processing_method: str
    model_version: str
    description: str
    configured: bool
    credentials_configured: bool = True
    available: bool
    active: bool
    unavailable_reason: Optional[str] = None
    disclosure: str
    supports_prompt: bool = False
    supports_upscale_factor: bool = False
    supports_creativity: bool = False
    supports_face_enhance: bool = False
    is_local_cv: bool = False
    model_family: str = "General"
    deployment_type: str = "hosted"
    model_category: str = "hosted_image_editing"
    supports_image_editing: bool = True
    selectable: bool = True
    endpoint_url: Optional[str] = None
    api_interface: str = "external_http"
    license_name: Optional[str] = None
    license_allowed_for_cctv: bool = True

    # Backward compatibility alias
    @property
    def name(self) -> str:
        return self.display_name

    @property
    def status(self) -> str:
        return "active" if self.available else "unavailable"


class ActiveProviderOut(BaseModel):
    provider_name: str
    model_name: str
    provider_id: str
    ai_provider_enabled: bool
    provider: ProviderInfoOut


class SetActiveProviderRequest(BaseModel):
    provider_name: str
    model_name: str


class CreateProcessingJobRequest(BaseModel):
    image_id: str
    provider_id: Optional[str] = None
    provider_name: Optional[str] = None
    model_name: Optional[str] = None
    parameters: ProcessingParameters = ProcessingParameters()


class ProcessingJobOut(BaseModel):
    id: str
    image_id: str
    image_filename: Optional[str] = None
    original_width: Optional[int] = None
    original_height: Optional[int] = None
    input_width: Optional[int] = None
    input_height: Optional[int] = None
    input_file_size_bytes: Optional[int] = None
    provider_input_width: Optional[int] = None
    provider_input_height: Optional[int] = None
    provider_input_file_size_bytes: Optional[int] = None
    provider_input_downscaled: Optional[bool] = None
    initiated_by_id: str
    initiated_by_name: Optional[str] = None
    provider_id: str
    provider_name: Optional[str] = None
    processing_method: str
    model_name: Optional[str] = None
    model_version: Optional[str] = None
    parameters: Dict[str, Any]
    status: str
    request_status: Optional[str] = None
    http_status: Optional[int] = None
    progress_percent: Optional[int] = None
    progress_stage: Optional[str] = None
    estimated_seconds: Optional[int] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    processing_duration_ms: Optional[int] = None
    provider_duration_ms: Optional[int] = None
    upload_duration_ms: Optional[int] = None
    download_duration_ms: Optional[int] = None
    cost_estimate: Optional[float] = None
    error_message: Optional[str] = None
    error_category: Optional[str] = None
    error_details: Optional[str] = None
    output_width: Optional[int] = None
    output_height: Optional[int] = None
    output_file_size_bytes: Optional[int] = None
    output_sha256_hash: Optional[str] = None
    disclosure: str
    created_at: datetime


class ProcessingHistoryOut(BaseModel):
    id: str
    image_id: str
    image_filename: Optional[str] = None
    job_id: str
    initiated_by_id: str
    initiated_by_name: Optional[str] = None
    processing_method: str
    provider_id: str
    provider_name: Optional[str] = None
    model_name: Optional[str] = None
    model_version: Optional[str] = None
    parameters: Dict[str, Any]
    original_width: Optional[int] = None
    original_height: Optional[int] = None
    input_width: Optional[int] = None
    input_height: Optional[int] = None
    input_file_size_bytes: Optional[int] = None
    provider_input_width: Optional[int] = None
    provider_input_height: Optional[int] = None
    provider_input_file_size_bytes: Optional[int] = None
    provider_input_downscaled: Optional[bool] = None
    status: str
    request_status: Optional[str] = None
    http_status: Optional[int] = None
    duration_ms: Optional[int] = None
    processing_duration_ms: Optional[int] = None
    provider_duration_ms: Optional[int] = None
    upload_duration_ms: Optional[int] = None
    download_duration_ms: Optional[int] = None
    cost_estimate: Optional[float] = None
    output_width: Optional[int] = None
    output_height: Optional[int] = None
    output_file_size_bytes: Optional[int] = None
    output_sha256_hash: Optional[str] = None
    error_message: Optional[str] = None
    error_category: Optional[str] = None
    error_details: Optional[str] = None
    recorded_at: datetime
