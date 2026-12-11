"""
NVIDIA NIM / NVIDIA API Catalog Visual Generative AI Provider Implementations.

Verified Live & Official Documentation Audit Findings:
1. `qwen-image-edit`, `qwen-image-edit-2509`, `qwen-image-edit-2511` (Apache 2.0):
   - Hosted API Catalog (`https://ai.api.nvidia.com/v1/genai/qwen/qwen-image-edit`) returns
     gateway `404 page not found`. These are self-hosted NIM container models
     (`nvcr.io/nim/qwen/qwen-image-edit`) exposing `/v1/infer` and `/v1/images/edits`.
2. `flux.2-klein-4b` (Apache 2.0):
   - Verified live endpoint: `https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b`.
   - Verified live schema rejects `mode`, `seed`, `samples`, and requires `cfg_scale >= 1.0`.
   - Hosted preview endpoint strictly enforces `Expected: example_id, got: base64` / `asset_id`
     (only built-in demo images `example_id` 0-3 are permitted on the hosted preview API).
     Custom CCTV uploads require self-hosted NIM deployment.
3. `flux-3-image-klein` (FLUX Kommunity License + Black Forest Labs Usage Policy):
   - Verified live endpoint: `https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein`.
   - Verified live schema requires `mode` in `('t2i', 'i2i')` and forbids `seed` (`extra_forbidden`).
   - BLOCKED FOR CCTV USE: Black Forest Labs Usage Policy explicitly prohibits using the model
     "for any military, surveillance or law enforcement purpose".
4. `flux.1-kontext-dev` (FLUX [dev] Non-Commercial License + BFL Usage Policy):
   - Hosted endpoint `https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-kontext-dev`
     returns NVCF account entitlement `404` (`Specified function in account ... is not found`)
     and is restricted by BFL Non-Commercial + Usage Policy prohibiting surveillance/law enforcement.
5. `flux.1-dev` & `flux.1-schnell`:
   - Hosted generation-only models (no photo-preserving CCTV image editing).
"""

import base64
from io import BytesIO
from threading import Event
import time
from typing import Any, Callable, Dict, Optional, Tuple

import httpx
from PIL import Image

from app.core.config import get_settings
from app.services.processing.base import (
    BaseImageProcessingProvider,
    JobCancelledException,
    ProgressCallback,
    ProviderError,
    sanitize_secret,
    validate_and_normalize_output_image,
)
from app.services.processing.schemas.provider import (
    BenchmarkMetrics,
    DEFAULT_CCTV_ENHANCEMENT_PROMPT,
    DeploymentType,
    ModelCategoryType,
    ProcessingMethodType,
    ProcessingParameters,
    ProviderExecutionResult,
)


def _snap_flux_dimensions(image_bytes: bytes) -> Tuple[int, int]:
    """Snap source image dimensions to valid FLUX Klein NIM bounds (768..1344, multiple of 64)."""
    with Image.open(BytesIO(image_bytes)) as img:
        w, h = img.size
    if w <= 0 or h <= 0:
        return 1024, 1024

    scale = 1.0
    max_dim = max(w, h)
    min_dim = min(w, h)
    if max_dim < 768:
        scale = 1024.0 / float(max_dim)
    elif max_dim > 1344:
        scale = 1344.0 / float(max_dim)
    elif min_dim < 768:
        scale = 768.0 / float(min_dim)

    target_w = int(round((w * scale) / 64.0) * 64)
    target_h = int(round((h * scale) / 64.0) * 64)
    target_w = max(768, min(1344, target_w))
    target_h = max(768, min(1344, target_h))
    return target_w, target_h


class _BaseNvidiaNimProvider(BaseImageProcessingProvider):
    endpoint_url: str = ""
    enable_setting_attr: str = ""

    def __init__(self, client_factory: Optional[Callable[[], httpx.Client]] = None) -> None:
        self._client_factory = client_factory

    @property
    def provider_name(self) -> str:
        return "nvidia"

    @property
    def group_label(self) -> str:
        return "NVIDIA"

    @property
    def processing_method(self) -> ProcessingMethodType:
        return "ai_enhanced"

    @property
    def deployment_type(self) -> DeploymentType:
        return "hosted"

    @property
    def model_category(self) -> ModelCategoryType:
        return "hosted_image_editing"

    @property
    def supports_image_editing(self) -> bool:
        return True

    @property
    def selectable(self) -> bool:
        return True

    @property
    def api_interface(self) -> str:
        return "nvidia_catalog_json"

    @property
    def supports_prompt(self) -> bool:
        return True

    def has_credentials(self) -> bool:
        return bool(get_settings().NVIDIA_API_KEY.strip())

    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        settings = get_settings()
        if not settings.AI_PROVIDER_ENABLED:
            return False, "External AI providers are disabled (AI_PROVIDER_ENABLED=false)."
        if self.enable_setting_attr and not bool(getattr(settings, self.enable_setting_attr, True)):
            return False, f"Model disabled by configuration ({self.enable_setting_attr}=false)."
        if not settings.NVIDIA_API_KEY.strip():
            return False, "Missing NVIDIA_API_KEY in backend environment."
        return True, None

    def _build_client(self, timeout_sec: int) -> httpx.Client:
        if self._client_factory:
            return self._client_factory()
        return httpx.Client(timeout=httpx.Timeout(timeout_sec, connect=20.0))

    def _build_payload(
        self,
        data_uri: str,
        image_bytes: bytes,
        params: ProcessingParameters,
    ) -> Dict[str, Any]:
        raise NotImplementedError

    def _extract_provider_duration_ms(self, body: Dict[str, Any]) -> Optional[int]:
        for key in ("inference_time_ms", "latency_ms", "elapsed_ms"):
            val = body.get(key)
            if isinstance(val, (int, float)) and val >= 0:
                return int(round(val))
        return None

    def normalize_response(self, raw_response: Any) -> bytes:
        if not isinstance(raw_response, dict):
            raise ProviderError(
                "Unexpected non-JSON response from NVIDIA NIM.",
                error_category="invalid_output",
            )

        b64_payload: Optional[str] = None
        artifacts = raw_response.get("artifacts")
        if isinstance(artifacts, list) and artifacts:
            first = artifacts[0]
            if isinstance(first, dict):
                finish = first.get("finishReason")
                if finish and str(finish).upper() in ("CONTENT_FILTERED", "ERROR"):
                    raise ProviderError(
                        f"NVIDIA NIM rejected output ({finish}).",
                        error_category="content_moderation",
                    )
                b64_payload = first.get("base64") or first.get("b64_json")

        if not b64_payload and isinstance(raw_response.get("data"), list) and raw_response["data"]:
            first_data = raw_response["data"][0]
            if isinstance(first_data, dict):
                b64_payload = first_data.get("b64_json") or first_data.get("base64")

        if not b64_payload and isinstance(raw_response.get("image"), str):
            b64_payload = raw_response["image"]

        if not b64_payload:
            raise ProviderError(
                "NVIDIA NIM response did not contain an output image payload.",
                error_category="invalid_output",
            )

        if b64_payload.startswith("data:") and "," in b64_payload:
            b64_payload = b64_payload.split(",", 1)[1]

        try:
            return base64.b64decode(b64_payload, validate=True)
        except Exception as exc:
            raise ProviderError(
                "Failed to decode base64 image returned by NVIDIA NIM.",
                error_category="invalid_output",
                details=str(exc),
            ) from exc

    def _classify_http_error(self, status: int, body_text: str, api_key: str) -> ProviderError:
        clean_text = sanitize_secret(body_text[:600], api_key)
        lowered = clean_text.lower()
        if status == 401:
            return ProviderError(
                "NVIDIA NIM authentication failed (401). Verify NVIDIA_API_KEY.",
                error_category="invalid_credentials",
                http_status=401,
                details=clean_text,
            )
        if status == 403:
            return ProviderError(
                "NVIDIA NIM rejected request or access denied (403).",
                error_category="forbidden",
                http_status=403,
                details=clean_text,
            )
        if status == 404:
            if "specified function in account" in lowered or "function id" in lowered:
                return ProviderError(
                    "NVIDIA account lacks entitlement/access for this hosted NVCF function (404).",
                    error_category="account_entitlement_not_found",
                    http_status=404,
                    details=clean_text,
                )
            return ProviderError(
                "NVIDIA hosted endpoint route not found on ai.api.nvidia.com (404). Model requires self-hosted NIM.",
                error_category="endpoint_not_found",
                http_status=404,
                details=clean_text,
            )
        if status == 413:
            return ProviderError(
                "Image payload exceeds NVIDIA NIM maximum size (413).",
                error_category="payload_too_large",
                http_status=413,
                details=clean_text,
            )
        if status in (400, 422):
            return ProviderError(
                f"NVIDIA NIM rejected input parameters ({status}): {clean_text}",
                error_category="validation_error",
                http_status=status,
                details=clean_text,
            )
        if status == 429:
            return ProviderError(
                "NVIDIA NIM rate limit exceeded (429). Retry shortly.",
                error_category="rate_limited",
                http_status=429,
                details=clean_text,
            )
        return ProviderError(
            f"NVIDIA NIM service error ({status}): {clean_text}",
            error_category="provider_error",
            http_status=status,
            details=clean_text,
        )

    def _execute_http_inference(
        self,
        image_bytes: bytes,
        mime_type: str,
        params: ProcessingParameters,
        progress_cb: Optional[ProgressCallback] = None,
        cancel_event: Optional[Event] = None,
    ) -> ProviderExecutionResult:
        if cancel_event and cancel_event.is_set():
            raise JobCancelledException("Processing job was cancelled.")

        settings = get_settings()
        api_key = settings.NVIDIA_API_KEY.strip()
        timeout_sec = max(10, settings.AI_REQUEST_TIMEOUT)
        max_retries = max(0, settings.AI_MAX_RETRIES)

        t_total_start = time.perf_counter()
        if progress_cb:
            progress_cb(None, f"Encoding frame for NVIDIA {self.display_name}")

        b64_img = base64.b64encode(image_bytes).decode("ascii")
        data_uri = f"data:{mime_type};base64,{b64_img}"
        payload = self._build_payload(data_uri, image_bytes, params)

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        last_err: Optional[ProviderError] = None
        response: Optional[httpx.Response] = None
        http_elapsed_ms = 0

        for attempt in range(max_retries + 1):
            if cancel_event and cancel_event.is_set():
                raise JobCancelledException("Processing job was cancelled.")
            if progress_cb:
                suffix = f" (retry {attempt}/{max_retries})" if attempt > 0 else ""
                progress_cb(None, f"Submitting request to NVIDIA {self.display_name}{suffix}")

            t_req_start = time.perf_counter()
            try:
                with self._build_client(timeout_sec) as client:
                    response = client.post(self.endpoint_url, headers=headers, json=payload)
                http_elapsed_ms = max(1, int(round((time.perf_counter() - t_req_start) * 1000)))
            except httpx.TimeoutException as exc:
                last_err = ProviderError(
                    f"NVIDIA {self.display_name} request timed out after {timeout_sec}s.",
                    error_category="timeout",
                    details=sanitize_secret(str(exc), api_key),
                )
                if attempt < max_retries:
                    continue
                raise last_err from exc
            except httpx.RequestError as exc:
                last_err = ProviderError(
                    f"Network error connecting to NVIDIA NIM: {sanitize_secret(str(exc), api_key)}",
                    error_category="network_error",
                    details=sanitize_secret(str(exc), api_key),
                )
                if attempt < max_retries:
                    continue
                raise last_err from exc

            if response.status_code == 200:
                break

            err = self._classify_http_error(response.status_code, response.text, api_key)
            # Never retry 4xx responses (including confirmed 404 or 422)
            if response.status_code >= 500 and attempt < max_retries:
                last_err = err
                continue
            raise err

        assert response is not None
        if progress_cb:
            progress_cb(None, "Decoding and validating NVIDIA NIM output")

        try:
            body = response.json()
        except ValueError as exc:
            raise ProviderError(
                "NVIDIA NIM returned invalid JSON response.",
                error_category="invalid_output",
                http_status=response.status_code,
            ) from exc

        raw_img_bytes = self.normalize_response(body)
        png_bytes, out_w, out_h, out_fmt = validate_and_normalize_output_image(raw_img_bytes)
        total_ms = max(1, int(round((time.perf_counter() - t_total_start) * 1000)))
        provider_ms = self._extract_provider_duration_ms(body)

        if progress_cb:
            progress_cb(100, "Completed")

        return ProviderExecutionResult(
            output_bytes=png_bytes,
            output_format=out_fmt,
            output_width=out_w,
            output_height=out_h,
            effective_parameters=params,
            processing_method=self.processing_method,
            provider_id=self.provider_id,
            provider_name=self.provider_name,
            model_name=self.model_name,
            model_version=self.model_version,
            disclosure=self.disclosure,
            metrics=BenchmarkMetrics(
                processing_duration_ms=total_ms,
                upload_duration_ms=http_elapsed_ms,
                provider_duration_ms=provider_ms,
                download_duration_ms=0,
                http_status=response.status_code,
                cost_estimate=None,
            ),
        )

    def process_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        params: ProcessingParameters,
        progress_cb: Optional[ProgressCallback] = None,
        cancel_event: Optional[Event] = None,
    ) -> ProviderExecutionResult:
        configured, reason = self.validate_configuration()
        if not configured:
            category = "license_restricted" if not self.license_allowed_for_cctv else "not_configured"
            raise ProviderError(reason or "NVIDIA provider not configured.", error_category=category)
        return self._execute_http_inference(image_bytes, mime_type, params, progress_cb, cancel_event)


# ---------------------------------------------------------------------------
# Audited NVIDIA Models (Verified Endpoints, Schemas & Licenses)
# ---------------------------------------------------------------------------


class NvidiaQwenImageEditProvider(_BaseNvidiaNimProvider):
    """
    Apache 2.0 licensed.
    Live check confirmed `https://ai.api.nvidia.com/v1/genai/qwen/qwen-image-edit`
    returns `404 page not found`; requires self-hosted NIM container deployment
    (`nvcr.io/nim/qwen/qwen-image-edit`).
    """

    endpoint_url = "https://ai.api.nvidia.com/v1/genai/qwen/qwen-image-edit"
    enable_setting_attr = "NVIDIA_ENABLE_QWEN_IMAGE_EDIT"

    @property
    def model_name(self) -> str:
        return "qwen-image-edit"

    @property
    def display_name(self) -> str:
        return "Qwen Image Edit"

    @property
    def model_family(self) -> str:
        return "Qwen"

    @property
    def model_version(self) -> str:
        return "nim-container"

    @property
    def deployment_type(self) -> DeploymentType:
        return "self_hosted"

    @property
    def model_category(self) -> ModelCategoryType:
        return "self_hosted_image_editing"

    @property
    def selectable(self) -> bool:
        return False

    @property
    def api_interface(self) -> str:
        return "self_hosted_nim_container"

    @property
    def license_name(self) -> str:
        return "Apache 2.0"

    @property
    def license_allowed_for_cctv(self) -> bool:
        return True

    @property
    def description(self) -> str:
        return (
            "Qwen-Image-Edit (20B, Apache 2.0). Hosted gateway route returns 404; "
            "requires self-hosted NIM container (nvcr.io/nim/qwen/qwen-image-edit)."
        )

    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        return (
            False,
            "No hosted endpoint available at ai.api.nvidia.com/v1/genai/qwen/qwen-image-edit (HTTP 404). "
            "Apache 2.0 licensed — deploy self-hosted NIM container (nvcr.io/nim/qwen/qwen-image-edit).",
        )

    def _build_payload(
        self,
        data_uri: str,
        image_bytes: bytes,
        params: ProcessingParameters,
    ) -> Dict[str, Any]:
        prompt = (params.prompt or "").strip() or DEFAULT_CCTV_ENHANCEMENT_PROMPT
        steps = max(5, min(100, params.steps or 30))
        payload: Dict[str, Any] = {
            "prompt": prompt,
            "image": data_uri,
            "steps": steps,
            "cfg_scale": 4.0,
            "seed": params.seed,
        }
        if params.negative_prompt and params.negative_prompt.strip():
            payload["negative_prompt"] = params.negative_prompt.strip()
        return payload


class NvidiaFlux1KontextDevProvider(_BaseNvidiaNimProvider):
    """
    FLUX [dev] Non-Commercial License + BFL Usage Policy (prohibits surveillance & law enforcement).
    Additionally, hosted NVCF function `c173de37-785b-4487-8db5-b0ea0013fa6d` returns HTTP 404
    for accounts without entitlement.
    """

    endpoint_url = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-kontext-dev"
    enable_setting_attr = "NVIDIA_ENABLE_FLUX_1_KONTEXT_DEV"

    @property
    def model_name(self) -> str:
        return "flux.1-kontext-dev"

    @property
    def display_name(self) -> str:
        return "FLUX.1 Kontext Dev"

    @property
    def model_family(self) -> str:
        return "FLUX 1"

    @property
    def model_version(self) -> str:
        return "nim-catalog"

    @property
    def model_category(self) -> ModelCategoryType:
        return "license_restricted"

    @property
    def selectable(self) -> bool:
        return False

    @property
    def license_name(self) -> str:
        return "FLUX [dev] Non-Commercial + BFL Usage Policy"

    @property
    def license_allowed_for_cctv(self) -> bool:
        return False

    @property
    def description(self) -> str:
        return (
            "Black Forest Labs FLUX.1-Kontext-dev. Blocked for CCTV/security deployment under "
            "FLUX [dev] Non-Commercial License & BFL Usage Policy (and NVCF account entitlement 404)."
        )

    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        return (
            False,
            "Blocked by model license (FLUX [dev] Non-Commercial & BFL Usage Policy prohibiting "
            "surveillance/law enforcement) and NVIDIA account entitlement (HTTP 404 NVCF function not found).",
        )

    def _build_payload(
        self,
        data_uri: str,
        image_bytes: bytes,
        params: ProcessingParameters,
    ) -> Dict[str, Any]:
        prompt = (params.prompt or "").strip() or DEFAULT_CCTV_ENHANCEMENT_PROMPT
        steps = max(5, min(50, params.steps or 30))
        return {
            "prompt": prompt,
            "image": data_uri,
            "aspect_ratio": "match_input_image",
            "cfg_scale": 3.5,
            "steps": steps,
            "seed": params.seed,
            "samples": 1,
        }


class NvidiaFlux2KleinProvider(_BaseNvidiaNimProvider):
    """
    Apache 2.0 licensed.
    Verified live endpoint: `https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b`.
    Verified live schema: accepts `prompt`, `image`, `width`, `height`, `cfg_scale` (>= 1.0), `steps` (1..4);
    forbids `mode`, `seed`, `samples`.
    Hosted preview restriction: live endpoint returns `422: Expected: example_id, got: base64` (and `asset_id`),
    so custom CCTV uploads cannot be processed via the hosted preview endpoint.
    """

    endpoint_url = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b"
    enable_setting_attr = "NVIDIA_ENABLE_FLUX_2_KLEIN_4B"

    @property
    def model_name(self) -> str:
        return "flux.2-klein-4b"

    @property
    def display_name(self) -> str:
        return "FLUX.2 Klein 4B"

    @property
    def model_family(self) -> str:
        return "FLUX 2"

    @property
    def model_version(self) -> str:
        return "nim-catalog-preview"

    @property
    def model_category(self) -> ModelCategoryType:
        return "hosted_preview_demo_only"

    @property
    def selectable(self) -> bool:
        return False

    @property
    def license_name(self) -> str:
        return "Apache 2.0"

    @property
    def license_allowed_for_cctv(self) -> bool:
        return True

    @property
    def description(self) -> str:
        return (
            "Black Forest Labs FLUX.2-klein-4b (Apache 2.0). Hosted preview API only accepts "
            "built-in example_id inputs; deploy self-hosted NIM container for custom CCTV uploads."
        )

    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        return (
            False,
            "Hosted NVIDIA preview endpoint only accepts built-in demo images (example_id 0-3) and rejects "
            "custom CCTV uploads (base64/asset_id). Apache 2.0 licensed — deploy self-hosted NIM container "
            "(nvcr.io/nim/black-forest-labs/flux.2-klein-4b) for custom images.",
        )

    def _build_payload(
        self,
        data_uri: str,
        image_bytes: bytes,
        params: ProcessingParameters,
    ) -> Dict[str, Any]:
        w, h = _snap_flux_dimensions(image_bytes)
        prompt = (params.prompt or "").strip() or DEFAULT_CCTV_ENHANCEMENT_PROMPT
        steps = max(1, min(4, params.steps or 4))
        return {
            "prompt": prompt,
            "image": data_uri,
            "width": w,
            "height": h,
            "cfg_scale": 1.0,
            "steps": steps,
        }


class NvidiaFlux3KleinProvider(_BaseNvidiaNimProvider):
    """
    FLUX Kommunity License + Black Forest Labs Usage Policy:
    Explicitly prohibits use "for any military, surveillance or law enforcement purpose".
    Live endpoint schema verified: `mode` must be `'t2i'` or `'i2i'`, and `seed` is forbidden (`extra_forbidden`).
    """

    endpoint_url = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux-3-image-klein"
    enable_setting_attr = "NVIDIA_ENABLE_FLUX_3_IMAGE_KLEIN"

    @property
    def model_name(self) -> str:
        return "flux-3-image-klein"

    @property
    def display_name(self) -> str:
        return "FLUX.3 Image Klein"

    @property
    def model_family(self) -> str:
        return "FLUX 3"

    @property
    def model_version(self) -> str:
        return "nim-catalog"

    @property
    def model_category(self) -> ModelCategoryType:
        return "license_restricted"

    @property
    def selectable(self) -> bool:
        return False

    @property
    def license_name(self) -> str:
        return "FLUX Kommunity License + BFL Usage Policy"

    @property
    def license_allowed_for_cctv(self) -> bool:
        return False

    @property
    def description(self) -> str:
        return (
            "Black Forest Labs FLUX.3 Image Klein. Blocked for CCTV/security deployment: "
            "BFL Usage Policy prohibits military, surveillance, and law enforcement purposes."
        )

    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        return (
            False,
            "Blocked by model license: Black Forest Labs Usage Policy explicitly prohibits "
            "any military, surveillance, or law enforcement purpose.",
        )

    def _build_payload(
        self,
        data_uri: str,
        image_bytes: bytes,
        params: ProcessingParameters,
    ) -> Dict[str, Any]:
        w, h = _snap_flux_dimensions(image_bytes)
        prompt = (params.prompt or "").strip() or DEFAULT_CCTV_ENHANCEMENT_PROMPT
        steps = max(1, min(50, params.steps or 16))
        return {
            "mode": "i2i",
            "prompt": prompt,
            "image": data_uri,
            "width": w,
            "height": h,
            "steps": steps,
            "samples": 1,
        }


# ---------------------------------------------------------------------------
# Category B & C: Non-Selectable Catalog Entries (Self-Hosted Only / Gen-Only)
# ---------------------------------------------------------------------------


class _NonSelectableNvidiaCatalogEntry(BaseImageProcessingProvider):
    _model_name: str = ""
    _display_name: str = ""
    _model_family: str = ""
    _model_version: str = ""
    _description: str = ""
    _deployment_type: DeploymentType = "self_hosted"
    _model_category: ModelCategoryType = "self_hosted_image_editing"
    _supports_image_editing: bool = True
    _endpoint_url: Optional[str] = None
    _api_interface: str = "self_hosted_nim_container"
    _unavailable_reason: str = ""
    _license_name: str = ""
    _license_allowed_for_cctv: bool = True

    @property
    def provider_name(self) -> str:
        return "nvidia"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def display_name(self) -> str:
        return self._display_name

    @property
    def group_label(self) -> str:
        return "NVIDIA"

    @property
    def model_family(self) -> str:
        return self._model_family

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def description(self) -> str:
        return self._description

    @property
    def processing_method(self) -> ProcessingMethodType:
        return "ai_enhanced"

    @property
    def deployment_type(self) -> DeploymentType:
        return self._deployment_type

    @property
    def model_category(self) -> ModelCategoryType:
        return self._model_category

    @property
    def supports_image_editing(self) -> bool:
        return self._supports_image_editing

    @property
    def selectable(self) -> bool:
        return False

    @property
    def documented_endpoint(self) -> Optional[str]:
        return self._endpoint_url

    @property
    def api_interface(self) -> str:
        return self._api_interface

    @property
    def license_name(self) -> Optional[str]:
        return self._license_name or None

    @property
    def license_allowed_for_cctv(self) -> bool:
        return self._license_allowed_for_cctv

    def has_credentials(self) -> bool:
        return bool(get_settings().NVIDIA_API_KEY.strip()) if self._deployment_type == "hosted" else False

    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        return False, self._unavailable_reason

    def normalize_response(self, raw_response: Any) -> bytes:
        raise ProviderError(self._unavailable_reason, error_category="unsupported_model")

    def process_image(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        params: ProcessingParameters,
        progress_cb: Optional[ProgressCallback] = None,
        cancel_event: Optional[Event] = None,
    ) -> ProviderExecutionResult:
        raise ProviderError(self._unavailable_reason, error_category="unsupported_model")


# Category B: Downloadable / Self-Hosted Image-Editing Models
class NvidiaQwenImageEdit2509Catalog(_NonSelectableNvidiaCatalogEntry):
    _model_name = "qwen-image-edit-2509"
    _display_name = "Qwen Image Edit 2509"
    _model_family = "Qwen"
    _model_version = "nim-container-only"
    _description = (
        "Self-hosted NIM container variant (nvcr.io/nim/qwen/qwen-image-edit, Apache 2.0, up to 3 input images). "
        "Exposes /v1/infer & OpenAI-compatible /v1/images/edits when self-hosted."
    )
    _deployment_type = "self_hosted"
    _model_category = "self_hosted_image_editing"
    _supports_image_editing = True
    _endpoint_url = None
    _api_interface = "self_hosted_nim_container"
    _license_name = "Apache 2.0"
    _license_allowed_for_cctv = True
    _unavailable_reason = (
        "Requires separate self-hosted NVIDIA NIM container deployment "
        "(NIM_MODEL_VERSION=qwen-image-edit-2509). No separate hosted API Catalog endpoint is available."
    )


class NvidiaQwenImageEdit2511Catalog(_NonSelectableNvidiaCatalogEntry):
    _model_name = "qwen-image-edit-2511"
    _display_name = "Qwen Image Edit 2511"
    _model_family = "Qwen"
    _model_version = "nim-container-only"
    _description = (
        "Self-hosted NIM container variant (nvcr.io/nim/qwen/qwen-image-edit, Apache 2.0, up to 3 input images). "
        "Exposes /v1/infer & OpenAI-compatible /v1/images/edits when self-hosted."
    )
    _deployment_type = "self_hosted"
    _model_category = "self_hosted_image_editing"
    _supports_image_editing = True
    _endpoint_url = None
    _api_interface = "self_hosted_nim_container"
    _license_name = "Apache 2.0"
    _license_allowed_for_cctv = True
    _unavailable_reason = (
        "Requires separate self-hosted NVIDIA NIM container deployment "
        "(NIM_MODEL_VERSION=qwen-image-edit-2511). No separate hosted API Catalog endpoint is available."
    )


# Category C: Hosted Generation-Only Models (Not for CCTV Image Enhancement)
class NvidiaFlux1DevCatalog(_NonSelectableNvidiaCatalogEntry):
    _model_name = "flux.1-dev"
    _display_name = "FLUX.1 Dev"
    _model_family = "FLUX 1"
    _model_version = "nim-catalog"
    _description = (
        "Hosted text-to-image synthesis model (base, canny, and depth structural control only). "
        "Does not perform photo-preserving CCTV image editing; FLUX [dev] Non-Commercial & BFL Usage Policy."
    )
    _deployment_type = "hosted"
    _model_category = "hosted_generation_only"
    _supports_image_editing = False
    _endpoint_url = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-dev"
    _api_interface = "nvidia_catalog_generation_only"
    _license_name = "FLUX [dev] Non-Commercial + BFL Usage Policy"
    _license_allowed_for_cctv = False
    _unavailable_reason = (
        "Hosted generation-only model (canny/depth structural control only) and Non-Commercial / BFL Usage Policy restricted. "
        "Not selectable for CCTV image enhancement."
    )


class NvidiaFlux1SchnellCatalog(_NonSelectableNvidiaCatalogEntry):
    _model_name = "flux.1-schnell"
    _display_name = "FLUX.1 Schnell"
    _model_family = "FLUX 1"
    _model_version = "nim-catalog"
    _description = (
        "Hosted fast 1-4 step text-to-image generation model (Apache 2.0). "
        "Does not support image editing or CCTV enhancement."
    )
    _deployment_type = "hosted"
    _model_category = "hosted_generation_only"
    _supports_image_editing = False
    _endpoint_url = "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell"
    _api_interface = "nvidia_catalog_generation_only"
    _license_name = "Apache 2.0"
    _license_allowed_for_cctv = True
    _unavailable_reason = (
        "Hosted text-to-image generation-only model. "
        "Does not support image editing for CCTV enhancement."
    )
