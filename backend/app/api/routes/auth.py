from __future__ import annotations

import secrets
import threading
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.core.auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    verify_password,
    verify_session_token,
)
from app.core.config import get_settings


router = APIRouter(prefix="/auth", tags=["auth"])
_login_failures: dict[str, deque[float]] = defaultdict(deque)
_login_lock = threading.Lock()
_login_window_seconds = 300
_login_max_failures = 8


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


def _require_auth_configuration() -> None:
    settings = get_settings()
    if settings.app_auth_enabled and (
        not settings.app_auth_password_hash or len(settings.app_session_secret) < 32
    ):
        raise HTTPException(status_code=503, detail="登录服务尚未完成安全配置")


def _login_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_login_limit(key: str) -> None:
    now = time.monotonic()
    with _login_lock:
        failures = _login_failures[key]
        while failures and now - failures[0] > _login_window_seconds:
            failures.popleft()
        if len(failures) >= _login_max_failures:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="登录失败次数过多，请稍后再试",
                headers={"Retry-After": str(_login_window_seconds)},
            )


def _record_login_failure(key: str) -> None:
    with _login_lock:
        _login_failures[key].append(time.monotonic())


def _clear_login_failures(key: str) -> None:
    with _login_lock:
        _login_failures.pop(key, None)


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response) -> dict[str, object]:
    settings = get_settings()
    _require_auth_configuration()
    key = _login_key(request)
    _check_login_limit(key)
    valid_username = secrets.compare_digest(payload.username, settings.app_auth_username)
    valid_password = verify_password(payload.password, settings.app_auth_password_hash)
    if not valid_username or not valid_password:
        _record_login_failure(key)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户名或密码错误")
    _clear_login_failures(key)
    token, expires_at = create_session_token(
        settings.app_auth_username,
        settings.app_session_secret,
        settings.app_session_max_age_seconds,
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=settings.app_session_max_age_seconds,
        httponly=True,
        secure=settings.app_cookie_secure,
        samesite="lax",
        path="/",
    )
    return {"username": settings.app_auth_username, "expires_at": expires_at}


@router.get("/me")
def current_user(request: Request) -> dict[str, object]:
    settings = get_settings()
    if not settings.app_auth_enabled:
        return {"username": settings.app_auth_username, "auth_enabled": False}
    _require_auth_configuration()
    identity = verify_session_token(
        request.cookies.get(SESSION_COOKIE_NAME, ""),
        settings.app_session_secret,
        settings.app_auth_username,
    )
    if identity is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录状态无效或已过期")
    return {"username": identity.username, "expires_at": identity.expires_at, "auth_enabled": True}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=settings.app_cookie_secure,
        httponly=True,
        samesite="lax",
    )
