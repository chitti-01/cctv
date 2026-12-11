from tests.conftest import login_headers, make_test_image_bytes


def test_investigation_crud_search_filter_attachments_and_notes(test_env):
    client = test_env["client"]
    off1_hdr = login_headers(client, "officer1@campus.edu", "TestPass!2026")
    admin_hdr = login_headers(client, "secadmin@campus.edu", "TestPass!2026")

    # Create investigation
    c_res = client.post(
        "/api/v1/investigations",
        json={
            "title": "Bike Rack Theft Near Hall C",
            "description": "CCTV frame shows suspicious activity near rack 3.",
            "incident_date": "2026-12-05T18:30:00Z",
            "incident_location": "Residence Hall C Courtyard",
            "category": "theft",
            "priority": "high",
            "initial_note": "Initial report logged by patrol.",
        },
        headers=off1_hdr,
    )
    assert c_res.status_code == 201
    case = c_res.json()
    assert case["case_number"].startswith("INV-")
    assert len(case["notes"]) == 1

    # Upload & attach image
    up = client.post(
        "/api/v1/images/upload",
        files={"files": ("hall_c.png", make_test_image_bytes("PNG"), "image/png")},
        headers=off1_hdr,
    )
    img_id = up.json()[0]["id"]

    att = client.post(
        f"/api/v1/investigations/{case['id']}/attachments",
        json={"image_id": img_id, "notes": "Courtyard CAM-12"},
        headers=off1_hdr,
    )
    assert att.status_code == 201
    assert len(att.json()["attachments"]) == 1

    # Add note and update status
    note_res = client.post(
        f"/api/v1/investigations/{case['id']}/notes",
        json={"content": "Reviewed footage with Hall C supervisor."},
        headers=off1_hdr,
    )
    assert note_res.status_code == 201
    assert len(note_res.json()["notes"]) == 2

    upd = client.patch(
        f"/api/v1/investigations/{case['id']}",
        json={"status": "under_review"},
        headers=off1_hdr,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "under_review"

    # Search & Filter
    search_res = client.get("/api/v1/investigations?search=Hall+C&category=theft&status=under_review", headers=admin_hdr)
    assert search_res.status_code == 200
    assert search_res.json()["total"] == 1

    # Detach image
    det = client.delete(f"/api/v1/investigations/{case['id']}/attachments/{img_id}", headers=admin_hdr)
    assert det.status_code == 200
    assert len(det.json()["attachments"]) == 0
