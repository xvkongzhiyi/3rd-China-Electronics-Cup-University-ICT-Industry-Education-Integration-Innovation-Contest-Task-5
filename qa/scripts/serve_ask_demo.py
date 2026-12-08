"""Serve isolated ask fixtures at 127.0.0.1:8000 for manual and Playwright QA.

Run from the repository root with the backend dev dependencies installed.
Uses only .runtime/ask-integration/ask.db. Pass --with-model to load the model
configuration from backend/.env and exercise the real API with synthetic data.
"""
from pathlib import Path
import argparse
import os, sys, sqlite3
root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "backend"), str(root / "backend/tests")]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--with-model', action='store_true')
args = parser.parse_args()
from app.core.config import Settings, get_settings
model_settings = Settings(_env_file=root / 'backend/.env') if args.with_model else None
db_path = root / ".runtime" / "ask-integration" / "ask.db"
db_path.parent.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = "sqlite:///" + db_path.as_posix()
os.environ["MODEL_NAME"] = ""
os.environ["APP_AUTH_ENABLED"] = "false"
os.chdir(root)
Settings.model_config["env_file"] = None
from test_ask import workspace
fixture = workspace.__wrapped__()
_, db, ids = next(fixture)
source = db.get_bind().raw_connection()
with sqlite3.connect(db_path) as destination:
    source.backup(destination)
source.close()
try:
    next(fixture)
except StopIteration:
    pass
from app.main import app
if model_settings is not None:
    from app.services.ask_intent import ask_model_configured
    if not ask_model_configured(model_settings):
        raise SystemExit('backend/.env does not contain a complete model configuration')
    demo_settings = model_settings.model_copy(update={
        'database_url': os.environ['DATABASE_URL'], 'app_auth_enabled': False,
    })
    app.dependency_overrides[get_settings] = lambda: demo_settings
    print(f'Real model enabled: {demo_settings.model_name}', flush=True)
import uvicorn
uvicorn.run(app, host="127.0.0.1", port=8000)
