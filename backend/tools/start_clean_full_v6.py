"""Preserve interrupted v5 checkpoints and begin one clean, frozen v6 full run."""
import sqlite3,json,subprocess,sys,os,signal,re
from pathlib import Path
from datetime import datetime,timezone
root=Path(__file__).resolve().parents[1];os.chdir(root)
assert not(root/'data/worker.pid').exists(), 'Worker must stop gracefully first'
out=root/'artifacts/full-v5-all'
db=sqlite3.connect(root/'data/app.db');db.row_factory=sqlite3.Row
job=dict(db.execute('select * from ingestion_job where id=9').fetchone());assert job['status']=='queued'
results=[dict(r) for r in db.execute('select * from announcement_result where batch_id=9')]
(out/'interrupted-experiment.json').write_text(json.dumps({'reason':'replace with clean full v6 after OCR thread and source-citation fixes','job':job,'checkpoints':results},indent=2),encoding='utf-8')
now=datetime.now(timezone.utc).isoformat()
db.execute("update ingestion_job set status='superseded',current_stage='superseded_by_full_v6',finished_at=? where id=9",(now,))
db.execute("update dataset_batch set status='superseded' where id=9");db.commit();db.close()
pid=int((out/'monitor.pid').read_text());proc=Path('/proc')/str(pid)
if proc.exists():
 assert 'run_official_rehearsal.py' in (proc/'cmdline').read_bytes().decode() and (proc/'cwd').resolve()==root
 os.kill(pid,signal.SIGTERM)
env=root/'.env';text=env.read_text()
for key,value in {'MODEL_PROMPT_VERSION':'v6','MODEL_MAX_CONCURRENCY':'16'}.items():
 text,n=re.subn('^'+key+'=.*$',key+'='+value,text,flags=re.M)
 if not n:text+='\n'+key+'='+value
env.write_text(text+'\n');env.chmod(0o600)
subprocess.run([sys.executable,'tools/start_services.py'],check=True)
subprocess.run([sys.executable,'tools/launch_full_run.py','full-v6-all'],check=True)
