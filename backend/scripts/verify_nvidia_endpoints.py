"""
Direct NVIDIA API diagnostic script to distinguish application payload issues
from NVIDIA gateway routing, hosted preview restrictions, and account entitlements.

Usage (from e:\\cctv\\backend):
    .\\.venv\\Scripts\\python.exe scripts\\verify_nvidia_endpoints.py

Never prints or exposes NVIDIA_API_KEY.
"""

import base64
from io import BytesIO
import sys
import time
from pathlib import Path

import httpx
from PIL import Image

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.services.processing.providers.nvidia_provider import (  # noqa: E402
    NvidiaFlux1KontextDevProvider,
    NvidiaFlux2KleinProvider,
    NvidiaFlux3KleinProvider,
    NvidiaQwenImageEditProvider,
)
from app.services.processing.schemas.provider import ProcessingParameters  # noqa: E402


def classify_result(status_code: int, body_text: str) -> str:
    lower = body_text.lower()
    if status_code == 200:
        return "SUCCESS (200)"
    if status_code in (401, 403):
        return f"NVIDIA_ACCOUNT_AUTH_ERROR ({status_code})"
    if status_code == 404:
        if "specified function in account" in lower or "function id" in lower:
            return "NVIDIA_ACCOUNT_ENTITLEMENT_404 (Function not provisioned for account)"
        return "NVIDIA_GATEWAY_ROUTE_404 (Endpoint route does not exist on ai.api.nvidia.com)"
    if status_code == 422:
        if "expected: example_id" in lower:
            return "HOSTED_PREVIEW_EXAMPLE_ONLY (422: Hosted preview rejects custom base64/asset_id)"
        return f"APPLICATION_PAYLOAD_ERROR (422): {body_text[:200]}"
    return f"HTTP_{status_code}: {body_text[:200]}"


def main() -> int:
    settings = get_settings()
    api_key = settings.NVIDIA_API_KEY.strip()
    if not api_key:
        print("NVIDIA_API_KEY is NOT configured in backend/.env. Aborting diagnostic.")
        return 1

    print("NVIDIA_API_KEY configured: True (value redacted)")
    buf = BytesIO()
    Image.new("RGB", (128, 128), (60, 75, 90)).save(buf, format="PNG")
    img_bytes = buf.getvalue()
    data_uri = "data:image/png;base64," + base64.b64encode(img_bytes).decode("ascii")
    params = ProcessingParameters(prompt="Sharpen CCTV frame clarity")

    probes = [
        ("qwen-image-edit", NvidiaQwenImageEditProvider()),
        ("flux.1-kontext-dev", NvidiaFlux1KontextDevProvider()),
        ("flux.2-klein-4b", NvidiaFlux2KleinProvider()),
        ("flux-3-image-klein", NvidiaFlux3KleinProvider()),
    ]

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    with httpx.Client(timeout=45.0) as client:
        for name, prov in probes:
            payload = prov._build_payload(data_uri, img_bytes, params)  # noqa: SLF001
            t0 = time.perf_counter()
            try:
                res = client.post(prov.endpoint_url, headers=headers, json=payload)
                ms = int((time.perf_counter() - t0) * 1000)
                verdict = classify_result(res.status_code, res.text)
                print(
                    f"[{name}] endpoint={prov.endpoint_url} | license_ok={prov.license_allowed_for_cctv} | "
                    f"http={res.status_code} ({ms}ms) -> {verdict}"
                )
            except Exception as exc:
                print(f"[{name}] endpoint={prov.endpoint_url} -> NETWORK_ERROR: {type(exc).__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
