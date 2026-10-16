"""Start project services without changing other server jobs or global packages."""
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    os.chdir(ROOT)
    data=ROOT/'data';data.mkdir(exist_ok=True)
    env_path=ROOT/'.env'
    if not env_path.exists():
        env_path.write_text('''APP_ENV=production
DATABASE_URL=sqlite:///./data/app.db
UPLOAD_DIR=./data/uploads
CACHE_DIR=./data/cache
MODEL_PROVIDER=codex_cli
MODEL_FAMILY=openai_codex
MODEL_NAME=gpt-5.6-luna
MODEL_VERSION=gpt-5.6-luna-alias
MODEL_PARAMETER_SCALE=closed-weight-not-disclosed
MODEL_BASE_URL=codex://cli
CODEX_BINARY=/root/anaconda3/bin/codex
MODEL_REASONING_EFFORT=medium
MODEL_TIMEOUT_SECONDS=300
MODEL_MAX_CONCURRENCY=2
OCR_ENABLED=true
MAX_OCR_PAGES=20
''',encoding='utf-8')
        env_path.chmod(0o600)
    subprocess.run([sys.executable,'-m','alembic','upgrade','head'],check=True)
    env=os.environ.copy();env['PATH']='/root/anaconda3/bin:'+env.get('PATH','')
    env['HTTPS_PROXY']='http://127.0.0.1:7890';env['HTTP_PROXY']=env['HTTPS_PROXY'];env['NO_PROXY']='127.0.0.1,localhost'
    for name,command in [('api',[sys.executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18081']),
                         ('worker',[sys.executable,'-m','app.worker'])]:
        pidfile=data/(name+'.pid')
        if pidfile.exists():
            try: os.kill(int(pidfile.read_text()),0);print(name,'already running');continue
            except (ProcessLookupError,ValueError):pass
        log=(data/(name+'.log')).open('a')
        proc=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
                              cwd=ROOT,env=env,start_new_session=True)
        pidfile.write_text(str(proc.pid));print(name,'started pid',proc.pid)
    for _ in range(50):
        try:
            urllib.request.urlopen('http://127.0.0.1:18081/api/v1/health/live',timeout=1)
            break
        except Exception:time.sleep(.2)
    else:raise RuntimeError('API did not become live; inspect data/api.log')


if __name__=='__main__':main()
