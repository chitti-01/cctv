import os
from io import BytesIO
from pathlib import Path
from typing import Dict

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.seed import seed_database
from app.db.session import build_engine, get_db
from app.main import app
from app.models.user import Role, User
from app.services.processing.runner import processing_runner


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_cctv.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("STORAGE_ROOT", str(storage_dir))
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-automated-tests-only-123456")
    monkeypatch.setenv("PROCESSING_SYNC_MODE", "true")
    monkeypatch.setenv("AI_PROVIDER_ENABLED", "false")
    monkeypatch.setenv("NVIDIA_API_KEY", "")
    monkeypatch.setenv("STABILITY_API_KEY", "")
    monkeypatch.setenv("REPLICATE_API_TOKEN", "")
    get_settings.cache_clear()

    engine = build_engine(f"sqlite:///{db_path.as_posix()}")
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_database(db)

    roles = {r.name: r for r in db.query(Role).all()}
    extra_users = [
        ("secadmin@campus.edu", "Campus Security Admin", "security_admin", "ADM-101"),
        ("officer1@campus.edu", "Officer One", "security_officer", "OFF-201"),
        ("officer2@campus.edu", "Officer Two", "security_officer", "OFF-202"),
        ("investigator1@campus.edu", "Investigator One", "investigator", "INV-301"),
    ]
    for email, name, role_name, badge in extra_users:
        if not db.query(User).filter(User.email == email).first():
            db.add(
                User(
                    email=email,
                    full_name=name,
                    badge_number=badge,
                    department="Campus Security",
                    password_hash=hash_password("TestPass!2026"),
                    role_id=roles[role_name].id,
                    is_active=True,
                )
            )
    db.commit()
    db.close()

    processing_runner.set_test_mode(True, TestingSessionLocal)

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": TestingSessionLocal,
            "storage_dir": storage_dir,
        }

    app.dependency_overrides.clear()
    processing_runner.set_test_mode(False, TestingSessionLocal)
    engine.dispose()
    get_settings.cache_clear()


def login_headers(client: TestClient, email: str, password: str) -> Dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def make_test_image_bytes(fmt: str = "PNG", size: tuple[int, int] = (120, 80)) -> bytes:
    img = Image.new("RGB", size, color=(42, 65, 90))
    # Draw high-contrast rectangle for realistic CV filter verification
    for x in range(20, 60):
        for y in range(20, 50):
            img.putpixel((x, y), (210, 180, 140))
    buf = BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()
