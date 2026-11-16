"""Launch a frozen all-document experiment and source-only independent review."""
import subprocess,json,os,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1];os.chdir(root)
tag=sys.argv[1] if len(sys.argv)>1 else 'full-v5-all'
assert tag.replace('-','').isalnum()
out=root/'artifacts'/tag;out.mkdir(exist_ok=True)
assert not (out/'uploaded.json').exists(), 'Use existing monitor to resume'
log=(out/'monitor.log').open('ab')
p=subprocess.Popen([sys.executable,'tools/run_official_rehearsal.py','--tag',tag,'--manifest','artifacts/full-v4-runtime/full-manifest.json'],stdout=log,stderr=log,start_new_session=True)
(out/'monitor.pid').write_text(str(p.pid))
print(json.dumps({'tag':tag,'monitor_pid':p.pid}),flush=True)
