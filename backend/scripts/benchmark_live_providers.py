"""Sequential live benchmark runner for AegisSight prioritized processing engines.

Runs a synthetic non-sensitive 256x256 CCTV-style test PNG sequentially against:
  - local:local-processing
  - stability:fast-upscaler
  - stability:conservative-upscaler
  - stability:creative-upscaler
  - replicate:nightmareai/real-esrgan

Security & integrity guarantees:
  - Never prints, logs, or exposes API keys or secrets.
  - Verifies the original input image SHA-256 remains unchanged across all runs.
  - Executes strictly one provider per step with zero silent fallback.
"""

from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
from pathlib import Path
import sys
from typing import Dict, List, Optional, Tuple

import cv2
import httpx
import numpy as np
from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.services.processing.base import ProviderError, sanitize_secret
from app.services.processing.registry import provider_registry
from app.services.processing.schemas.provider import (
    DEFAULT_CCTV_ENHANCEMENT_PROMPT,
    ProcessingParameters,
)

DEFAULT_TARGETS: List[str] = [
    "local:local-processing",
    "stability:fast-upscaler",
    "stability:conservative-upscaler",
    "stability:creative-upscaler",
    "replicate:nightmareai/real-esrgan",
]


def _build_synthetic_cctv_png() -> Tuple[bytes, int, int, str]:
    """Generate a deterministic non-sensitive 256x256 CCTV-style test PNG."""
    img = Image.new("RGB", (256, 256), color=(26, 32, 36))
    draw = ImageDraw.Draw(img)

    # Simulated courtyard ground, bollard, and sign board (non-sensitive geometry/text)
    draw.rectangle((0, 170, 255, 255), fill=(48, 52, 56))
    draw.rectangle((28, 60, 228, 150), fill=(72, 82, 90), outline=(140, 150, 160), width=2)
    draw.rectangle((108, 150, 148, 215), fill=(95, 90, 82))
    draw.text((54, 88), "CAM-04  GATE-NORTH", fill=(235, 230, 222))
    draw.text((54, 112), "BAY 12  22:14:09", fill=(210, 200, 185))
    draw.rectangle((12, 12, 156, 30), fill=(16, 16, 16))
    draw.text((16, 15), "SYNTHETIC CCTV TEST", fill=(205, 205, 205))

    arr = np.array(img, dtype=np.uint8)
    # Apply mild camera blur + deterministic noise to simulate low-res CCTV frame
    arr = cv2.GaussianBlur(arr, (3, 3), sigmaX=0.8)
    rng = np.random.default_rng(42)
    noise = rng.integers(-6, 7, size=arr.shape, dtype=np.int16)
    arr = np.clip(arr.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    out_img = Image.fromarray(arr, mode="RGB")
    buf = BytesIO()
    out_img.save(buf, format="PNG")
    raw = buf.getvalue()
    sha = hashlib.sha256(raw).hexdigest()
    return raw, out_img.width, out_img.height, sha


def _check_provider_accounts() -> Dict[str, str]:
    """Perform lightweight non-inference account/balance checks without exposing secrets."""
    settings = get_settings()
    summary: Dict[str, str] = {}

    stab_key = settings.STABILITY_API_KEY.strip()
    if not stab_key:
        summary["stability"] = "Not configured (STABILITY_API_KEY missing)"
    else:
        try:
            r = httpx.get(
                "https://api.stability.ai/v1/user/balance",
                headers={"Authorization": f"Bearer {stab_key}"},
                timeout=15.0,
            )
            if r.status_code == 200:
                credits = r.json().get("credits")
                summary["stability"] = f"Authenticated (HTTP 200, balance={credits} credits)"
            else:
                summary["stability"] = f"Auth check HTTP {r.status_code}"
        except Exception as exc:
            summary["stability"] = f"Check error: {sanitize_secret(str(exc), stab_key)}"

    rep_tok = settings.REPLICATE_API_TOKEN.strip()
    if not rep_tok:
        summary["replicate"] = "Not configured (REPLICATE_API_TOKEN missing)"
    else:
        try:
            r = httpx.get(
                "https://api.replicate.com/v1/account",
                headers={"Authorization": f"Bearer {rep_tok}"},
                timeout=15.0,
            )
            if r.status_code == 200:
                acct_type = r.json().get("type", "ok")
                summary["replicate"] = f"Authenticated (HTTP 200, type={acct_type})"
            else:
                summary["replicate"] = f"Auth check HTTP {r.status_code} (Unauthenticated/Invalid token)"
        except Exception as exc:
            summary["replicate"] = f"Check error: {sanitize_secret(str(exc), rep_tok)}"

    return summary


def run_benchmark(targets: List[str]) -> int:
    settings = get_settings()
    print(f"AI_PROVIDER_ENABLED: {settings.AI_PROVIDER_ENABLED}")
    print(f"STABILITY_API_KEY configured: {bool(settings.STABILITY_API_KEY.strip())}")
    print(f"REPLICATE_API_TOKEN configured: {bool(settings.REPLICATE_API_TOKEN.strip())}")

    acct = _check_provider_accounts()
    for prov_name, status_text in acct.items():
        print(f"Account check [{prov_name}]: {status_text}")

    src_bytes, src_w, src_h, expected_sha = _build_synthetic_cctv_png()
    src_copy = bytes(src_bytes)
    print(f"\nInput frame: {src_w}x{src_h} PNG ({len(src_bytes)} bytes) | SHA-256: {expected_sha}\n")

    header = (
        "| Provider / Model | HTTP | Input -> Output Dims | Input -> Output Size | "
        "Total ms | Upload / Inf / DL ms | Est. Cost | Original Intact | Result |"
    )
    sep = "|---|---|---|---|---|---|---|---|---|"
    print(header)
    print(sep)

    had_unexpected_error = False
    for pid in targets:
        provider = provider_registry.get_provider(pid)
        params = ProcessingParameters(
            upscale_factor=2,
            auto_enhance=False,
            prompt=DEFAULT_CCTV_ENHANCEMENT_PROMPT,
            creativity=0.2,
            face_enhance=False,
        )
        try:
            res = provider.process_image(
                src_copy,
                "image/png",
                "synthetic_cctv_256.png",
                params,
            )
            current_sha = hashlib.sha256(src_copy).hexdigest()
            intact = current_sha == expected_sha
            m = res.metrics
            cost_str = (
                "$0.0000"
                if m.cost_estimate == 0.0
                else (f"${m.cost_estimate:.4f}" if m.cost_estimate is not None else "N/A")
            )
            timing_str = (
                f"{m.upload_duration_ms if m.upload_duration_ms is not None else '—'} / "
                f"{m.provider_duration_ms if m.provider_duration_ms is not None else 'N/A'} / "
                f"{m.download_duration_ms if m.download_duration_ms is not None else '—'}"
            )
            print(
                f"| {pid} | {m.http_status or 'Local'} | "
                f"{src_w}x{src_h} -> {res.output_width}x{res.output_height} | "
                f"{len(src_copy)}B -> {len(res.output_bytes)}B | "
                f"{m.processing_duration_ms}ms | {timing_str} | {cost_str} | "
                f"{intact} | OK ({res.processing_method}) |"
            )
        except ProviderError as exc:
            current_sha = hashlib.sha256(src_copy).hexdigest()
            intact = current_sha == expected_sha
            safe_msg = sanitize_secret(exc.message, settings.STABILITY_API_KEY.strip())
            safe_msg = sanitize_secret(safe_msg, settings.REPLICATE_API_TOKEN.strip())
            print(
                f"| {pid} | {exc.http_status or 'N/A'} | "
                f"{src_w}x{src_h} -> — | {len(src_copy)}B -> — | — | — | — | "
                f"{intact} | ERR [{exc.error_category}]: {safe_msg} |"
            )
        except Exception as exc:
            had_unexpected_error = True
            current_sha = hashlib.sha256(src_copy).hexdigest()
            intact = current_sha == expected_sha
            safe_msg = sanitize_secret(str(exc), settings.STABILITY_API_KEY.strip())
            safe_msg = sanitize_secret(safe_msg, settings.REPLICATE_API_TOKEN.strip())
            print(
                f"| {pid} | ERR | {src_w}x{src_h} -> — | {len(src_copy)}B -> — | "
                f"— | — | — | {intact} | UNEXPECTED: {safe_msg} |"
            )

    return 1 if had_unexpected_error else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Live benchmark runner for AegisSight providers.")
    parser.add_argument(
        "--only",
        action="append",
        dest="only",
        help="Optional provider_id to benchmark (repeatable). Defaults to all 5 prioritized engines.",
    )
    args = parser.parse_args()
    targets = args.only if args.only else DEFAULT_TARGETS
    return run_benchmark(targets)


if __name__ == "__main__":
    raise SystemExit(main())
