import hashlib

import httpx
import pytest

from app.core.config import get_settings
from app.services.processing.providers.stability_provider import StabilityFastProvider
from app.services.processing.registry import provider_registry
from tests.conftest import login_headers, make_test_image_bytes


def test_single_active_provider_enforcement_no_fallback_and_immutability(test_env, monkeypatch: pytest.MonkeyPatch):
    client = test_env["client"]
    hdr = login_headers(client, "investigator1@campus.edu", "TestPass!2026")

    orig_bytes = make_test_image_bytes("PNG", (120, 90))
    orig_sha = hashlib.sha256(orig_bytes).hexdigest()

    up = client.post(
        "/api/v1/images/upload",
        files={"files": ("parking.png", orig_bytes, "image/png")},
        headers=hdr,
    )
    assert up.status_code == 201
    img_id = up.json()[0]["id"]

    # Default active engine is local:local-processing.
    # Attempting to invoke Stability Fast Upscaler while local is active MUST return 409 Conflict.
    mismatch = client.post(
        "/api/v1/processing/jobs",
        json={
            "image_id": img_id,
            "provider_name": "stability",
            "model_name": "fast-upscaler",
        },
        headers=hdr,
    )
    assert mismatch.status_code == 409

    # Switch active engine to Stability Fast Upscaler without credentials -> unavailable
    sw = client.put(
        "/api/v1/processing/active-provider",
        json={"provider_name": "stability", "model_name": "fast-upscaler"},
        headers=hdr,
    )
    assert sw.status_code == 200
    assert sw.json()["provider"]["active"] is True
    assert sw.json()["provider"]["configured"] is False

    # Processing must fail cleanly (NOT fall back to local!)
    unavail = client.post(
        "/api/v1/processing/jobs",
        json={"image_id": img_id},
        headers=hdr,
    )
    assert unavail.status_code == 400

    # Enable Stability with mocked failing 500 endpoint -> job fails with real error, NO fallback
    monkeypatch.setenv("AI_PROVIDER_ENABLED", "true")
    monkeypatch.setenv("STABILITY_API_KEY", "sk-stability-mock-secret")
    monkeypatch.setenv("AI_MAX_RETRIES", "0")
    get_settings.cache_clear()

    fail_transport = httpx.MockTransport(lambda req: httpx.Response(500, text="upstream down"))
    orig_provider = provider_registry.get_provider("stability:fast-upscaler")
    provider_registry._providers["stability:fast-upscaler"] = StabilityFastProvider(  # noqa: SLF001
        client_factory=lambda: httpx.Client(transport=fail_transport)
    )
    try:
        failed_job = client.post(
            "/api/v1/processing/jobs",
            json={"image_id": img_id},
            headers=hdr,
        )
        assert failed_job.status_code == 201
        jdata = failed_job.json()
        assert jdata["status"] == "failed"
        assert jdata["provider_name"] == "stability"
        assert jdata["model_name"] == "fast-upscaler"
        assert jdata["http_status"] == 500
        assert jdata["error_category"] == "provider_error"

        # Verify history captured benchmark + error details
        hist = client.get(f"/api/v1/processing/history?image_id={img_id}", headers=hdr).json()
        assert len(hist) == 1
        assert hist[0]["provider_name"] == "stability"
        assert hist[0]["model_name"] == "fast-upscaler"
        assert hist[0]["http_status"] == 500
        assert hist[0]["error_category"] == "provider_error"
    finally:
        provider_registry._providers["stability:fast-upscaler"] = orig_provider  # noqa: SLF001

    # Original image SHA-256 remains completely unmodified
    ver = client.get(f"/api/v1/images/{img_id}/verify", headers=hdr)
    assert ver.status_code == 200
    assert ver.json()["intact"] is True
    assert ver.json()["actual_sha256"] == orig_sha

    # Also verify AI_MAX_UPLOAD_MB enforcement
    monkeypatch.setenv("AI_MAX_UPLOAD_MB", "0")
    get_settings.cache_clear()
    too_big = client.post(
        "/api/v1/processing/jobs",
        json={"image_id": img_id},
        headers=hdr,
    )
    assert too_big.status_code == 413
