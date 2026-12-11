import base64
from threading import Event
import time
from typing import Any, Callable, Optional, Tuple

import httpx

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
    ProcessingMethodType,
    ProcessingParameters,
    ProviderExecutionResult,
)


class ReplicateRealEsrganProvider(BaseImageProcessingProvider):
    model_info_url = "https://api.replicate.com/v1/models/nightmareai/real-esrgan"
    predictions_url = "https://api.replicate.com/v1/predictions"

    def __init__(
        self,
        client_factory: Optional[Callable[[], httpx.Client]] = None,
        poll_interval_seconds: float = 1.5,
    ) -> None:
        self._client_factory = client_factory
        self._poll_interval_seconds = poll_interval_seconds

    @property
    def provider_name(self) -> str:
        return "replicate"

    @property
    def model_name(self) -> str:
        return "nightmareai/real-esrgan"

    @property
    def display_name(self) -> str:
        return "Real-ESRGAN"

    @property
    def group_label(self) -> str:
        return "Replicate"

    @property
    def model_version(self) -> str:
        return "latest"

    @property
    def description(self) -> str:
        return (
            "Replicate nightmareai/real-esrgan super-resolution model. "
            "Runs with face_enhance=false by default to avoid GFPGAN facial reconstruction."
        )

    @property
    def processing_method(self) -> ProcessingMethodType:
        return "ai_enhanced"

    @property
    def supports_upscale_factor(self) -> bool:
        return True

    @property
    def supports_face_enhance(self) -> bool:
        return True

    def has_credentials(self) -> bool:
        return bool(get_settings().REPLICATE_API_TOKEN.strip())

    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        settings = get_settings()
        if not settings.AI_PROVIDER_ENABLED:
            return False, "External AI providers are disabled (AI_PROVIDER_ENABLED=false)."
        if not settings.REPLICATE_API_TOKEN.strip():
            return False, "Missing REPLICATE_API_TOKEN in backend environment."
        return True, None

    def _build_client(self, timeout_sec: int) -> httpx.Client:
        if self._client_factory:
            return self._client_factory()
        return httpx.Client(timeout=httpx.Timeout(timeout_sec, connect=20.0))

    def normalize_response(self, raw_response: Any) -> bytes:
        if isinstance(raw_response, (bytes, bytearray)):
            return bytes(raw_response)
        raise ProviderError("Expected downloaded image bytes for Replicate output.", error_category="invalid_output")

    def _extract_output_url(self, prediction: dict) -> str:
        output = prediction.get("output")
        if isinstance(output, str) and output.startswith("http"):
            return output
        if isinstance(output, list) and output and isinstance(output[0], str) and output[0].startswith("http"):
            return output[0]
        raise ProviderError(
            "Replicate prediction succeeded but did not return a valid output URL.",
            error_category="invalid_output",
        )

    def _classify_http_error(self, status: int, body_text: str, token: str) -> ProviderError:
        clean_text = sanitize_secret(body_text[:600], token)
        if status == 401:
            return ProviderError(
                "Replicate authentication failed (401). Verify REPLICATE_API_TOKEN.",
                error_category="invalid_credentials",
                http_status=401,
                details=clean_text,
            )
        if status == 402:
            return ProviderError(
                "Replicate billing or credit limit reached (402).",
                error_category="insufficient_credits",
                http_status=402,
                details=clean_text,
            )
        if status == 422:
            return ProviderError(
                f"Replicate rejected prediction input (422): {clean_text}",
                error_category="validation_error",
                http_status=422,
                details=clean_text,
            )
        if status == 429:
            return ProviderError(
                "Replicate rate limit exceeded (429). Retry shortly.",
                error_category="rate_limited",
                http_status=429,
                details=clean_text,
            )
        return ProviderError(
            f"Replicate API error ({status}): {clean_text}",
            error_category="provider_error",
            http_status=status,
            details=clean_text,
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
            raise ProviderError(reason or "Replicate provider not configured.", error_category="not_configured")

        if cancel_event and cancel_event.is_set():
            raise JobCancelledException("Processing job was cancelled.")

        settings = get_settings()
        token = settings.REPLICATE_API_TOKEN.strip()
        timeout_sec = max(10, settings.AI_REQUEST_TIMEOUT)
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        t_total_start = time.perf_counter()
        if progress_cb:
            progress_cb(None, "Resolving latest nightmareai/real-esrgan version on Replicate")

        try:
            with self._build_client(timeout_sec) as client:
                model_res = client.get(self.model_info_url, headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderError("Timed out resolving Replicate model version.", error_category="timeout") from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                f"Network error contacting Replicate: {sanitize_secret(str(exc), token)}",
                error_category="network_error",
            ) from exc

        if model_res.status_code != 200:
            raise self._classify_http_error(model_res.status_code, model_res.text, token)

        try:
            latest_ver = model_res.json().get("latest_version") or {}
            version_id = latest_ver.get("id")
        except ValueError as exc:
            raise ProviderError("Invalid JSON returned by Replicate model metadata endpoint.", error_category="invalid_output") from exc

        if not version_id:
            raise ProviderError(
                "Could not determine latest model version for nightmareai/real-esrgan.",
                error_category="invalid_output",
            )

        b64_img = base64.b64encode(image_bytes).decode("ascii")
        data_uri = f"data:{mime_type};base64,{b64_img}"
        scale_val = params.upscale_factor if params.upscale_factor > 1 else 2

        payload = {
            "version": version_id,
            "input": {
                "image": data_uri,
                "scale": scale_val,
                "face_enhance": bool(params.face_enhance),
            },
        }

        if progress_cb:
            progress_cb(None, "Submitting prediction to Replicate Real-ESRGAN")

        t_upload_start = time.perf_counter()
        try:
            with self._build_client(timeout_sec) as client:
                create_res = client.post(self.predictions_url, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderError("Timed out submitting prediction to Replicate.", error_category="timeout") from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                f"Network error submitting Replicate prediction: {sanitize_secret(str(exc), token)}",
                error_category="network_error",
            ) from exc
        upload_ms = max(1, int(round((time.perf_counter() - t_upload_start) * 1000)))

        if create_res.status_code not in (200, 201):
            raise self._classify_http_error(create_res.status_code, create_res.text, token)

        prediction = create_res.json()
        pred_id = prediction.get("id")
        poll_url = (prediction.get("urls") or {}).get("get") or f"{self.predictions_url}/{pred_id}"
        cancel_url = (prediction.get("urls") or {}).get("cancel")

        deadline = t_total_start + timeout_sec
        while prediction.get("status") in ("starting", "processing"):
            if cancel_event and cancel_event.is_set():
                if cancel_url:
                    try:
                        with self._build_client(10) as client:
                            client.post(cancel_url, headers=headers)
                    except Exception:
                        pass
                raise JobCancelledException("Processing job was cancelled.")

            if time.perf_counter() > deadline:
                raise ProviderError(
                    f"Replicate Real-ESRGAN prediction timed out after {timeout_sec}s.",
                    error_category="timeout",
                )

            if progress_cb:
                progress_cb(None, f"Replicate Real-ESRGAN status: {prediction.get('status')}")

            if cancel_event:
                if cancel_event.wait(self._poll_interval_seconds):
                    raise JobCancelledException("Processing job was cancelled.")
            else:
                time.sleep(self._poll_interval_seconds)

            try:
                with self._build_client(timeout_sec) as client:
                    poll_res = client.get(poll_url, headers=headers)
            except httpx.TimeoutException as exc:
                raise ProviderError("Replicate status poll timed out.", error_category="timeout") from exc
            except httpx.RequestError as exc:
                raise ProviderError(
                    f"Network error polling Replicate: {sanitize_secret(str(exc), token)}",
                    error_category="network_error",
                ) from exc

            if poll_res.status_code != 200:
                raise self._classify_http_error(poll_res.status_code, poll_res.text, token)
            prediction = poll_res.json()

        final_status = prediction.get("status")
        if final_status == "canceled":
            raise JobCancelledException("Replicate prediction was cancelled.")
        if final_status != "succeeded":
            err_msg = sanitize_secret(str(prediction.get("error") or "Replicate prediction failed."), token)
            raise ProviderError(
                f"Replicate Real-ESRGAN failed: {err_msg}",
                error_category="provider_error",
                http_status=200,
                details=err_msg,
            )

        output_url = self._extract_output_url(prediction)
        predict_time = (prediction.get("metrics") or {}).get("predict_time")
        provider_duration_ms = (
            int(round(float(predict_time) * 1000))
            if isinstance(predict_time, (int, float)) and predict_time >= 0
            else None
        )

        if progress_cb:
            progress_cb(None, "Downloading Real-ESRGAN output")

        t_dl_start = time.perf_counter()
        try:
            with self._build_client(timeout_sec) as client:
                dl_res = client.get(output_url)
        except httpx.TimeoutException as exc:
            raise ProviderError("Timed out downloading Replicate output image.", error_category="timeout") from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                f"Network error downloading Replicate output: {sanitize_secret(str(exc), token)}",
                error_category="network_error",
            ) from exc
        download_ms = max(1, int(round((time.perf_counter() - t_dl_start) * 1000)))

        if dl_res.status_code != 200:
            raise ProviderError(
                f"Failed to download Replicate output image ({dl_res.status_code}).",
                error_category="provider_error",
                http_status=dl_res.status_code,
            )

        raw_bytes = self.normalize_response(dl_res.content)
        png_bytes, out_w, out_h, out_fmt = validate_and_normalize_output_image(raw_bytes)
        total_ms = max(1, int(round((time.perf_counter() - t_total_start) * 1000)))

        if progress_cb:
            progress_cb(100, "Completed")

        return ProviderExecutionResult(
            output_bytes=png_bytes,
            output_format=out_fmt,
            output_width=out_w,
            output_height=out_h,
            effective_parameters=params.model_copy(update={"upscale_factor": scale_val}),
            processing_method=self.processing_method,
            provider_id=self.provider_id,
            provider_name=self.provider_name,
            model_name=self.model_name,
            model_version=str(version_id)[:16],
            disclosure=self.disclosure,
            metrics=BenchmarkMetrics(
                processing_duration_ms=total_ms,
                upload_duration_ms=upload_ms,
                provider_duration_ms=provider_duration_ms,
                download_duration_ms=download_ms,
                http_status=dl_res.status_code,
                cost_estimate=None,
            ),
        )
