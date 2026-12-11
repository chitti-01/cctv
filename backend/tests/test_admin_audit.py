from tests.conftest import login_headers, make_test_image_bytes


def test_audit_trail_and_dashboard_stats(test_env):
    client = test_env["client"]
    admin_hdr = login_headers(client, "admin@campus-security.edu", "ChangeMe!2026")

    # Upload + Process + Download + Investigation Create
    up = client.post(
        "/api/v1/images/upload",
        files={"files": ("audit_cam.png", make_test_image_bytes("PNG"), "image/png")},
        headers=admin_hdr,
    )
    assert up.status_code == 201
    img_id = up.json()[0]["id"]

    job = client.post(
        "/api/v1/processing/jobs",
        json={"image_id": img_id, "provider_id": "local_opencv"},
        headers=admin_hdr,
    ).json()

    client.get(f"/api/v1/images/{img_id}/original?download=true", headers=admin_hdr)
    client.get(f"/api/v1/processing/jobs/{job['id']}/output?download=true", headers=admin_hdr)

    client.post(
        "/api/v1/investigations",
        json={
            "title": "Audit Test Case",
            "description": "Verifying audit trail and dashboard summary.",
            "incident_date": "2026-12-09T12:00:00Z",
            "incident_location": "Main Quad",
            "category": "property_damage",
        },
        headers=admin_hdr,
    )

    # Change a user's role
    users = client.get("/api/v1/admin/users", headers=admin_hdr).json()
    off1 = next(u for u in users if u["email"] == "officer1@campus.edu")
    client.patch(
        f"/api/v1/admin/users/{off1['id']}",
        json={"role_name": "investigator"},
        headers=admin_hdr,
    )

    # Check audit log actions recorded
    logs = client.get("/api/v1/admin/audit-logs?limit=100", headers=admin_hdr).json()["items"]
    actions = {entry["action"] for entry in logs}
    for expected in (
        "AUTH_LOGIN",
        "IMAGE_UPLOAD",
        "IMAGE_DOWNLOAD",
        "PROCESSING_STARTED",
        "PROCESSING_COMPLETED",
        "PROCESSED_IMAGE_DOWNLOAD",
        "INVESTIGATION_CREATED",
        "USER_ROLE_CHANGED",
    ):
        assert expected in actions, f"Missing audit action: {expected}"

    # Dashboard summary reflects real data
    dash = client.get("/api/v1/dashboard/summary", headers=admin_hdr)
    assert dash.status_code == 200
    d = dash.json()
    assert d["total_investigations"] == 1
    assert d["total_images"] == 1
    assert d["total_processed_images"] == 1
    assert d["storage_usage_bytes"] > 0

    # Settings endpoint never leaks SECRET_KEY
    settings_res = client.get("/api/v1/admin/settings", headers=admin_hdr)
    assert settings_res.status_code == 200
    keys = {s["key"] for s in settings_res.json()}
    assert "SECRET_KEY" not in keys
