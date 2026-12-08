from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import auth
from app.core.auth import hash_password, verify_password
from app.core.config import get_settings


auth_app = FastAPI()
auth_app.include_router(auth.router, prefix="/api/v1")


def test_password_hash_is_salted_and_verifiable() -> None:
    first = hash_password("a-long-review-password")
    second = hash_password("a-long-review-password")
    assert first != second
    assert verify_password("a-long-review-password", first)
    assert not verify_password("wrong-password", first)


def test_reviewer_login_cookie_flow(monkeypatch) -> None:
    monkeypatch.setenv("APP_AUTH_ENABLED", "true")
    monkeypatch.setenv("APP_AUTH_USERNAME", "reviewer")
    monkeypatch.setenv("APP_AUTH_PASSWORD_HASH", hash_password("a-long-review-password"))
    monkeypatch.setenv("APP_SESSION_SECRET", "test-secret-that-is-longer-than-thirty-two-characters")
    get_settings.cache_clear()
    try:
        with TestClient(auth_app) as client:
            assert client.get("/api/v1/auth/me").status_code == 401
            bad = client.post("/api/v1/auth/login", json={"username": "reviewer", "password": "wrong"})
            assert bad.status_code == 401
            signed_in = client.post(
                "/api/v1/auth/login",
                json={"username": "reviewer", "password": "a-long-review-password"},
            )
            assert signed_in.status_code == 200
            assert signed_in.json()["username"] == "reviewer"
            assert signed_in.cookies.get("ict_session")
            assert client.get("/api/v1/auth/me").status_code == 200
            assert client.post("/api/v1/auth/logout").status_code == 204
            assert client.get("/api/v1/auth/me").status_code == 401
    finally:
        get_settings.cache_clear()
