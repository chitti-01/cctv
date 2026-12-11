from dataclasses import dataclass
from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, Field

ProcessingMethodType = Literal["conventional", "ai_enhanced"]
DeploymentType = Literal["local", "hosted", "self_hosted"]
ModelCategoryType = Literal[
    "local_processing",
    "hosted_image_editing",
    "self_hosted_image_editing",
    "hosted_preview_demo_only",
    "hosted_generation_only",
    "license_restricted",
]

DEFAULT_CCTV_ENHANCEMENT_PROMPT = (
    "Enhance visual clarity, edge sharpness, and low-light legibility of this CCTV security frame "
    "while strictly preserving original scene geometry, objects, and details without inventing new elements."
)


class ProcessingParameters(BaseModel):
    upscale_factor: Literal[1, 2, 4] = 2
    auto_enhance: bool = False
    sharpen: float = Field(default=0.35, ge=0.0, le=1.0)
    denoise: float = Field(default=0.25, ge=0.0, le=1.0)
    deblur: float = Field(default=0.2, ge=0.0, le=1.0)
    contrast: float = Field(default=0.1, ge=-0.5, le=0.5)
    brightness: float = Field(default=0.0, ge=-0.5, le=0.5)
    restoration: bool = False

    # Model-specific parameters for external AI providers
    prompt: Optional[str] = Field(default=None, max_length=2000)
    negative_prompt: Optional[str] = Field(default=None, max_length=1000)
    creativity: float = Field(default=0.2, ge=0.1, le=0.5)
    steps: Optional[int] = Field(default=None, ge=1, le=100)
    seed: int = Field(default=0, ge=0)
    face_enhance: bool = False


@dataclass(frozen=True)
class ProviderStatus:
    id: str
    provider_name: str
    model_name: str
    display_name: str
    group_label: str
    processing_method: ProcessingMethodType
    model_version: str
    description: str
    configured: bool
    available: bool
    active: bool
    unavailable_reason: Optional[str]
    disclosure: str
    supports_prompt: bool
    supports_upscale_factor: bool
    supports_creativity: bool
    supports_face_enhance: bool
    is_local_cv: bool
    credentials_configured: bool = True
    model_family: str = "General"
    deployment_type: DeploymentType = "hosted"
    model_category: ModelCategoryType = "hosted_image_editing"
    supports_image_editing: bool = True
    selectable: bool = True
    endpoint_url: Optional[str] = None
    api_interface: str = "external_http"
    license_name: Optional[str] = None
    license_allowed_for_cctv: bool = True


@dataclass
class BenchmarkMetrics:
    processing_duration_ms: int
    upload_duration_ms: Optional[int] = None
    provider_duration_ms: Optional[int] = None
    download_duration_ms: Optional[int] = None
    http_status: Optional[int] = None
    cost_estimate: Optional[float] = None


@dataclass
class ProviderExecutionResult:
    output_bytes: bytes
    output_format: str
    output_width: int
    output_height: int
    effective_parameters: ProcessingParameters
    processing_method: ProcessingMethodType
    provider_id: str
    provider_name: str
    model_name: str
    model_version: str
    disclosure: str
    metrics: BenchmarkMetrics
    input_metadata: Optional[Dict[str, Any]] = None
