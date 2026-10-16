"""Resume unattempted inputs without deleting prior successful or failed checkpoints."""
import json,sqlite3,re,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone
root=Path(__file__).resolve().parents[1]
assert not (root/'data/worker.pid').exists(),'Stop idle worker before resuming'
db=sqlite3.connect(root/'data/app.db');db.row_factory=sqlite3.Row
job=dict(db.execute('select * from ingestion_job where id=10').fetchone());assert job['status']=='failed' and job['processed']<job['total']
out=root/'artifacts/full-v6-all';record={'recorded_utc':datetime.now(timezone.utc).isoformat(),'job':job,
 'checkpoints':[dict(r) for r in db.execute('select * from announcement_result where batch_id=10')],
 'recovery':'eager plain evidence snapshots; retain all original first-pass checkpoints; continue remaining UUIDs'}
(out/'interrupted-at-639.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
db.execute("update ingestion_job set status='queued',error=null,finished_at=null,current_stage='recovering_with_evidence_snapshots',worker_token=null where id=10")
db.execute("update dataset_batch set status='queued' where id=10");db.commit();db.close()
path=root/'.env';text=path.read_text()
for key,value in {'MODEL_PROMPT_VERSION':'v8','PARSER_PREFETCH_WORKERS':'6'}.items():
 text,n=re.subn('^'+key+'=.*$',key+'='+value,text,flags=re.M)
 if not n:text+='\n'+key+'='+value
path.write_text(text+'\n');path.chmod(0o600)
subprocess.run([sys.executable,str(root/'tools/start_services.py')],cwd=root,check=True)
log=(out/'resumed-monitor.log').open('ab')
p=subprocess.Popen([sys.executable,'tools/run_official_rehearsal.py','--batch-id','10','--manifest','artifacts/full-v4-runtime/full-manifest.json','--tag','full-v6-all'],cwd=root,stdout=log,stderr=log,start_new_session=True)
print(json.dumps({'resumed_from':job['processed'],'prior_failed_checkpoints_retained':job['failed'],'monitor_pid':p.pid}))
