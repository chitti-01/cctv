import base64
import hashlib
from io import BytesIO
import re

import httpx
from PIL import Image
import pytest

from app.core.config import get_settings
from app.services.processing.base import ProviderError
from app.services.processing.providers.stability_provider import (
    STABILITY_MAX_INPUT_PIXELS,
    StabilityConservativeProvider,
    StabilityCreativeProvider,
    StabilityFastProvider,
    compute_stability_target_dimensions,
    prepare_image_for_stability,
)
from app.services.processing.registry import provider_registry
from app.services.processing.schemas.provider import ProcessingParameters
from tests.conftest import login_headers, make_test_image_bytes


def _extract_multipart_image_bytes(body: bytes, content_type: str) -> bytes:
    match = re.search(r"boundary=([^\s;]+)", content_type or "")
    assert match, f"Missing multipart boundary in {content_type}"
    boundary = match.group(1).strip('"').encode("ascii")
    for part in body.split(b"--" + boundary):
        if b'name="image"' in part:
            _, _, payload = part.partition(b"\r\n\r\n")
            return payload[:-2] if payload.endswith(b"\r\n") else payload
    raise AssertionError("No image field found in multipart payload")


def _enable_stability(monkeypatch: pytest.MonkeyPatch, key: str = "sk-stability-test-9876") -> None:
    monkeypatch.setenv("AI_PROVIDER_ENABLED", "true")
    monkeypatch.setenv("STABILITY_API_KEY", key)
    monkeypatch.setenv("AI_MAX_RETRIES", "0")
    get_settings.cache_clear()


def test_stability_fast_and_conservative_multipart_and_binary_response(monkeypatch: pytest.MonkeyPatch):
    _enable_stability(monkeypatch)
    out_png = make_test_image_bytes("PNG", (320, 240))
    captured = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(
            {
                "url": str(request.url),
                "auth": request.headers.get("authorization"),
                "content_type": request.headers.get("content-type"),
                "body": request.content,
            }
        )
        return httpx.Response(200, headers={"content-type": "image/png"}, content=out_png)

    transport = httpx.MockTransport(handler)
    fast = StabilityFastProvider(client_factory=lambda: httpx.Client(transport=transport))
    r_fast = fast.process_image(make_test_image_bytes("PNG", (80, 60)), "image/png", "cam.png", ProcessingParameters())

    assert captured[0]["url"] == "https://api.stability.ai/v2beta/stable-image/upscale/fast"
    assert captured[0]["auth"] == "Bearer sk-stability-test-9876"
    assert "multipart/form-data; boundary=" in (captured[0]["content_type"] or "")
    assert b'name="image"' in captured[0]["body"]
    assert r_fast.output_width == 320
    assert r_fast.output_height == 240
    assert r_fast.metrics.cost_estimate == 0.02
    assert r_fast.metrics.upload_duration_ms is None
    assert r_fast.metrics.provider_duration_ms is None
    assert r_fast.metrics.download_duration_ms is not None

    cons = StabilityConservativeProvider(client_factory=lambda: httpx.Client(transport=transport))
    r_cons = cons.process_image(
        make_test_image_bytes("PNG", (80, 60)),
        "image/png",
        "cam.png",
        ProcessingParameters(prompt="Preserve fence lettering", creativity=0.25),
    )
    assert captured[1]["url"] == "https://api.stability.ai/v2beta/stable-image/upscale/conservative"
    assert b'name="creativity"' in captured[1]["body"]
    assert r_cons.output_width == 320
    assert r_cons.metrics.cost_estimate == 0.40
    assert r_cons.metrics.upload_duration_ms is None
    assert r_cons.metrics.provider_duration_ms is None
    assert r_cons.metrics.download_duration_ms is not None


def test_stability_creative_async_polling_and_json_response(monkeypatch: pytest.MonkeyPatch):
    _enable_stability(monkeypatch)
    out_png = make_test_image_bytes("PNG", (400, 300))
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        if request.method == "POST":
            return httpx.Response(200, json={"id": "gen-abc-123"})
        if len(calls) == 2:
            return httpx.Response(202, json={"status": "in-progress"})
        return httpx.Response(
            200,
            json={
                "image": base64.b64encode(out_png).decode("ascii"),
                "finish_reason": "SUCCESS",
            },
        )

    transport = httpx.MockTransport(handler)
    creative = StabilityCreativeProvider(
        client_factory=lambda: httpx.Client(transport=transport),
        poll_interval_seconds=0.01,
    )
    res = creative.process_image(make_test_image_bytes("PNG", (100, 75)), "image/png", "gate.png", ProcessingParameters())

    assert calls == [
        ("POST", "https://api.stability.ai/v2beta/stable-image/upscale/creative"),
        ("GET", "https://api.stability.ai/v2beta/stable-image/upscale/creative/result/gen-abc-123"),
        ("GET", "https://api.stability.ai/v2beta/stable-image/upscale/creative/result/gen-abc-123"),
    ]
    assert res.output_width == 400
    assert res.output_height == 300
    assert res.metrics.http_status == 200
    assert res.metrics.upload_duration_ms is not None
    assert res.metrics.download_duration_ms is not None
    assert res.metrics.cost_estimate == 0.60


@pytest.mark.parametrize(
    "status_code,expected_category",
    [
        (400, "validation_error"),
        (401, "invalid_credentials"),
        (402, "insufficient_credits"),
        (403, "content_moderation"),
        (413, "payload_too_large"),
        (422, "unsupported_input"),
        (429, "rate_limited"),
        (500, "provider_error"),
    ],
)
def test_stability_http_error_mapping(
    monkeypatch: pytest.MonkeyPatch,
    status_code: int,
    expected_category: str,
):
    _enable_stability(monkeypatch)
    transport = httpx.MockTransport(lambda req: httpx.Response(status_code, text="error body"))
    provider = StabilityFastProvider(client_factory=lambda: httpx.Client(transport=transport))
    with pytest.raises(ProviderError) as exc:
        provider.process_image(make_test_image_bytes(), "image/png", "x.png", ProcessingParameters())
    assert exc.value.error_category == expected_category
    assert exc.value.http_status == status_code
    assert "sk-stability-test-9876" not in exc.value.message
    if status_code == 402:
        assert "2 credits" in exc.value.message


def test_stability_binary_finish_reason_content_filtered(monkeypatch: pytest.MonkeyPatch):
    _enable_stability(monkeypatch)
    out_png = make_test_image_bytes("PNG", (128, 128))
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(
            200,
            headers={"content-type": "image/png", "finish-reason": "CONTENT_FILTERED"},
            content=out_png,
        )
    )
    provider = StabilityConservativeProvider(client_factory=lambda: httpx.Client(transport=transport))
    with pytest.raises(ProviderError) as exc:
        provider.process_image(make_test_image_bytes(), "image/png", "x.png", ProcessingParameters())
    assert exc.value.error_category == "content_moderation"
    assert exc.value.http_status == 200


def test_stability_oversized_1280x960_auto_downscaled_and_aspect_preserved(monkeypatch: pytest.MonkeyPatch):
    _enable_stability(monkeypatch)
    orig_bytes = make_test_image_bytes("PNG", (1280, 960))
    orig_sha = hashlib.sha256(orig_bytes).hexdigest()
    out_png = make_test_image_bytes("PNG", (1182, 886))
    captured = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append((request.headers.get("content-type"), request.content))
        return httpx.Response(200, headers={"content-type": "image/png"}, content=out_png)

    provider = StabilityFastProvider(client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    res = provider.process_image(orig_bytes, "image/png", "cctv_1280x960.png", ProcessingParameters())

    sent_img_bytes = _extract_multipart_image_bytes(captured[0][1], captured[0][0] or "")
    with Image.open(BytesIO(sent_img_bytes)) as sent_img:
        sent_w, sent_h = sent_img.size
        sent_fmt = sent_img.format

    assert sent_fmt == "PNG"
    assert (sent_w, sent_h) == (1182, 886)
    assert sent_w * sent_h <= STABILITY_MAX_INPUT_PIXELS
    assert abs((sent_w / sent_h) - (1280 / 960)) < 0.01
    assert hashlib.sha256(orig_bytes).hexdigest() == orig_sha
    assert res.input_metadata is not None
    assert res.input_metadata["original_width"] == 1280
    assert res.input_metadata["original_height"] == 960
    assert res.input_metadata["provider_input_width"] == 1182
    assert res.input_metadata["provider_input_height"] == 886
    assert res.input_metadata["downscaled"] is True
    assert res.input_metadata["original_sha256"] == orig_sha


def test_stability_oversized_preserves_jpeg_and_webp_formats():
    jpg_bytes = make_test_image_bytes("JPEG", (1920, 1080))
    prep_jpg = prepare_image_for_stability(jpg_bytes, "image/jpeg", "gate.jpg")
    assert prep_jpg.mime_type == "image/jpeg"
    assert prep_jpg.metadata["format"] == "JPEG"
    assert prep_jpg.metadata["downscaled"] is True
    assert prep_jpg.metadata["provider_input_width"] == 1365
    assert prep_jpg.metadata["provider_input_height"] == 768
    assert 1365 * 768 <= STABILITY_MAX_INPUT_PIXELS
    with Image.open(BytesIO(prep_jpg.image_bytes)) as out_jpg:
        assert out_jpg.format == "JPEG"
        assert out_jpg.size == (1365, 768)

    webp_bytes = make_test_image_bytes("WEBP", (1920, 1080))
    prep_webp = prepare_image_for_stability(webp_bytes, "image/webp", "gate.webp")
    assert prep_webp.mime_type == "image/webp"
    assert prep_webp.metadata["format"] == "WEBP"
    with Image.open(BytesIO(prep_webp.image_bytes)) as out_webp:
        assert out_webp.format == "WEBP"
        assert out_webp.size == (1365, 768)


def test_stability_undersized_and_exact_boundary_not_upscaled():
    small_bytes = make_test_image_bytes("PNG", (320, 240))
    prep_small = prepare_image_for_stability(small_bytes, "image/png", "small.png")
    assert prep_small.image_bytes == small_bytes
    assert prep_small.metadata["downscaled"] is False
    assert prep_small.metadata["provider_input_width"] == 320
    assert prep_small.metadata["provider_input_height"] == 240

    boundary_bytes = make_test_image_bytes("PNG", (1024, 1024))
    prep_boundary = prepare_image_for_stability(boundary_bytes, "image/png", "exact.png")
    assert prep_boundary.image_bytes == boundary_bytes
    assert prep_boundary.metadata["downscaled"] is False
    assert prep_boundary.metadata["provider_input_pixels"] == STABILITY_MAX_INPUT_PIXELS


def test_stability_unusually_shaped_images():
    wide_bytes = make_test_image_bytes("PNG", (4000, 400))
    prep_wide = prepare_image_for_stability(wide_bytes, "image/png", "wide.png")
    w_wide = prep_wide.metadata["provider_input_width"]
    h_wide = prep_wide.metadata["provider_input_height"]
    assert w_wide * h_wide <= STABILITY_MAX_INPUT_PIXELS
    assert abs((w_wide / h_wide) - (4000 / 400)) < 0.05

    tall_bytes = make_test_image_bytes("PNG", (300, 5000))
    prep_tall = prepare_image_for_stability(tall_bytes, "image/png", "tall.png")
    w_tall = prep_tall.metadata["provider_input_width"]
    h_tall = prep_tall.metadata["provider_input_height"]
    assert w_tall * h_tall <= STABILITY_MAX_INPUT_PIXELS
    assert abs((w_tall / h_tall) - (300 / 5000)) < 0.01

    assert compute_stability_target_dimensions(1_200_000, 1) == (STABILITY_MAX_INPUT_PIXELS, 1)


def test_stability_exif_orientation_handled_for_oversized_and_undersized():
    def _jpeg_with_exif_rot90(size: tuple[int, int]) -> bytes:
        img = Image.new("RGB", size, color=(60, 80, 100))
        exif = Image.Exif()
        exif[274] = 6  # 90 deg CW rotation -> logical dimensions swap width & height
        buf = BytesIO()
        img.save(buf, format="JPEG", exif=exif)
        return buf.getvalue()

    big_rot = _jpeg_with_exif_rot90((1280, 960))
    prep_big = prepare_image_for_stability(big_rot, "image/jpeg", "rot_big.jpg")
    assert prep_big.metadata["exif_transposed"] is True
    assert prep_big.metadata["original_width"] == 960
    assert prep_big.metadata["original_height"] == 1280
    assert prep_big.metadata["provider_input_width"] == 886
    assert prep_big.metadata["provider_input_height"] == 1182
    assert prep_big.metadata["downscaled"] is True

    small_rot = _jpeg_with_exif_rot90((400, 300))
    prep_small = prepare_image_for_stability(small_rot, "image/jpeg", "rot_small.jpg")
    assert prep_small.metadata["exif_transposed"] is True
    assert prep_small.metadata["original_width"] == 300
    assert prep_small.metadata["original_height"] == 400
    assert prep_small.metadata["provider_input_width"] == 300
    assert prep_small.metadata["provider_input_height"] == 400
    assert prep_small.metadata["downscaled"] is False


def test_stability_corrupted_image_raises_clear_validation_error(monkeypatch: pytest.MonkeyPatch):
    _enable_stability(monkeypatch)
    called = False

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200)

    provider = StabilityFastProvider(client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(ProviderError) as exc:
        provider.process_image(b"not-a-valid-image", "image/png", "corrupt.png", ProcessingParameters())
    assert exc.value.error_category == "validation_error"
    assert "decode or preprocess" in exc.value.message
    assert called is False


def test_stability_creative_upscaler_also_preprocesses_oversized(monkeypatch: pytest.MonkeyPatch):
    _enable_stability(monkeypatch)
    orig_bytes = make_test_image_bytes("PNG", (1280, 960))
    out_png = make_test_image_bytes("PNG", (1182, 886))
    captured = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            captured.append((request.headers.get("content-type"), request.content))
            return httpx.Response(200, json={"id": "gen-pre-1"})
        return httpx.Response(200, headers={"content-type": "image/png"}, content=out_png)

    creative = StabilityCreativeProvider(
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)),
        poll_interval_seconds=0.01,
    )
    res = creative.process_image(orig_bytes, "image/png", "big.png", ProcessingParameters())
    sent_bytes = _extract_multipart_image_bytes(captured[0][1], captured[0][0] or "")
    with Image.open(BytesIO(sent_bytes)) as sent_img:
        assert sent_img.size == (1182, 886)
    assert res.input_metadata is not None
    assert res.input_metadata["provider_input_width"] == 1182
    assert res.input_metadata["provider_input_height"] == 886


def test_stability_job_and_history_record_original_and_provider_dimensions_and_preserve_file(
    test_env, monkeypatch: pytest.MonkeyPatch
):
    client = test_env["client"]
    monkeypatch.setenv("AI_PROVIDER_ENABLED", "true")
    monkeypatch.setenv("STABILITY_API_KEY", "sk-stability-test-9876")
    get_settings.cache_clear()

    out_png = make_test_image_bytes("PNG", (1182, 886))
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(200, headers={"content-type": "image/png"}, content=out_png)
    )
    monkeypatch.setattr(
        provider_registry.get_provider("stability:fast-upscaler"),
        "_client_factory",
        lambda: httpx.Client(transport=transport),
    )

    headers = login_headers(client, "secadmin@campus.edu", "TestPass!2026")
    switch = client.put(
        "/api/v1/processing/active-provider",
        headers=headers,
        json={"provider_name": "stability", "model_name": "fast-upscaler"},
    )
    assert switch.status_code == 200, switch.text

    orig_bytes = make_test_image_bytes("PNG", (1280, 960))
    expected_sha = hashlib.sha256(orig_bytes).hexdigest()
    up = client.post(
        "/api/v1/images/upload",
        headers=headers,
        files={"files": ("cam_1280x960.png", orig_bytes, "image/png")},
    )
    assert up.status_code == 201, up.text
    image_id = up.json()[0]["id"]

    job_res = client.post(
        "/api/v1/processing/jobs",
        headers=headers,
        json={"image_id": image_id, "provider_name": "stability", "model_name": "fast-upscaler"},
    )
    assert job_res.status_code == 201, job_res.text
    job = job_res.json()
    assert job["status"] == "completed"
    assert job["original_width"] == 1280
    assert job["original_height"] == 960
    assert job["provider_input_width"] == 1182
    assert job["provider_input_height"] == 886
    assert job["provider_input_downscaled"] is True

    hist_res = client.get(f"/api/v1/processing/history?image_id={image_id}", headers=headers)
    assert hist_res.status_code == 200, hist_res.text
    hist = hist_res.json()[0]
    assert hist["original_width"] == 1280
    assert hist["original_height"] == 960
    assert hist["provider_input_width"] == 1182
    assert hist["provider_input_height"] == 886
    assert hist["provider_input_downscaled"] is True

    verify = client.get(f"/api/v1/images/{image_id}/verify", headers=headers)
    assert verify.status_code == 200
    assert verify.json()["intact"] is True
    assert verify.json()["actual_sha256"] == expected_sha

    orig_dl = client.get(f"/api/v1/images/{image_id}/original", headers=headers)
    assert orig_dl.status_code == 200
    assert hashlib.sha256(orig_dl.content).hexdigest() == expected_sha
