"""Tests for JWT refresh rotation, password reset, NGO admin approval, Gemini strictness, and scheduler locking."""

from pathlib import Path
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config.database import Base
from app.config.settings import Settings, get_settings
from app.integrations.gemini_ai import verify_gemini_model_capabilities
from app.main import create_app
from app.repositories.factory import get_store
from app.repositories.sqlalchemy_store import SQLAlchemyStore
from app.services.scheduler_service import run_all_scheduled_checks
from app.services.seed_service import seed_demo_data


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_frostlink_new.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    seed_session = TestingSession()
    seed_demo_data(seed_session, force_reset=True)
    seed_session.close()

    def override_get_store():
        store = SQLAlchemyStore(TestingSession())
        try:
            yield store
        finally:
            store.close()

    app = create_app()
    app.dependency_overrides[get_store] = override_get_store
    app.state.testing_session = TestingSession
    with TestClient(app) as c:
        yield c


def test_postgres_url_normalization():
    from app.config.settings import clean_database_url, redact_database_url

    s1 = Settings(database_url="postgres://user:pass@ep-cool.neon.tech/neondb?sslmode=require")
    assert s1.normalized_database_url.startswith("postgresql+psycopg://")
    s2 = Settings(database_url="postgresql://user:pass@ep-cool.neon.tech/neondb")
    assert s2.normalized_database_url.startswith("postgresql+psycopg://")

    # Pasted Neon CLI / quoted / KEY=VALUE variants
    assert clean_database_url("psql 'postgresql://u:p@host/db?sslmode=require'") == "postgresql+psycopg://u:p@host/db?sslmode=require"
    assert clean_database_url('  "postgres://u:p@host/db"  ') == "postgresql+psycopg://u:p@host/db"
    assert clean_database_url("DATABASE_URL=postgresql://u:p@host/db") == "postgresql+psycopg://u:p@host/db"

    redacted = redact_database_url("postgresql+psycopg://myuser:supersecret@ep-host/neondb")
    assert "supersecret" not in redacted
    assert "***:***" in redacted


def test_invalid_database_url_does_not_crash_app_or_health(monkeypatch):
    import os
    from app.config import database as db_mod

    prev_db = os.environ.get("DATABASE_URL", "")
    monkeypatch.setenv("DATABASE_URL", "not-a-valid-db-url")
    monkeypatch.setenv("VERCEL", "1")
    get_settings.cache_clear()
    db_mod.init_database_engine()
    try:
        assert db_mod.engine is None
        assert db_mod.db_init_error is not None
        app = create_app()
        with TestClient(app) as c:
            h = c.get("/health")
            assert h.status_code == 200
            body = h.json()
            assert body["status"] == "degraded"
            assert body["database_connected"] is False
            assert "not-a-valid-db-url" not in (body["database_error"] or "")
    finally:
        monkeypatch.setenv("DATABASE_URL", prev_db)
        monkeypatch.delenv("VERCEL", raising=False)
        get_settings.cache_clear()
        db_mod.init_database_engine()


def test_refresh_token_rotation_and_logout(client: TestClient):
    login = client.post("/api/v1/auth/login", json={"email": "donor@frostlink.demo", "password": "FrostDemo123!"})
    assert login.status_code == 200
    rt1 = login.json()["refresh_token"]
    assert rt1

    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert ref.status_code == 200
    rt2 = ref.json()["refresh_token"]
    assert rt2 != rt1

    # Old rotated refresh token must be rejected
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": rt1})
    assert replay.status_code == 401

    # Logout revokes rt2
    out = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": rt2},
        headers={"Authorization": f"Bearer {ref.json()['access_token']}"},
    )
    assert out.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": rt2}).status_code == 401


def test_password_reset_single_use(client: TestClient):
    req = client.post("/api/v1/auth/password-reset/request", json={"email": "donor@frostlink.demo"})
    assert req.status_code == 200
    reset_token = req.json()["demo_reset_token"]

    conf = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"reset_token": reset_token, "new_password": "NewFrostPassword99!"},
    )
    assert conf.status_code == 200

    # Replay reset token must fail
    dup = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"reset_token": reset_token, "new_password": "AnotherPassword99!"},
    )
    assert dup.status_code == 400

    # Old password fails, new password succeeds
    assert client.post("/api/v1/auth/login", json={"email": "donor@frostlink.demo", "password": "FrostDemo123!"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "donor@frostlink.demo", "password": "NewFrostPassword99!"}).status_code == 200


def test_prevent_self_assigned_admin_and_unverified_ngo(client: TestClient):
    bad_admin = client.post(
        "/api/v1/auth/register",
        json={"email": "badadmin@test.org", "full_name": "Evil", "password": "Password123!", "role": "admin"},
    )
    assert bad_admin.status_code == 403

    ngo_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "newngo@test.org", "full_name": "New NGO", "password": "Password123!", "role": "ngo"},
    )
    assert ngo_reg.status_code == 201
    ngo_user_id = ngo_reg.json()["user"]["user_id"]
    ngo_headers = {"Authorization": f"Bearer {ngo_reg.json()['access_token']}"}
    assert ngo_reg.json()["user"]["is_verified"] is False

    # Unverified NGO cannot approve matching or verify requests
    assert client.post("/api/v1/matching/recommend", json={}, headers=ngo_headers).status_code == 403

    # Admin verifies the NGO
    adm_login = client.post("/api/v1/auth/login", json={"email": "admin@frostlink.demo", "password": "FrostDemo123!"})
    adm_headers = {"Authorization": f"Bearer {adm_login.json()['access_token']}"}
    ver = client.patch(f"/api/v1/admin/users/{ngo_user_id}/verify", headers=adm_headers)
    assert ver.status_code == 200

    # Verified NGO now succeeds
    assert client.post("/api/v1/matching/recommend", json={}, headers=ngo_headers).status_code == 200


def test_gemini_never_invents_mock_responses_in_production_and_checks_capabilities(client: TestClient, monkeypatch):
    donor_login = client.post("/api/v1/auth/login", json={"email": "donor@frostlink.demo", "password": "FrostDemo123!"})
    headers = {"Authorization": f"Bearer {donor_login.json()['access_token']}"}

    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    try:
        resp_img = client.post("/api/v1/donations/classify-image", json={"filename": "coat.jpg"}, headers=headers)
        assert resp_img.status_code == 502

        resp_ai = client.post("/api/v1/ai/assistant", json={"question": "Which areas need blankets?"}, headers=headers)
        assert resp_ai.status_code == 502
    finally:
        monkeypatch.setenv("DEMO_MODE", "true")
        get_settings.cache_clear()

    # Model capability verification rejects models lacking generateContent
    fake_client = SimpleNamespace(
        models=SimpleNamespace(get=lambda model: SimpleNamespace(supported_actions=["embedContent"]))
    )
    with pytest.raises(RuntimeError, match="does not support generateContent"):
        verify_gemini_model_capabilities(fake_client, "embedding-001")


def test_scheduler_deduplication_lock(client: TestClient):
    SessionCls = client.app.state.testing_session
    store = SQLAlchemyStore(SessionCls())
    try:
        first = run_all_scheduled_checks(store)
        assert first["skipped"] is False
        assert "expiring_soon_count" in first

        # Immediate duplicate invocation while lock active (simulated by acquiring lock) skips cleanly
        assert store.acquire_job_lock("frostlink_periodic_monitor", lock_seconds=120) is True
        second = run_all_scheduled_checks(store)
        assert second["skipped"] is True
        store.release_job_lock("frostlink_periodic_monitor", "success")
    finally:
        store.close()


def test_vercel_entrypoint_scheduler_disabled_and_cron_secret(client: TestClient, monkeypatch):
    from api.index import app as vercel_app
    from app.services.scheduler_service import start_scheduler

    assert vercel_app.title == "FrostLink API"

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("CRON_SECRET", "vercel-cron-super-secret")
    get_settings.cache_clear()
    try:
        assert get_settings().is_vercel is True
        start_scheduler()  # Should cleanly skip starting APScheduler in serverless mode

        # Unauthenticated cron call must be rejected
        assert client.get("/api/v1/intelligence/run-scheduled-checks").status_code == 403
        # Wrong bearer secret must be rejected
        assert (
            client.get(
                "/api/v1/intelligence/run-scheduled-checks",
                headers={"Authorization": "Bearer wrong-secret"},
            ).status_code
            == 403
        )
        # Valid Vercel Cron Bearer CRON_SECRET succeeds via GET
        ok = client.get(
            "/api/v1/intelligence/run-scheduled-checks",
            headers={"Authorization": "Bearer vercel-cron-super-secret"},
        )
        assert ok.status_code == 200
        assert "expiring_soon_count" in ok.json()

        health = client.get("/health").json()
        assert health["runtime"] == "vercel-serverless"
        assert health["database_connected"] is True
        assert health["scheduler_mode"] == "vercel-cron"
    finally:
        monkeypatch.delenv("VERCEL", raising=False)
        monkeypatch.delenv("CRON_SECRET", raising=False)
        get_settings.cache_clear()
