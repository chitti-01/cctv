from tests.conftest import login_headers


def test_login_refresh_logout_flow(test_env):
    client = test_env["client"]

    # Wrong password rejected
    bad = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@campus-security.edu", "password": "WrongPassword1"},
    )
    assert bad.status_code == 401

    # Valid login
    res = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@campus-security.edu", "password": "ChangeMe!2026"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["user"]["role"] == "super_admin"
    assert "access_token" in body
    assert "refresh_token" in body

    # Profile check
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "admin@campus-security.edu"

    # Refresh token rotation
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert ref.status_code == 200
    new_refresh = ref.json()["refresh_token"]
    assert new_refresh != body["refresh_token"]

    # Old refresh token is now revoked
    reuse = client.post("/api/v1/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert reuse.status_code == 401

    # Logout revokes current refresh token
    out = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_refresh},
        headers={"Authorization": f"Bearer {ref.json()['access_token']}"},
    )
    assert out.status_code == 200
    after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert after_logout.status_code == 401


def test_self_registration_control_and_password_reset(test_env):
    client = test_env["client"]

    # Disabled by default
    reg_blocked = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new@campus.edu",
            "full_name": "New Officer",
            "password": "StrongPassword!1",
        },
    )
    assert reg_blocked.status_code == 403

    # Super admin enables self-registration
    admin_hdr = login_headers(client, "admin@campus-security.edu", "ChangeMe!2026")
    upd = client.patch(
        "/api/v1/admin/settings",
        json={"allow_self_registration": True},
        headers=admin_hdr,
    )
    assert upd.status_code == 200

    # Now registration works and creates security_officer (never admin)
    reg_ok = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.officer@campus.edu",
            "full_name": "New Officer",
            "password": "StrongPassword!1",
        },
    )
    assert reg_ok.status_code == 201
    assert reg_ok.json()["role"] == "security_officer"

    # Forgot & reset password flow via service check
    from app.services.auth import create_password_reset

    db = test_env["session_factory"]()
    raw_token = create_password_reset(db, email="new.officer@campus.edu")
    db.close()
    assert raw_token

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": raw_token, "new_password": "UpdatedPass!2026"},
    )
    assert reset.status_code == 200

    # New password works, old password fails
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "new.officer@campus.edu", "password": "StrongPassword!1"},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "new.officer@campus.edu", "password": "UpdatedPass!2026"},
    ).status_code == 200
