"""Source-only review preparation; no prediction access."""
import subprocess,sys,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
for name,args in [('independent-sources',['tools/quality_inputs.py','--manifest','artifacts/full-input-audit/independent-review-manifest.json','--out','artifacts/independent-review-v1/sources']),
                  ('archive-upgrade-audit',['tools/audit_archive_upgrade.py'])]:
 log=root/'artifacts/full-input-audit'/(name+'.log')
 p=subprocess.Popen([sys.executable,*args],cwd=root,stdout=log.open('ab'),stderr=subprocess.STDOUT,start_new_session=True)
 print(json.dumps({'task':name,'pid':p.pid}))
