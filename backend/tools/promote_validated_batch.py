"""Point this project's services at an audited candidate, preserving originals."""
import argparse,json,os,re,subprocess,sys,hashlib,urllib.request
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('--directory',required=True,type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[1];out=a.directory.resolve();database=out/'app.db'
assert root/'artifacts' in out.parents and database.is_file()
audit=json.loads((out/'engineering-audit.json').read_text());report=json.loads((out/'refinement-report.json').read_text())
assert audit['passed'] and audit['expected_notices']==1038 and report['notices']==1038 and not report['failures']
os.chdir(root)
if (root/'data/worker.pid').exists():subprocess.run([sys.executable,'tools/graceful_worker_stop.py'],check=True)
env=root/'.env';old=env.read_text();private=root/'.private';private.mkdir(exist_ok=True);private.chmod(0o700)
backup=private/('before-candidate-'+hashlib.sha256(old.encode()).hexdigest()[:12]+'.env')
if not backup.exists():backup.write_text(old);backup.chmod(0o600)
new,count=re.subn(r'^DATABASE_URL=.*$', 'DATABASE_URL=sqlite:///'+str(database),old,flags=re.M);assert count==1
new,count=re.subn(r'^PDF_OCR_WORKERS=.*$', 'PDF_OCR_WORKERS=4',new,flags=re.M)
if not count:new+='\nPDF_OCR_WORKERS=4\n'
env.write_text(new);env.chmod(0o600)
subprocess.run([sys.executable,'tools/restart_api_only.py'],check=True)
request=urllib.request.Request('http://127.0.0.1:18081/api/v1/batches/10/activate',data=b'',method='POST')
with urllib.request.urlopen(request) as response:assert response.status==200
result={'database':str(database),'batch_id':10,'original_database_preserved':str(root/'data/app.db'),'active':True,'private_environment_backup_created':True}
(out/'promotion.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
