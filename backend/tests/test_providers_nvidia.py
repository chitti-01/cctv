import base64
import os

import httpx
import pytest

from app.core.config import BACKEND_DIR, ENV_FILE_PATH, get_settings
from app.services.processing.base import ProviderError
from app.services.processing.providers.nvidia_provider import (
    NvidiaFlux1DevCatalog,
    NvidiaFlux1KontextDevProvider,
    NvidiaFlux1SchnellCatalog,
    NvidiaFlux2KleinProvider,
    NvidiaFlux3KleinProvider,
    NvidiaQwenImageEdit2509Catalog,
    NvidiaQwenImageEdit2511Catalog,
    NvidiaQwenImageEditProvider,
)
from app.services.processing.schemas.provider import ProcessingParameters
from tests.conftest import login_headers, make_test_image_bytes


def _enable_nvidia(monkeypatch: pytest.MonkeyPatch, key: str = "nvapi-test-secret-12345") -> None:
    monkeypatch.setenv("AI_PROVIDER_ENABLED", "true")
    monkeypatch.setenv("NVIDIA_API_KEY", key)
    monkeypatch.setenv("AI_MAX_RETRIES", "2")
    get_settings.cache_clear()


def test_nvidia_individual_payload_schemas_not_reused():
    img_bytes = make_test_image_bytes("PNG", (120, 80))
    data_uri = "data:image/png;base64," + base64.b64encode(img_bytes).decode("ascii")

    # 1. Qwen Image Edit schema
    qwen_payload = NvidiaQwenImageEditProvider()._build_payload(
        data_uri,
        img_bytes,
        ProcessingParameters(prompt="Sharpen badge", negative_prompt="blurry", steps=35, seed=42),
    )
    assert set(qwen_payload.keys()) == {"prompt", "image", "steps", "cfg_scale", "seed", "negative_prompt"}
    assert qwen_payload["cfg_scale"] == 4.0
    assert qwen_payload["steps"] == 35
    assert qwen_payload["seed"] == 42

    # 2. FLUX.1 Kontext Dev schema
    kontext_payload = NvidiaFlux1KontextDevProvider()._build_payload(
        data_uri,
        img_bytes,
        ProcessingParameters(prompt="Improve corridor detail", steps=25, seed=7),
    )
    assert set(kontext_payload.keys()) == {
        "prompt",
        "image",
        "aspect_ratio",
        "cfg_scale",
        "steps",
        "seed",
        "samples",
    }
    assert kontext_payload["aspect_ratio"] == "match_input_image"
    assert kontext_payload["cfg_scale"] == 3.5
    assert kontext_payload["samples"] == 1

    # 3. FLUX.2 Klein 4B schema (must NOT include mode, seed, or samples; cfg_scale >= 1.0; steps 1..4)
    f2_payload = NvidiaFlux2KleinProvider()._build_payload(
        data_uri,
        img_bytes,
        ProcessingParameters(prompt="Enhance gate", steps=40, seed=99),
    )
    assert set(f2_payload.keys()) == {"prompt", "image", "width", "height", "cfg_scale", "steps"}
    assert "mode" not in f2_payload
    assert "seed" not in f2_payload
    assert "samples" not in f2_payload
    assert f2_payload["cfg_scale"] >= 1.0
    assert f2_payload["steps"] == 4
    assert 768 <= f2_payload["width"] <= 1344
    assert 768 <= f2_payload["height"] <= 1344

    # 4. FLUX.3 Image Klein schema (must use mode='i2i', forbid seed, omit cfg_scale and negative_prompt)
    f3_payload = NvidiaFlux3KleinProvider()._build_payload(
        data_uri,
        img_bytes,
        ProcessingParameters(prompt="Enhance gate", negative_prompt="noise", seed=12, steps=16),
    )
    assert set(f3_payload.keys()) == {"mode", "prompt", "image", "width", "height", "steps", "samples"}
    assert f3_payload["mode"] == "i2i"
    assert f3_payload["steps"] == 16
    assert "seed" not in f3_payload
    assert "cfg_scale" not in f3_payload
    assert "negative_prompt" not in f3_payload


def test_mocked_nvidia_http_404_classification_and_never_retried(monkeypatch: pytest.MonkeyPatch):
    _enable_nvidia(monkeypatch)
    calls = {"count": 0}

    # Case A: NVCF account entitlement 404 -> account_entitlement_not_found, called ONCE (no retry)
    def nvcf_404_handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(
            404,
            json={
                "status": 404,
                "title": "Not Found",
                "detail": "Function id 'c173de37-785b-4487-8db5-b0ea0013fa6d' version 'null': Specified function in account 'acct' is not found",
            },
        )

    p = NvidiaFlux1KontextDevProvider(client_factory=lambda: httpx.Client(transport=httpx.MockTransport(nvcf_404_handler)))
    with pytest.raises(ProviderError) as exc_nvcf:
        p._execute_http_inference(make_test_image_bytes(), "image/png", ProcessingParameters())
    assert exc_nvcf.value.http_status == 404
    assert exc_nvcf.value.error_category == "account_entitlement_not_found"
    assert calls["count"] == 1  # confirmed 404 is NEVER retried

    # Case B: Gateway route 404 -> endpoint_not_found, called ONCE (no retry)
    calls["count"] = 0

    def route_404_handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(404, text="404 page not found\n")

    pq = NvidiaQwenImageEditProvider(client_factory=lambda: httpx.Client(transport=httpx.MockTransport(route_404_handler)))
    with pytest.raises(ProviderError) as exc_route:
        pq._execute_http_inference(make_test_image_bytes(), "image/png", ProcessingParameters())
    assert exc_route.value.http_status == 404
    assert exc_route.value.error_category == "endpoint_not_found"
    assert calls["count"] == 1


def test_mocked_nvidia_http_inference_decode_and_secret_scrubbing(monkeypatch: pytest.MonkeyPatch):
    secret = "nvapi-very-secret-key-999"
    _enable_nvidia(monkeypatch, key=secret)
    out_png = make_test_image_bytes("PNG", (256, 192))
    out_b64 = base64.b64encode(out_png).decode("ascii")
    captured = {}

    def ok_handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"artifacts": [{"base64": out_b64, "finishReason": "SUCCESS"}]})

    p2 = NvidiaFlux2KleinProvider(client_factory=lambda: httpx.Client(transport=httpx.MockTransport(ok_handler)))
    res = p2._execute_http_inference(make_test_image_bytes(), "image/png", ProcessingParameters())
    assert captured["url"] == "https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.2-klein-4b"
    assert captured["auth"] == f"Bearer {secret}"
    assert res.output_width == 256
    assert res.output_height == 192
    assert "GENERATIVE AI RECONSTRUCTION" in res.disclosure

    # 401 scrubs secret
    t401 = httpx.MockTransport(lambda req: httpx.Response(401, text=f"bad token {secret}"))
    with pytest.raises(ProviderError) as exc401:
        NvidiaFlux2KleinProvider(client_factory=lambda: httpx.Client(transport=t401))._execute_http_inference(
            make_test_image_bytes(), "image/png", ProcessingParameters()
        )
    assert exc401.value.error_category == "invalid_credentials"
    assert secret not in str(exc401.value)
    assert secret not in (exc401.value.details or "")

    # 429 rate limit
    t429 = httpx.MockTransport(lambda req: httpx.Response(429, text="rate limit"))
    with pytest.raises(ProviderError) as exc429:
        NvidiaFlux2KleinProvider(client_factory=lambda: httpx.Client(transport=t429))._execute_http_inference(
            make_test_image_bytes(), "image/png", ProcessingParameters()
        )
    assert exc429.value.error_category == "rate_limited"


def test_nvidia_licensing_and_catalog_blocks_enforced(test_env, monkeypatch: pytest.MonkeyPatch):
    _enable_nvidia(monkeypatch)
    client = test_env["client"]
    hdr = login_headers(client, "investigator1@campus.edu", "TestPass!2026")

    providers = client.get("/api/v1/processing/providers", headers=hdr).json()
    by_model = {p["model_name"]: p for p in providers if p["provider_name"] == "nvidia"}

    # FLUX.3 Image Klein & FLUX.1 Kontext Dev MUST be blocked by BFL Usage Policy (surveillance prohibition)
    for blocked in ("flux-3-image-klein", "flux.1-kontext-dev"):
        assert by_model[blocked]["selectable"] is False
        assert by_model[blocked]["license_allowed_for_cctv"] is False
        assert by_model[blocked]["model_category"] == "license_restricted"
        res_sel = client.put(
            "/api/v1/processing/active-provider",
            json={"provider_name": "nvidia", "model_name": blocked},
            headers=hdr,
        )
        assert res_sel.status_code == 400

    # FLUX.2 Klein 4B is Apache 2.0, hosted preview demo-only (rejects custom CCTV uploads)
    assert by_model["flux.2-klein-4b"]["license_name"] == "Apache 2.0"
    assert by_model["flux.2-klein-4b"]["license_allowed_for_cctv"] is True
    assert by_model["flux.2-klein-4b"]["model_category"] == "hosted_preview_demo_only"
    assert by_model["flux.2-klein-4b"]["selectable"] is False

    # Qwen Image Edit family is Apache 2.0, self-hosted NIM only
    for qm in ("qwen-image-edit", "qwen-image-edit-2509", "qwen-image-edit-2511"):
        assert by_model[qm]["license_name"] == "Apache 2.0"
        assert by_model[qm]["license_allowed_for_cctv"] is True
        assert by_model[qm]["deployment_type"] == "self_hosted"
        assert by_model[qm]["selectable"] is False

    # Category C generation-only models remain non-selectable
    for gm in ("flux.1-dev", "flux.1-schnell"):
        assert by_model[gm]["supports_image_editing"] is False
        assert by_model[gm]["selectable"] is False

    # Direct process_image() on license-restricted & non-selectable models refuses without HTTP calls
    for cls in (
        NvidiaFlux3KleinProvider,
        NvidiaFlux1KontextDevProvider,
        NvidiaFlux2KleinProvider,
        NvidiaQwenImageEditProvider,
        NvidiaQwenImageEdit2509Catalog,
        NvidiaQwenImageEdit2511Catalog,
        NvidiaFlux1DevCatalog,
        NvidiaFlux1SchnellCatalog,
    ):
        with pytest.raises(ProviderError):
            cls().process_image(make_test_image_bytes(), "image/png", "x.png", ProcessingParameters())


def test_env_path_cwd_independence_and_credentials_presence(monkeypatch: pytest.MonkeyPatch):
    assert ENV_FILE_PATH == BACKEND_DIR / ".env"
    prev_cwd = os.getcwd()
    try:
        os.chdir(BACKEND_DIR.parent)
        monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-mock-presence-check")
        get_settings.cache_clear()
        st = NvidiaFlux2KleinProvider().get_provider_status()
        assert st.credentials_configured is True
        assert st.available is False
        assert st.selectable is False
    finally:
        os.chdir(prev_cwd)
        get_settings.cache_clear()
