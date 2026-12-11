from tests.conftest import login_headers, make_test_image_bytes


def test_rbac_isolation_and_admin_boundaries(test_env):
    client = test_env["client"]

    # Unauthenticated access blocked
    assert client.get("/api/v1/investigations").status_code == 401
    assert client.get("/api/v1/images").status_code == 401
    assert client.get("/api/v1/admin/users").status_code == 401

    off1_hdr = login_headers(client, "officer1@campus.edu", "TestPass!2026")
    off2_hdr = login_headers(client, "officer2@campus.edu", "TestPass!2026")
    inv_hdr = login_headers(client, "investigator1@campus.edu", "TestPass!2026")
    sec_admin_hdr = login_headers(client, "secadmin@campus.edu", "TestPass!2026")

    # Non-admins cannot access admin routes
    assert client.get("/api/v1/admin/users", headers=off1_hdr).status_code == 403
    assert client.get("/api/v1/admin/audit-logs", headers=inv_hdr).status_code == 403

    # Officer 1 uploads private evidence image & creates unassigned-to-officer2 case
    up = client.post(
        "/api/v1/images/upload",
        files={"files": ("gate1.png", make_test_image_bytes("PNG"), "image/png")},
        headers=off1_hdr,
    )
    assert up.status_code == 201
    img_id = up.json()[0]["id"]

    case = client.post(
        "/api/v1/investigations",
        json={
            "title": "Restricted Gate Incident",
            "description": "Officer 1 restricted case",
            "incident_date": "2026-12-01T10:00:00Z",
            "incident_location": "North Gate",
            "category": "unauthorized_access",
            "priority": "high",
        },
        headers=off1_hdr,
    )
    assert case.status_code == 201
    case_id = case.json()["id"]

    # Officer 2 cannot read Officer 1's image or case
    assert client.get(f"/api/v1/images/{img_id}", headers=off2_hdr).status_code == 403
    assert client.get(f"/api/v1/images/{img_id}/original", headers=off2_hdr).status_code == 403
    assert client.get(f"/api/v1/investigations/{case_id}", headers=off2_hdr).status_code == 403

    # Security Admin CAN view the case & image
    assert client.get(f"/api/v1/images/{img_id}", headers=sec_admin_hdr).status_code == 200
    assert client.get(f"/api/v1/investigations/{case_id}", headers=sec_admin_hdr).status_code == 200

    # Security Admin CANNOT modify a Super Admin user
    users = client.get("/api/v1/admin/users", headers=sec_admin_hdr).json()
    super_admin = next(u for u in users if u["role"] == "super_admin")
    demote_attempt = client.patch(
        f"/api/v1/admin/users/{super_admin['id']}",
        json={"is_active": False},
        headers=sec_admin_hdr,
    )
    assert demote_attempt.status_code == 403
