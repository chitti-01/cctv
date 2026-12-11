import json

import httpx
import pytest

from app.core.config import get_settings
from app.services.processing.base import ProviderError
from app.services.processing.providers.replicate_provider import ReplicateRealEsrganProvider
from app.services.processing.schemas.provider import ProcessingParameters
from tests.conftest import make_test_image_bytes


def _enable_replicate(monkeypatch: pytest.MonkeyPatch, token: str = "r8_test_token_12345") -> None:
    monkeypatch.setenv("AI_PROVIDER_ENABLED", "true")
    monkeypatch.setenv("REPLICATE_API_TOKEN", token)
    get_settings.cache_clear()


def test_replicate_real_esrgan_full_prediction_flow_and_face_enhance_default(monkeypatch: pytest.MonkeyPatch):
    _enable_replicate(monkeypatch)
    out_png = make_test_image_bytes("PNG", (200, 160))
    requests_seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        requests_seen.append((request.method, url, request.headers.get("authorization")))
        if request.method == "GET" and url == "https://api.replicate.com/v1/models/nightmareai/real-esrgan":
            return httpx.Response(200, json={"latest_version": {"id": "ver_dynamic_999"}})
        if request.method == "POST" and url == "https://api.replicate.com/v1/predictions":
            body = json.loads(request.content.decode("utf-8"))
            assert body["version"] == "ver_dynamic_999"
            assert body["input"]["image"].startswith("data:image/png;base64,")
            assert body["input"]["scale"] == 2
            assert body["input"]["face_enhance"] is False
            return httpx.Response(
                201,
                json={
                    "id": "pred_1",
                    "status": "starting",
                    "urls": {"get": "https://api.replicate.com/v1/predictions/pred_1"},
                },
            )
        if request.method == "GET" and url == "https://api.replicate.com/v1/predictions/pred_1":
            return httpx.Response(
                200,
                json={
                    "id": "pred_1",
                    "status": "succeeded",
                    "output": "https://replicate.delivery/pbxt/mock/out.png",
                    "metrics": {"predict_time": 2.345},
                },
            )
        if request.method == "GET" and url == "https://replicate.delivery/pbxt/mock/out.png":
            return httpx.Response(200, content=out_png)
        raise AssertionError(f"Unexpected request: {request.method} {url}")

    transport = httpx.MockTransport(handler)
    provider = ReplicateRealEsrganProvider(
        client_factory=lambda: httpx.Client(transport=transport),
        poll_interval_seconds=0.01,
    )
    res = provider.process_image(
        make_test_image_bytes("PNG", (100, 80)),
        "image/png",
        "hall.png",
        ProcessingParameters(upscale_factor=2),
    )

    assert res.provider_name == "replicate"
    assert res.model_name == "nightmareai/real-esrgan"
    assert res.output_width == 200
    assert res.output_height == 160
    assert res.metrics.provider_duration_ms == 2345
    assert res.metrics.upload_duration_ms is not None
    assert res.metrics.download_duration_ms is not None
    assert res.metrics.http_status == 200
    assert requests_seen[0][2] == "Bearer r8_test_token_12345"


def test_replicate_failed_prediction_and_timeout(monkeypatch: pytest.MonkeyPatch):
    _enable_replicate(monkeypatch)

    def fail_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "GET" and url.endswith("/real-esrgan"):
            return httpx.Response(200, json={"latest_version": {"id": "v1"}})
        if request.method == "POST":
            return httpx.Response(
                201,
                json={"id": "p_fail", "status": "processing", "urls": {"get": "https://api.replicate.com/v1/predictions/p_fail"}},
            )
        return httpx.Response(200, json={"id": "p_fail", "status": "failed", "error": "CUDA out of memory"})

    p_fail = ReplicateRealEsrganProvider(
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(fail_handler)),
        poll_interval_seconds=0.01,
    )
    with pytest.raises(ProviderError) as exc_fail:
        p_fail.process_image(make_test_image_bytes(), "image/png", "x.png", ProcessingParameters())
    assert exc_fail.value.error_category == "provider_error"
    assert "CUDA out of memory" in exc_fail.value.message

    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    p_to = ReplicateRealEsrganProvider(
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(timeout_handler)),
        poll_interval_seconds=0.01,
    )
    with pytest.raises(ProviderError) as exc_to:
        p_to.process_image(make_test_image_bytes(), "image/png", "x.png", ProcessingParameters())
    assert exc_to.value.error_category == "timeout"
