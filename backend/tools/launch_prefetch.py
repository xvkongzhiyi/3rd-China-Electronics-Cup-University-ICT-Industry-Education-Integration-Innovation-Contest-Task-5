"""Create an immutable parser snapshot and start only project-scoped CPU work."""
import subprocess,zipfile,os,json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];project=root.parent
folder=root/'artifacts/full-v6-parser-snapshot';folder.mkdir(exist_ok=True)
archive=folder/'source.zip'
subprocess.run(['git','-C',str(project),'archive','--format=zip','--output',str(archive),'7dd3fa0','backend'],check=True)
with zipfile.ZipFile(archive) as z:z.extractall(folder)
code=folder/'backend';tools=code/'.tools'
if not tools.exists():tools.symlink_to(root/'.tools',target_is_directory=True)
env=os.environ.copy();env['PYTHONPATH']=str(code);env['OMP_NUM_THREADS']='1';env['OPENBLAS_NUM_THREADS']='1'
log=(root/'artifacts/full-v6-all/prefetch.log').open('ab')
p=subprocess.Popen([sys.executable,str(root/'tools/prefetch_parses.py'),'--batch-id','10','--workers','6'],cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
(root/'artifacts/full-v6-all/prefetch.pid').write_text(str(p.pid));print(json.dumps({'pid':p.pid,'parser_code':str(code),'model_calls':0}))
