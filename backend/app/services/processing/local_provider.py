from io import BytesIO
from threading import Event
import time
from typing import Any, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.services.processing.base import (
    BaseImageProcessingProvider,
    JobCancelledException,
    ProgressCallback,
)
from app.services.processing.schemas.provider import (
    BenchmarkMetrics,
    ProcessingMethodType,
    ProcessingParameters,
    ProviderExecutionResult,
)

MAX_OUTPUT_SIDE = 8192


class LocalProcessingProvider(BaseImageProcessingProvider):
    @property
    def provider_name(self) -> str:
        return "local"

    @property
    def model_name(self) -> str:
        return "local-processing"

    @property
    def display_name(self) -> str:
        return "Local Image Processing"

    @property
    def group_label(self) -> str:
        return "Local"

    @property
    def model_version(self) -> str:
        return "1.0"

    @property
    def description(self) -> str:
        return (
            "Deterministic local OpenCV/Pillow pipeline: Lanczos4 upscaling, NLM/bilateral denoising, "
            "CLAHE low-light restoration, and unsharp masking. No generative AI details are introduced."
        )

    @property
    def processing_method(self) -> ProcessingMethodType:
        return "conventional"

    @property
    def supports_upscale_factor(self) -> bool:
        return True

    @property
    def is_local_cv(self) -> bool:
        return True

    def validate_configuration(self) -> Tuple[bool, Optional[str]]:
        return True, None

    def estimate_seconds(self, width: int, height: int, params: ProcessingParameters) -> Optional[int]:
        megapixels = max(0.2, (width * height) / 1_000_000.0)
        factor = 1.0 + (0.6 if params.denoise > 0 else 0.0) + (0.4 if params.upscale_factor == 4 else 0.2)
        return max(1, min(60, int(round(megapixels * factor * 1.5))))

    def normalize_response(self, raw_response: Any) -> bytes:
        if isinstance(raw_response, (bytes, bytearray)):
            return bytes(raw_response)
        raise TypeError("Expected raw bytes from local pipeline")

    def _check_cancel(self, cancel_event: Optional[Event]) -> None:
        if cancel_event and cancel_event.is_set():
            raise JobCancelledException("Processing job was cancelled by the user.")

    def _report(
        self,
        progress_cb: Optional[ProgressCallback],
        percent: int,
        stage: str,
        cancel_event: Optional[Event],
    ) -> None:
        self._check_cancel(cancel_event)
        if progress_cb:
            progress_cb(percent, stage)

    def _compute_auto_parameters(self, bgr: np.ndarray, base: ProcessingParameters) -> ProcessingParameters:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        mean_luma = float(np.mean(gray))
        std_luma = float(np.std(gray))
        lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())

        brightness = 0.0
        if mean_luma < 85:
            brightness = min(0.25, (95.0 - mean_luma) / 255.0)
        elif mean_luma > 205:
            brightness = max(-0.2, (185.0 - mean_luma) / 255.0)

        contrast = 0.22 if std_luma < 38 else (0.12 if std_luma < 55 else 0.05)
        deblur = 0.45 if lap_var < 120 else 0.25
        sharpen = 0.48 if lap_var < 140 else 0.3
        denoise = 0.45 if mean_luma < 90 else 0.25

        return base.model_copy(
            update={
                "auto_enhance": True,
                "sharpen": round(sharpen, 2),
                "denoise": round(denoise, 2),
                "deblur": round(deblur, 2),
                "contrast": round(contrast, 2),
                "brightness": round(brightness, 2),
                "restoration": True if (mean_luma < 95 or std_luma < 40) else base.restoration,
            }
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
        t0 = time.perf_counter()
        self._report(progress_cb, 10, "Decoding source frame", cancel_event)

        with Image.open(BytesIO(image_bytes)) as pil_img:
            rgb_img = ImageOps.exif_transpose(pil_img)
            if rgb_img.mode != "RGB":
                rgb_img = rgb_img.convert("RGB")
            rgb = np.array(rgb_img, dtype=np.uint8)

        bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        effective = self._compute_auto_parameters(bgr, params) if params.auto_enhance else params

        self._report(progress_cb, 25, "Reducing sensor & compression noise", cancel_event)
        if effective.denoise > 0.0:
            pixels = bgr.shape[0] * bgr.shape[1]
            strength = effective.denoise
            if pixels <= 2_200_000:
                h_val = 2.0 + strength * 10.0
                bgr = cv2.fastNlMeansDenoisingColored(
                    bgr, None, h=h_val, hColor=max(2.0, h_val * 0.8), templateWindowSize=7, searchWindowSize=15
                )
            else:
                sigma = 15.0 + strength * 45.0
                bgr = cv2.bilateralFilter(bgr, d=7, sigmaColor=sigma, sigmaSpace=sigma)

        self._report(progress_cb, 42, "Restoring luminance & local detail", cancel_event)
        if effective.restoration:
            ycrcb = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
            y_chan, cr_chan, cb_chan = cv2.split(ycrcb)
            clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
            y_eq = clahe.apply(y_chan)
            ycrcb_eq = cv2.merge((y_eq, cr_chan, cb_chan))
            bgr = cv2.cvtColor(ycrcb_eq, cv2.COLOR_YCrCb2BGR)
            bgr = cv2.bilateralFilter(bgr, d=5, sigmaColor=22, sigmaSpace=22)

        self._report(progress_cb, 58, "Reducing motion & lens blur", cancel_event)
        if effective.deblur > 0.0:
            blurred = cv2.GaussianBlur(bgr, (0, 0), sigmaX=1.8)
            amount = 0.35 + effective.deblur * 1.15
            bgr = cv2.addWeighted(bgr, 1.0 + amount, blurred, -amount, 0)

        self._report(progress_cb, 74, f"Upscaling resolution ({effective.upscale_factor}x)", cancel_event)
        if effective.upscale_factor > 1:
            h, w = bgr.shape[:2]
            target_w = w * effective.upscale_factor
            target_h = h * effective.upscale_factor
            longest = max(target_w, target_h)
            if longest > MAX_OUTPUT_SIDE:
                scale = MAX_OUTPUT_SIDE / float(longest)
                target_w = max(1, int(round(target_w * scale)))
                target_h = max(1, int(round(target_h * scale)))
            bgr = cv2.resize(bgr, (target_w, target_h), interpolation=cv2.INTER_LANCZOS4)

        self._report(progress_cb, 86, "Adjusting exposure & tonal contrast", cancel_event)
        if effective.contrast != 0.0 or effective.brightness != 0.0:
            alpha = 1.0 + effective.contrast
            beta = effective.brightness * 127.0
            bgr = cv2.convertScaleAbs(bgr, alpha=alpha, beta=beta)

        self._report(progress_cb, 94, "Applying crisp edge sharpening", cancel_event)
        if effective.sharpen > 0.0:
            gauss = cv2.GaussianBlur(bgr, (0, 0), sigmaX=1.1)
            weight = 0.25 + effective.sharpen * 1.1
            bgr = cv2.addWeighted(bgr, 1.0 + weight, gauss, -weight, 0)

        self._check_cancel(cancel_event)
        out_rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        out_pil = Image.fromarray(out_rgb)
        out_buf = BytesIO()
        out_pil.save(out_buf, format="PNG", optimize=True)
        out_bytes = self.normalize_response(out_buf.getvalue())
        out_h, out_w = out_rgb.shape[:2]
        elapsed_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))

        self._report(progress_cb, 100, "Completed", cancel_event)
        return ProviderExecutionResult(
            output_bytes=out_bytes,
            output_format="PNG",
            output_width=out_w,
            output_height=out_h,
            effective_parameters=effective,
            processing_method=self.processing_method,
            provider_id=self.provider_id,
            provider_name=self.provider_name,
            model_name=self.model_name,
            model_version=self.model_version,
            disclosure=self.disclosure,
            metrics=BenchmarkMetrics(
                processing_duration_ms=elapsed_ms,
                upload_duration_ms=0,
                provider_duration_ms=None,
                download_duration_ms=0,
                http_status=None,
                cost_estimate=0.0,
            ),
        )
