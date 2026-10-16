from fastapi import APIRouter, Depends
from sqlalchemy import text, select
from app.models import ExtractionRun
import shutil
import json
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    db.execute(text("SELECT 1"))
    runs=db.scalars(select(ExtractionRun.metrics_json).where(ExtractionRun.stage=='extract',
        ExtractionRun.status=='completed',ExtractionRun.model==settings.model_name))
    verified=any((m:=json.loads(raw or '{}')).get('reasoning_effort')==settings.model_reasoning_effort
                 and m.get('provider')==settings.model_provider for raw in runs)
    executable = settings.model_provider != "codex_cli" or bool(shutil.which(settings.codex_binary))
    return {
        "status": "ready" if settings.model_is_declared and executable and verified else "degraded",
        "database": "ok",
        "model_declared": settings.model_is_declared,
        "model_family": settings.model_family,
        "model_name": settings.model_name,
        "reasoning_effort": settings.model_reasoning_effort,
        "evaluation_proxy_for": settings.model_evaluation_proxy_for or None,
        "competition_model_compliant": settings.competition_model_compliant,
        "model_access_verified": verified,
        "model_executable_available": executable,
    }

