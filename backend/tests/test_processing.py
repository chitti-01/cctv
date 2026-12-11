import hashlib

from tests.conftest import login_headers, make_test_image_bytes


def test_local_cv_processing_preserves_original_and_records_history(test_env):
    client = test_env["client"]
    hdr = login_headers(client, "investigator1@campus.edu", "TestPass!2026")

    orig_bytes = make_test_image_bytes("PNG", (100, 80))
    orig_sha = hashlib.sha256(orig_bytes).hexdigest()

    up = client.post(
        "/api/v1/images/upload",
        files={"files": ("evidence.png", orig_bytes, "image/png")},
        headers=hdr,
    )
    assert up.status_code == 201
    image_id = up.json()[0]["id"]

    # Reject unconfigured external AI provider cleanly
    bad_prov = client.post(
        "/api/v1/processing/jobs",
        json={"image_id": image_id, "provider_id": "nvidia_nim"},
        headers=hdr,
    )
    assert bad_prov.status_code == 400

    # Process with 2x upscaling + conventional operations
    job_res = client.post(
        "/api/v1/processing/jobs",
        json={
            "image_id": image_id,
            "provider_id": "local_opencv",
            "parameters": {
                "upscale_factor": 2,
                "auto_enhance": False,
                "sharpen": 0.4,
                "denoise": 0.25,
                "deblur": 0.2,
                "contrast": 0.15,
                "brightness": 0.05,
                "restoration": True,
            },
        },
        headers=hdr,
    )
    assert job_res.status_code == 201
    job = job_res.json()
    assert job["status"] == "completed"
    assert job["processing_method"] == "conventional"
    assert job["output_width"] == 200
    assert job["output_height"] == 160
    assert "IMAGE RESTORED" in job["disclosure"]

    # Download processed output
    out_res = client.get(f"/api/v1/processing/jobs/{job['id']}/output?download=true", headers=hdr)
    assert out_res.status_code == 200
    assert len(out_res.content) > 0
    assert out_res.content != orig_bytes

    # Original evidence remains 100% untouched
    dl_orig = client.get(f"/api/v1/images/{image_id}/original", headers=hdr)
    assert dl_orig.status_code == 200
    assert hashlib.sha256(dl_orig.content).hexdigest() == orig_sha

    # Processing history recorded
    hist = client.get(f"/api/v1/processing/history?image_id={image_id}", headers=hdr)
    assert hist.status_code == 200
    entries = hist.json()
    assert len(entries) == 1
    assert entries[0]["job_id"] == job["id"]
    assert entries[0]["processing_method"] == "conventional"
    assert entries[0]["status"] == "completed"

    # Pre-processing DELETE is now blocked because processing history exists
    del_attempt = client.delete(f"/api/v1/images/{image_id}", headers=hdr)
    assert del_attempt.status_code == 409

    # Test auto_enhance 4x
    job4 = client.post(
        "/api/v1/processing/jobs",
        json={
            "image_id": image_id,
            "provider_id": "local_opencv",
            "parameters": {"upscale_factor": 4, "auto_enhance": True},
        },
        headers=hdr,
    )
    assert job4.status_code == 201
    assert job4.json()["output_width"] == 400
    assert job4.json()["output_height"] == 320
