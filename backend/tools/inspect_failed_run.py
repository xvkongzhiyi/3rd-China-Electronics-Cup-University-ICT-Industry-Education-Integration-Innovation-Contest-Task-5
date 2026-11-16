"""Read non-heldout failure codes and nearby validation diagnostics."""
import sqlite3,json,argparse
from pathlib import Path
root=Path(__file__).resolve().parents[1]
held=set(json.loads((root/'artifacts/full-input-audit/independent-review-manifest.json').read_text())['uuids'])
p=argparse.ArgumentParser();p.add_argument('--batch-id',type=int,default=9);args=p.parse_args()
db=sqlite3.connect('file:'+str(root/'data/app.db')+'?mode=ro',uri=True)
failures=db.execute('select source_uuid,error_code,duration_ms from announcement_result where batch_id=? and status=?',(args.batch_id,'failed')).fetchall()
log=(root/'data/worker.log').read_text(errors='replace').splitlines()
for uid,code,duration in failures:
 if uid in held:continue
 print(json.dumps({'uuid':uid,'code':code,'duration_ms':duration}),flush=True)
 for i,line in enumerate(log):
  if f'announcement_failed batch={args.batch_id} uuid='+uid in line:
   print('\n'.join([l for l in log[max(0,i-30):i+1] if ' INFO announcement_completed ' not in l]))
