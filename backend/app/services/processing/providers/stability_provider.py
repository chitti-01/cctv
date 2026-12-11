import base64
from dataclasses import dataclass
import hashlib
from io import BytesIO
import math
from threading import Event
import time
from typing import Any, Callable, Dict, Optional, Tuple

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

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
    ProcessingMethodType,
    ProcessingParameters,
    ProviderExecutionResult,
)


STABILITY_MAX_INPUT_PIXELS = 1_048_576


@dataclass(frozen=True)
class PreparedStabilityInput:
    image_bytes: bytes
    mime_type: str
    filename: str
    metadata: Dict[str, Any]


def compute_stability_target_dimensions(
    width: int,
    height: int,
    max_pixels: int = STABILITY_MAX_INPUT_PIXELS,
) -> Tuple[int, int]:
    """Compute aspect-ratio-preserving target dimensions within Stability's pixel limit."""
    if width <= 0 or height <= 0:
        raise ProviderError(
            "Invalid image dimensions: width and height must be positive.",
            error_category="validation_error",
            http_status=400,
        )
    if width * height <= max_pixels:
        return width, height

    scale = math.sqrt(max_pixels / float(width * height))
    new_w = max(1, int(math.floor(width * scale)))
    new_h = max(1, int(math.floor(height * scale)))

    while new_w * new_h > max_pixels:
        if new_w >= new_h and new_w > 1:
            new_w = min(new_w - 1, max(1, max_pixels // new_h))
        elif new_h > 1:
            new_h = min(new_h - 1, max(1, max_pixels // new_w))
        else:
            break
    return new_w, new_h


def prepare_image_for_stability(
    image_bytes: bytes,
    mime_type: str,
    filename: str,
    max_pixels: int = STABILITY_MAX_INPUT_PIXELS,
) -> PreparedStabilityInput:
    """Validate, EXIF-orient, and downscale an in-memory copy for Stability AI if needed.

    Never mutates or upscales the stored original; returns original and provider-input metadata.
    """
    if not image_bytes:
        raise ProviderError(
            "Unable to decode or preprocess input image for Stability AI: empty payload.",
            error_category="validation_error",
            http_status=400,
        )

    original_sha256 = hashlib.sha256(image_bytes).hexdigest()

    try:
        with Image.open(BytesIO(image_bytes)) as img:
            img.load()
            orig_format = (img.format or "").upper()
            try:
                orientation = img.getexif().get(274, 1)
            except Exception:
                orientation = 1
            exif_transposed = orientation not in (None, 1)
            transposed = ImageOps.exif_transpose(img)
            orig_w, orig_h = transposed.size
            target_w, target_h = compute_stability_target_dimensions(orig_w, orig_h, max_pixels=max_pixels)
            downscaled = (target_w != orig_w) or (target_h != orig_h)

            if not downscaled and not exif_transposed:
                prepared_bytes = image_bytes
                out_mime = mime_type
                out_filename = filename
                preserved_format = orig_format or "UNKNOWN"
            else:
                working = (
                    transposed.resize((target_w, target_h), Image.Resampling.LANCZOS)
                    if downscaled
                    else transposed.copy()
                )
                out_buf = BytesIO()
                if orig_format == "JPEG":
                    if working.mode not in ("RGB", "L"):
                        working = working.convert("RGB")
                    working.save(out_buf, format="JPEG", quality=95, subsampling=0)
                    out_mime = "image/jpeg"
                    preserved_format = "JPEG"
                elif orig_format == "WEBP":
                    working.save(out_buf, format="WEBP", quality=95)
                    out_mime = "image/webp"
                    preserved_format = "WEBP"
                else:
                    working.save(out_buf, format="PNG", optimize=True)
                    out_mime = "image/png"
                    preserved_format = orig_format if orig_format == "PNG" else "PNG"
                prepared_bytes = out_buf.getvalue()
                out_filename = filename
                if not prepared_bytes:
                    raise ValueError("Encoded Stability AI input image was empty.")
    except ProviderError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ProviderError(
            f"Unable to decode or preprocess input image for Stability AI: {exc}",
            error_category="validation_error",
            http_status=400,
        ) from exc

    metadata: Dict[str, Any] = {
        "original_width": orig_w,
        "original_height": orig_h,
        "original_pixels": orig_w * orig_h,
        "original_sha256": original_sha256,
        "provider_input_width": target_w,
        "provider_input_height": target_h,
        "provider_input_pixels": target_w * target_h,
        "provider_input_file_size_bytes": len(prepared_bytes),
        "downscaled": downscaled,
        "exif_transposed": exif_transposed,
        "resampling": "LANCZOS" if downscaled else None,
        "format": preserved_format,
        "max_pixels_limit": max_pixels,
    }
    return PreparedStabilityInput(
        image_bytes=prepared_bytes,
        mime_type=out_mime,
        filename=out_filename,
        metadata=metadata,
    )


class _BaseStabilityProvider(BaseImageProcessingProvider):
    endpoint_url: str = ""
    credit_cost: int = 0
    usd_cost_estimate: Optional[float] = None

    def __init__(
        self,
        client_factory: Optional[Callable[[], httpx.Client]] = None,
        poll_interval_seconds: float = 10.0,
    ) -> None:
        self._client_factory = client_factory
        self._poll_interval_seconds = poll_interval_seconds

    @property
    def provider_name(self) -> str:
        return "stability"

    @property
    def group_label(self) -> str:
        return "Stability AI"

    @property
    def model_version(self) -> str:
        return "v2beta"

    @property
    def processing_method(self) -> ProcessingMethodType:
        return "ai_enhanced"

    def has_credentials(self) -> bool:
        return bool(get_settings().STABILITY_API_KEY.strip())

    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        settings = get_settings()
        if not settings.AI_PROVIDER_ENABLED:
            return False, "External AI providers are disabled (AI_PROVIDER_ENABLED=false)."
        if not settings.STABILITY_API_KEY.strip():
            return False, "Missing STABILITY_API_KEY in backend environment."
        return True, None

    def _build_client(self, timeout_sec: int) -> httpx.Client:
        if self._client_factory:
            return self._client_factory()
        return httpx.Client(timeout=httpx.Timeout(timeout_sec, connect=20.0))

    def normalize_response(self, raw_response: Any) -> bytes:
        if isinstance(raw_response, httpx.Response):
            header_finish = (raw_response.headers.get("finish-reason") or "").upper()
            if header_finish == "CONTENT_FILTERED":
                raise ProviderError(
                    "Stability AI output was filtered by content moderation.",
                    error_category="content_moderation",
                    http_status=raw_response.status_code,
                )
            ctype = (raw_response.headers.get("content-type") or "").lower()
            if "application/json" in ctype:
                try:
                    data = raw_response.json()
                except ValueError as exc:
                    raise ProviderError(
                        "Stability AI returned invalid JSON payload.",
                        error_category="invalid_output",
                        http_status=raw_response.status_code,
                    ) from exc
                finish = str(data.get("finish_reason") or "").upper()
                if finish == "CONTENT_FILTERED":
                    raise ProviderError(
                        "Stability AI output was filtered by content moderation.",
                        error_category="content_moderation",
                        http_status=raw_response.status_code,
                    )
                b64 = data.get("image")
                if not isinstance(b64, str) or not b64:
                    raise ProviderError(
                        "Stability AI JSON response did not include an image field.",
                        error_category="invalid_output",
                        http_status=raw_response.status_code,
                    )
                return base64.b64decode(b64, validate=True)
            return raw_response.content
        if isinstance(raw_response, (bytes, bytearray)):
            return bytes(raw_response)
        raise ProviderError("Unsupported Stability AI response type.", error_category="invalid_output")

    def _classify_http_error(self, status: int, body_text: str, api_key: str) -> ProviderError:
        clean_text = sanitize_secret(body_text[:600], api_key)
        insufficient_msg = (
            f"Stability AI insufficient credits (402). {self.display_name} requires {self.credit_cost} credits per request."
            if self.credit_cost > 0
            else "Stability AI insufficient credits (402)."
        )
        mapping = {
            400: ("validation_error", f"Stability AI validation error (400): {clean_text}"),
            401: ("invalid_credentials", "Stability AI authentication failed (401). Verify STABILITY_API_KEY."),
            402: ("insufficient_credits", insufficient_msg),
            403: ("content_moderation", "Stability AI content moderation or permission error (403)."),
            413: ("payload_too_large", "Input image exceeds Stability AI payload size limit (413)."),
            422: ("unsupported_input", f"Stability AI unsupported input dimensions or format (422): {clean_text}"),
            429: ("rate_limited", "Stability AI rate limit exceeded (429). Retry shortly."),
        }
        if status in mapping:
            cat, msg = mapping[status]
            return ProviderError(msg, error_category=cat, http_status=status, details=clean_text)
        return ProviderError(
            f"Stability AI provider error ({status}): {clean_text}",
            error_category="provider_error",
            http_status=status,
            details=clean_text,
        )

    def _build_multipart(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        params: ProcessingParameters,
    ) -> Tuple[Dict[str, Tuple[str, bytes, str]], Dict[str, str]]:
        raise NotImplementedError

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
            raise ProviderError(reason or "Stability AI provider not configured.", error_category="not_configured")

        if cancel_event and cancel_event.is_set():
            raise JobCancelledException("Processing job was cancelled.")

        settings = get_settings()
        api_key = settings.STABILITY_API_KEY.strip()
        timeout_sec = max(10, settings.AI_REQUEST_TIMEOUT)
        max_retries = max(0, settings.AI_MAX_RETRIES)

        t_total_start = time.perf_counter()
        if progress_cb:
            progress_cb(None, f"Validating dimensions for Stability AI {self.display_name}")

        prepared = prepare_image_for_stability(image_bytes, mime_type, filename)
        if progress_cb:
            if prepared.metadata["downscaled"]:
                progress_cb(
                    None,
                    (
                        f"Downscaled Stability input {prepared.metadata['original_width']}x"
                        f"{prepared.metadata['original_height']} -> "
                        f"{prepared.metadata['provider_input_width']}x"
                        f"{prepared.metadata['provider_input_height']}; uploading"
                    ),
                )
            else:
                progress_cb(None, f"Uploading frame to Stability AI {self.display_name}")

        files, data = self._build_multipart(prepared.image_bytes, prepared.mime_type, prepared.filename, params)
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "image/*",
        }

        raw_bytes: Optional[bytes] = None
        response_status: Optional[int] = None
        download_ms = 0
        for attempt in range(max_retries + 1):
            if cancel_event and cancel_event.is_set():
                raise JobCancelledException("Processing job was cancelled.")
            try:
                with self._build_client(timeout_sec) as client:
                    with client.stream(
                        "POST", self.endpoint_url, headers=headers, files=files, data=data
                    ) as stream_res:
                        response_status = stream_res.status_code
                        if stream_res.status_code == 200:
                            t_dl = time.perf_counter()
                            stream_res.read()
                            download_ms = max(0, int(round((time.perf_counter() - t_dl) * 1000)))
                            raw_bytes = self.normalize_response(stream_res)
                            break
                        stream_res.read()
                        err = self._classify_http_error(stream_res.status_code, stream_res.text, api_key)
                        if stream_res.status_code >= 500 and attempt < max_retries:
                            continue
                        raise err
            except httpx.TimeoutException as exc:
                if attempt < max_retries:
                    continue
                raise ProviderError(
                    f"Stability AI {self.display_name} timed out after {timeout_sec}s.",
                    error_category="timeout",
                    details=sanitize_secret(str(exc), api_key),
                ) from exc
            except httpx.RequestError as exc:
                if attempt < max_retries:
                    continue
                raise ProviderError(
                    f"Network error reaching Stability AI: {sanitize_secret(str(exc), api_key)}",
                    error_category="network_error",
                    details=sanitize_secret(str(exc), api_key),
                ) from exc

        if raw_bytes is None or response_status != 200:
            raise ProviderError(
                f"Stability AI {self.display_name} did not return a valid image response.",
                error_category="invalid_output",
                http_status=response_status,
            )

        png_bytes, out_w, out_h, out_fmt = validate_and_normalize_output_image(raw_bytes)
        total_ms = max(1, int(round((time.perf_counter() - t_total_start) * 1000)))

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
                upload_duration_ms=None,
                provider_duration_ms=None,
                download_duration_ms=download_ms,
                http_status=response_status,
                cost_estimate=self.usd_cost_estimate,
            ),
            input_metadata=prepared.metadata,
        )


class StabilityConservativeProvider(_BaseStabilityProvider):
    endpoint_url = "https://api.stability.ai/v2beta/stable-image/upscale/conservative"
    credit_cost = 40
    usd_cost_estimate = 0.40

    @property
    def model_name(self) -> str:
        return "conservative-upscaler"

    @property
    def display_name(self) -> str:
        return "Conservative Upscaler"

    @property
    def description(self) -> str:
        return "Stability AI Conservative Upscaler: fidelity-preserving 4K enlargement with minimal alteration."

    @property
    def supports_prompt(self) -> bool:
        return True

    @property
    def supports_creativity(self) -> bool:
        return True

    def _build_multipart(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        params: ProcessingParameters,
    ) -> Tuple[Dict[str, Tuple[str, bytes, str]], Dict[str, str]]:
        prompt = (params.prompt or "").strip() or DEFAULT_CCTV_ENHANCEMENT_PROMPT
        data: Dict[str, str] = {
            "prompt": prompt,
            "output_format": "png",
            "creativity": str(max(0.2, min(0.5, params.creativity))),
        }
        if params.negative_prompt and params.negative_prompt.strip():
            data["negative_prompt"] = params.negative_prompt.strip()
        if params.seed > 0:
            data["seed"] = str(params.seed)
        return {"image": (filename, image_bytes, mime_type)}, data


class StabilityFastProvider(_BaseStabilityProvider):
    endpoint_url = "https://api.stability.ai/v2beta/stable-image/upscale/fast"
    credit_cost = 2
    usd_cost_estimate = 0.02

    @property
    def model_name(self) -> str:
        return "fast-upscaler"

    @property
    def display_name(self) -> str:
        return "Fast Upscaler"

    @property
    def description(self) -> str:
        return "Stability AI Fast Upscaler: rapid 4x resolution boost for compressed low-res CCTV frames."

    def _build_multipart(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        params: ProcessingParameters,
    ) -> Tuple[Dict[str, Tuple[str, bytes, str]], Dict[str, str]]:
        return {"image": (filename, image_bytes, mime_type)}, {"output_format": "png"}


class StabilityCreativeProvider(_BaseStabilityProvider):
    endpoint_url = "https://api.stability.ai/v2beta/stable-image/upscale/creative"
    result_url_template = "https://api.stability.ai/v2beta/stable-image/upscale/creative/result/{generation_id}"
    credit_cost = 60
    usd_cost_estimate = 0.60

    @property
    def model_name(self) -> str:
        return "creative-upscaler"

    @property
    def display_name(self) -> str:
        return "Creative Upscaler"

    @property
    def description(self) -> str:
        return "Stability AI Creative Upscaler (async): high-detail generative restoration for heavily degraded frames."

    @property
    def supports_prompt(self) -> bool:
        return True

    @property
    def supports_creativity(self) -> bool:
        return True

    def _build_multipart(
        self,
        image_bytes: bytes,
        mime_type: str,
        filename: str,
        params: ProcessingParameters,
    ) -> Tuple[Dict[str, Tuple[str, bytes, str]], Dict[str, str]]:
        prompt = (params.prompt or "").strip() or DEFAULT_CCTV_ENHANCEMENT_PROMPT
        data: Dict[str, str] = {
            "prompt": prompt,
            "output_format": "png",
            "creativity": str(max(0.1, min(0.5, params.creativity))),
        }
        if params.negative_prompt and params.negative_prompt.strip():
            data["negative_prompt"] = params.negative_prompt.strip()
        if params.seed > 0:
            data["seed"] = str(params.seed)
        return {"image": (filename, image_bytes, mime_type)}, data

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
            raise ProviderError(reason or "Stability AI provider not configured.", error_category="not_configured")

        if cancel_event and cancel_event.is_set():
            raise JobCancelledException("Processing job was cancelled.")

        settings = get_settings()
        api_key = settings.STABILITY_API_KEY.strip()
        timeout_sec = max(10, settings.AI_REQUEST_TIMEOUT)

        t_total_start = time.perf_counter()
        if progress_cb:
            progress_cb(None, "Validating dimensions for Stability AI Creative Upscaler")

        prepared = prepare_image_for_stability(image_bytes, mime_type, filename)
        if progress_cb:
            if prepared.metadata["downscaled"]:
                progress_cb(
                    None,
                    (
                        f"Downscaled Stability input {prepared.metadata['original_width']}x"
                        f"{prepared.metadata['original_height']} -> "
                        f"{prepared.metadata['provider_input_width']}x"
                        f"{prepared.metadata['provider_input_height']}; uploading"
                    ),
                )
            else:
                progress_cb(None, "Uploading frame to Stability AI Creative Upscaler")

        files, data = self._build_multipart(prepared.image_bytes, prepared.mime_type, prepared.filename, params)
        init_headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json"}

        t_up = time.perf_counter()
        try:
            with self._build_client(timeout_sec) as client:
                init_res = client.post(self.endpoint_url, headers=init_headers, files=files, data=data)
        except httpx.TimeoutException as exc:
            raise ProviderError(
                f"Stability AI Creative Upscaler initiation timed out after {timeout_sec}s.",
                error_category="timeout",
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                f"Network error reaching Stability AI: {sanitize_secret(str(exc), api_key)}",
                error_category="network_error",
            ) from exc
        upload_ms = max(1, int(round((time.perf_counter() - t_up) * 1000)))

        if init_res.status_code != 200:
            raise self._classify_http_error(init_res.status_code, init_res.text, api_key)

        try:
            gen_id = init_res.json().get("id")
        except ValueError as exc:
            raise ProviderError("Invalid JSON from Creative Upscaler initiation.", error_category="invalid_output") from exc

        if not gen_id:
            raise ProviderError("Stability AI Creative Upscaler did not return a generation ID.", error_category="invalid_output")

        poll_url = self.result_url_template.format(generation_id=gen_id)
        poll_headers = {"Authorization": f"Bearer {api_key}", "Accept": "image/*"}
        deadline = t_total_start + timeout_sec
        raw_bytes: Optional[bytes] = None
        final_status_code: Optional[int] = None
        download_ms = 0

        while True:
            if cancel_event and cancel_event.is_set():
                raise JobCancelledException("Processing job was cancelled.")
            if time.perf_counter() > deadline:
                raise ProviderError(
                    f"Stability AI Creative Upscaler polling timed out after {timeout_sec}s.",
                    error_category="timeout",
                )
            if progress_cb:
                progress_cb(None, "Processing asynchronously on Stability AI Creative Upscaler")

            try:
                with self._build_client(timeout_sec) as client:
                    with client.stream("GET", poll_url, headers=poll_headers) as res:
                        if res.status_code == 202:
                            res.read()
                        elif res.status_code == 200:
                            t_dl = time.perf_counter()
                            res.read()
                            download_ms = max(0, int(round((time.perf_counter() - t_dl) * 1000)))
                            final_status_code = res.status_code
                            raw_bytes = self.normalize_response(res)
                            break
                        else:
                            res.read()
                            raise self._classify_http_error(res.status_code, res.text, api_key)
            except httpx.TimeoutException as exc:
                raise ProviderError(
                    "Stability AI Creative Upscaler poll request timed out.",
                    error_category="timeout",
                ) from exc
            except httpx.RequestError as exc:
                raise ProviderError(
                    f"Network error polling Stability AI: {sanitize_secret(str(exc), api_key)}",
                    error_category="network_error",
                ) from exc

            if cancel_event:
                if cancel_event.wait(self._poll_interval_seconds):
                    raise JobCancelledException("Processing job was cancelled.")
            else:
                time.sleep(self._poll_interval_seconds)

        if raw_bytes is None or final_status_code != 200:
            raise ProviderError(
                "Stability AI Creative Upscaler did not return a valid image response.",
                error_category="invalid_output",
                http_status=final_status_code,
            )

        png_bytes, out_w, out_h, out_fmt = validate_and_normalize_output_image(raw_bytes)
        total_ms = max(1, int(round((time.perf_counter() - t_total_start) * 1000)))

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
                upload_duration_ms=upload_ms,
                provider_duration_ms=None,
                download_duration_ms=download_ms,
                http_status=final_status_code,
                cost_estimate=self.usd_cost_estimate,
            ),
            input_metadata=prepared.metadata,
        )
