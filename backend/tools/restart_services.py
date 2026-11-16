"""Restart only this project's PID groups, retaining committed work checkpoints."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
os.chdir(ROOT)
for name, expected in [('worker','app.worker'),('api','app.main:app')]:
    file=ROOT/'data'/(name+'.pid')
    if not file.exists():continue
    pid=int(file.read_text())
    try:
        command=Path(f'/proc/{pid}/cmdline').read_bytes().decode().replace('\x00',' ')
        if expected not in command or str(ROOT) not in command:raise RuntimeError('PID ownership verification failed')
        if os.getpgid(pid)!=pid:raise RuntimeError('PID group verification failed')
        os.killpg(pid,signal.SIGTERM)
        for _ in range(20):
            try:os.kill(pid,0)
            except ProcessLookupError:break
            time.sleep(.25)
        try:os.killpg(pid,signal.SIGKILL)
        except ProcessLookupError:pass
    except FileNotFoundError:pass
    file.unlink(missing_ok=True)
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import IngestionJob, DatasetBatch
with SessionLocal() as db:
    for job in db.scalars(select(IngestionJob).where(IngestionJob.status=='processing')):
        job.status='queued';job.worker_token=None;job.current_stage='recovering'
        db.get(DatasetBatch,job.batch_id).status='queued'
    db.commit()
subprocess.run([sys.executable,str(ROOT/'tools/start_services.py')],check=True)
