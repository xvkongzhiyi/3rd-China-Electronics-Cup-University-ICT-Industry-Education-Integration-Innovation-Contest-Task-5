"""Freeze a committed, isolated full-data control run; never modify original inputs."""
import hashlib,json,os,subprocess,sys,zipfile,time,urllib.request
from pathlib import Path
from datetime import datetime,timezone
from app.core.config import get_settings

def main():
 backend=Path(__file__).resolve().parents[1];project=backend.parent
 out=backend/'artifacts/full-v4-runtime'
 if out.exists():raise SystemExit('Control snapshot already exists; inspect its run-state.json instead of launching duplicate inference')
 out.mkdir();s=get_settings();assert s.model_provider=='codex_cli'
 commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=project,text=True).strip()
 archive=out/'source.zip'
 subprocess.run(['git','archive','--format=zip','--output='+str(archive),'HEAD','backend'],cwd=project,check=True)
 with zipfile.ZipFile(archive) as z:
  for info in z.infolist():
   target=(out/info.filename).resolve()
   assert out.resolve() in target.parents and '..' not in Path(info.filename).parts
  z.extractall(out)
 work=out/'backend';(out/'datasets').symlink_to(project/'datasets',target_is_directory=True)
 source=next(project.glob('*html*.zip'));(out/'original-html.zip').symlink_to(source)
 with zipfile.ZipFile(source) as z:ids=sorted(Path(i.filename).stem for i in z.infolist() if i.filename.endswith('.html'))
 assert len(ids)==1038 and len(set(ids))==1038
 manifest={'source':'all_public_original_notices','hidden_official_test':False,'count':len(ids),'uuids':ids,
  'purpose':'full v4 control, includes all prior development and evaluation notices; not independent accuracy validation',
  'frozen_utc':datetime.now(timezone.utc).isoformat()}
 (out/'full-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 fields=['model_family','model_name','model_version','model_parameter_scale','model_base_url','model_provider','model_reasoning_effort','model_timeout_seconds','model_max_concurrency','model_prompt_version','codex_binary','model_candidate_chars','ocr_enabled','max_pdf_pages','max_ocr_pages','vision_enabled','model_max_images','model_proxy_url','model_response_format','model_max_output_tokens']
 values=['APP_ENV=production','DATABASE_URL=sqlite:///./data/app.db','UPLOAD_DIR=./data/uploads','CACHE_DIR=./data/cache']
 values += [k.upper()+'='+str(getattr(s,k)).lower() if isinstance(getattr(s,k),bool) else k.upper()+'='+str(getattr(s,k)) for k in fields]
 (work/'.env').write_text('\n'.join(values)+'\n',encoding='utf-8');(work/'.env').chmod(0o600)
 env=os.environ.copy();env['PYTHONPATH']=str(work);env['NO_PROXY']='127.0.0.1,localhost'
 executable=str(Path(sys.executable).absolute());subprocess.run([executable,'-m','alembic','upgrade','head'],cwd=work,env=env,check=True)
 state={'snapshot_commit':commit,'folder':str(work),'port':18083,'input_count':len(ids),'processes':{}}
 def start(name,command):
  log=(out/(name+'.log')).open('a');p=subprocess.Popen(command,cwd=work,env=env,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True);state['processes'][name]=p.pid
 start('api',[executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port','18083'])
 for _ in range(40):
  try:urllib.request.urlopen('http://127.0.0.1:18083/api/v1/health/live',timeout=1);break
  except Exception:time.sleep(.25)
 else:raise RuntimeError('Control API unavailable')
 start('worker',[executable,'-m','app.worker'])
 start('monitor',[executable,'tools/run_official_rehearsal.py','--count','1038','--manifest',str(out/'full-manifest.json'),'--tag','full-v4-all','--url','http://127.0.0.1:18083'])
 (out/'run-state.json').write_text(json.dumps(state,indent=2),encoding='utf-8');print(json.dumps(state,ensure_ascii=False))

if __name__=='__main__':main()
