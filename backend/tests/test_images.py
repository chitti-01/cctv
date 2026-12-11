import hashlib

from tests.conftest import login_headers, make_test_image_bytes


def test_image_upload_validation_integrity_and_archive(test_env):
    client = test_env["client"]
    hdr = login_headers(client, "officer1@campus.edu", "TestPass!2026")

    # Reject spoofed .jpg containing plain text
    spoofed = client.post(
        "/api/v1/images/upload",
        files={"files": ("fake.jpg", b"NOT_AN_IMAGE_PAYLOAD_1234567890", "image/jpeg")},
        headers=hdr,
    )
    assert spoofed.status_code == 400

    # Upload authentic PNG, JPEG, and WebP
    png_bytes = make_test_image_bytes("PNG", (160, 100))
    expected_sha = hashlib.sha256(png_bytes).hexdigest()

    up = client.post(
        "/api/v1/images/upload",
        files={"files": ("cam04_frame.png", png_bytes, "image/png")},
        data={"camera_label": "CAM-04"},
        headers=hdr,
    )
    assert up.status_code == 201
    img = up.json()[0]
    assert img["width"] == 160
    assert img["height"] == 100
    assert img["image_format"] == "PNG"
    assert img["sha256_hash"] == expected_sha
    assert img["camera_label"] == "CAM-04"

    # Original download returns byte-for-byte identical file
    dl = client.get(f"/api/v1/images/{img['id']}/original?download=true", headers=hdr)
    assert dl.status_code == 200
    assert dl.content == png_bytes

    # Integrity verification passes
    ver = client.get(f"/api/v1/images/{img['id']}/verify", headers=hdr)
    assert ver.status_code == 200
    assert ver.json()["intact"] is True
    assert ver.json()["actual_sha256"] == expected_sha

    # Archive & Restore
    arch = client.post(f"/api/v1/images/{img['id']}/archive", headers=hdr)
    assert arch.status_code == 200
    assert arch.json()["is_archived"] is True

    rest = client.post(f"/api/v1/images/{img['id']}/unarchive", headers=hdr)
    assert rest.status_code == 200
    assert rest.json()["is_archived"] is False

    # JPEG and WebP also accepted
    for fmt, ext, mime in [("JPEG", "jpg", "image/jpeg"), ("WEBP", "webp", "image/webp")]:
        res = client.post(
            "/api/v1/images/upload",
            files={"files": (f"sample.{ext}", make_test_image_bytes(fmt), mime)},
            headers=hdr,
        )
        assert res.status_code == 201
        assert res.json()[0]["image_format"] == fmt
