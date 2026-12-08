from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from app.api.routes import analytics, ask, auth, batches, health, jobs, resources, outputs
from app.core.auth import SESSION_COOKIE_NAME, verify_session_token
from app.core.config import get_settings
from app.core.database import init_database
from app.services.analytics import AnalyticsInputError
from app.services.archives import ArchiveValidationError
from fastapi.staticfiles import StaticFiles
from pathlib import Path


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_database()
    yield


settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.include_router(health.router, prefix="/api/v1")
app.include_router(auth.router, prefix="/api/v1")
app.include_router(batches.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(ask.router, prefix="/api/v1")
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(resources.router, prefix="/api/v1")
app.include_router(outputs.router, prefix="/api/v1")
app.mount('/review',StaticFiles(directory=Path(__file__).parent/'static',html=True),name='review')


@app.middleware("http")
async def require_reviewer_session(request: Request, call_next):
    current_settings = get_settings()
    public_paths = {
        "/api/v1/auth/login",
        "/api/v1/health/live",
        "/api/v1/health/ready",
    }
    if (
        current_settings.app_auth_enabled
        and request.url.path.startswith("/api/v1/")
        and request.url.path not in public_paths
    ):
        if not current_settings.app_auth_password_hash or len(current_settings.app_session_secret) < 32:
            return JSONResponse(
                status_code=503,
                content={"error": {"code": "AUTH_NOT_CONFIGURED", "message": "登录服务尚未完成安全配置", "details": {}, "request_id": str(uuid4())}},
            )
        identity = verify_session_token(
            request.cookies.get(SESSION_COOKIE_NAME, ""),
            current_settings.app_session_secret,
            current_settings.app_auth_username,
        )
        if identity is None:
            return JSONResponse(
                status_code=401,
                content={"error": {"code": "UNAUTHORIZED", "message": "请先登录或重新登录", "details": {}, "request_id": str(uuid4())}},
            )
    return await call_next(request)


@app.exception_handler(HTTPException)
async def business_error(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": {
        "code": {401: "UNAUTHORIZED", 404: "NOT_FOUND", 409: "CONFLICT"}.get(exc.status_code, "HTTP_ERROR"),
        "message": str(exc.detail), "details": {}, "request_id": str(uuid4())}})


@app.exception_handler(RequestValidationError)
async def input_error(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"error": {"code": "INVALID_INPUT", "message": "请求参数不符合接口要求",
        "details": {"fields": [".".join(map(str, e["loc"])) for e in exc.errors()]}, "request_id": str(uuid4())}})


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR", "message": "服务内部错误，请根据请求编号检查服务器日志",
        "details": {}, "request_id": str(uuid4())}})


@app.exception_handler(AnalyticsInputError)
async def analytics_input_error_handler(request: Request, exc: AnalyticsInputError) -> JSONResponse:
    request_id = request.headers.get("x-request-id", str(uuid4()))
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "INVALID_ANALYTICS_INPUT",
                "message": str(exc),
                "details": {},
                "request_id": request_id,
            }
        },
    )


@app.exception_handler(ArchiveValidationError)
async def archive_validation_error_handler(request: Request, exc: ArchiveValidationError) -> JSONResponse:
    request_id = request.headers.get("x-request-id", str(uuid4()))
    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "INVALID_ARCHIVE",
                "message": str(exc),
                "details": {},
                "request_id": request_id,
            }
        },
    )

