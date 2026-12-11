from abc import ABC, abstractmethod
from io import BytesIO
from threading import Event
from typing import Any, Callable, Optional, Tuple

from PIL import Image, UnidentifiedImageError

from app.services.processing.schemas.provider import (
    DeploymentType,
    ModelCategoryType,
    ProcessingMethodType,
    ProcessingParameters,
    ProviderExecutionResult,
    ProviderStatus,
)

ProgressCallback = Callable[[Optional[int], str], None]


class JobCancelledException(Exception):
    pass


class ProviderError(Exception):
    def __init__(
        self,
        message: str,
        *,
        error_category: str = "provider_error",
        http_status: Optional[int] = None,
        details: Optional[str] = None,
    ):
        self.message = message
        self.error_category = error_category
        self.http_status = http_status
        self.details = details or message
        super().__init__(message)


def sanitize_secret(text: str, secret: str | None) -> str:
    if not text:
        return ""
    if secret and len(secret) >= 4:
        return text.replace(secret, "[REDACTED]")
    return text


def validate_and_normalize_output_image(raw_bytes: bytes) -> Tuple[bytes, int, int, str]:
    if not raw_bytes:
        raise ProviderError(
            "Provider returned an empty image payload.",
            error_category="invalid_output",
        )
    try:
        with Image.open(BytesIO(raw_bytes)) as img_check:
            img_check.verify()
        with Image.open(BytesIO(raw_bytes)) as img:
            if img.mode not in ("RGB", "RGBA", "L"):
                img = img.convert("RGB")
            width, height = img.size
            if width <= 0 or height <= 0:
                raise ProviderError(
                    "Provider returned an image with invalid dimensions.",
                    error_category="invalid_output",
                )
            out_buf = BytesIO()
            img.save(out_buf, format="PNG", optimize=True)
            return out_buf.getvalue(), width, height, "PNG"
    except ProviderError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        raise ProviderError(
            f"Provider output failed image validation: {exc}",
            error_category="invalid_output",
            details=str(exc),
        ) from exc


class BaseImageProcessingProvider(ABC):
    @property
    @abstractmethod
    def provider_name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def model_name(self) -> str:
        raise NotImplementedError

    @property
    def provider_id(self) -> str:
        return f"{self.provider_name}:{self.model_name}"

    @property
    @abstractmethod
    def display_name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def group_label(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def model_version(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def description(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def processing_method(self) -> ProcessingMethodType:
        raise NotImplementedError

    @property
    def disclosure(self) -> str:
        if self.processing_method == "conventional":
            return "IMAGE RESTORED — ORIGINAL PRESERVED."
        return "GENERATIVE AI RECONSTRUCTION — NOT VERIFIED EVIDENCE."

    @property
    def supports_prompt(self) -> bool:
        return False

    @property
    def supports_upscale_factor(self) -> bool:
        return False

    @property
    def supports_creativity(self) -> bool:
        return False

    @property
    def supports_face_enhance(self) -> bool:
        return False

    @property
    def is_local_cv(self) -> bool:
        return False

    @property
    def model_family(self) -> str:
        return self.group_label

    @property
    def deployment_type(self) -> DeploymentType:
        return "local" if self.is_local_cv else "hosted"

    @property
    def model_category(self) -> ModelCategoryType:
        return "local_processing" if self.is_local_cv else "hosted_image_editing"

    @property
    def supports_image_editing(self) -> bool:
        return True

    @property
    def selectable(self) -> bool:
        return True

    @property
    def documented_endpoint(self) -> Optional[str]:
        return getattr(self, "endpoint_url", None)

    @property
    def api_interface(self) -> str:
        return "local_opencv" if self.is_local_cv else "external_http"

    @property
    def license_name(self) -> Optional[str]:
        return None

    @property
    def license_allowed_for_cctv(self) -> bool:
        return True

    @abstractmethod
    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        raise NotImplementedError

    def has_credentials(self) -> bool:
        return True

    def is_configured(self) -> bool:
        configured, _ = self.validate_configuration()
        return configured

    def get_provider_status(self, is_active: bool = False) -> ProviderStatus:
        configured, reason = self.validate_configuration()
        return ProviderStatus(
            id=self.provider_id,
            provider_name=self.provider_name,
            model_name=self.model_name,
            display_name=self.display_name,
            group_label=self.group_label,
            processing_method=self.processing_method,
            model_version=self.model_version,
            description=self.description,
            configured=configured,
            credentials_configured=self.has_credentials(),
            available=configured and self.selectable and self.supports_image_editing and self.license_allowed_for_cctv,
            active=is_active,
            unavailable_reason=reason,
            disclosure=self.disclosure,
            supports_prompt=self.supports_prompt,
            supports_upscale_factor=self.supports_upscale_factor,
            supports_creativity=self.supports_creativity,
            supports_face_enhance=self.supports_face_enhance,
            is_local_cv=self.is_local_cv,
            model_family=self.model_family,
            deployment_type=self.deployment_type,
            model_category=self.model_category,
            supports_image_editing=self.supports_image_editing,
            selectable=self.selectable,
            endpoint_url=self.documented_endpoint,
            api_interface=self.api_interface,
            license_name=self.license_name,
            license_allowed_for_cctv=self.license_allowed_for_cctv,
        )

    def estimate_seconds(self, width: int, height: int, params: ProcessingParameters) -> Optional[int]:
        return None

    @abstractmethod
    def normalize_response(self, raw_response: Any) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def process_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        params: ProcessingParameters,
        progress_cb: Optional[ProgressCallback] = None,
        cancel_event: Optional[Event] = None,
    ) -> ProviderExecutionResult:
        raise NotImplementedError
