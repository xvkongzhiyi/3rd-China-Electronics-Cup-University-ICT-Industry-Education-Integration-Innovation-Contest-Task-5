"""Retain old control checkpoints, freeing resources for the complete upgraded run."""
import os,signal,json,sqlite3
from pathlib import Path
root=Path('/root/ict-plan01/backend/artifacts/full-v4-runtime/backend').resolve()
db=sqlite3.connect('file:'+str(root/'data/app.db')+'?mode=ro',uri=True)
snapshot=db.execute('select id,status,total,processed,failed from ingestion_job').fetchall()
record={'reason':'stop additional known-defective control computation; preserve all checkpoints and first-pass failures; prioritize full upgraded run','jobs_at_stop_request':snapshot}
for pid,expected in [(543464,'app.worker'),(543465,'run_official_rehearsal.py')]:
 proc=Path('/proc')/str(pid)
 if not proc.exists():continue
 assert (proc/'cwd').resolve()==root
 assert expected in (proc/'cmdline').read_bytes().decode().replace('\x00',' ')
 os.kill(pid,signal.SIGTERM)
(root.parent/'control-stop-record.json').write_text(json.dumps(record,indent=2),encoding='utf-8')
print(json.dumps(record))
