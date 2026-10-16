"""Isolated committed-code benchmark using the original frozen 100 notices.

No application parse/result cache is copied. The original source archives and
installed tools are shared read-only. No reference answers are used.
"""
import argparse,hashlib,json,os,subprocess,sys,time,urllib.request,zipfile
from pathlib import Path
from app.core.config import get_settings

def main():
 p=argparse.ArgumentParser();p.add_argument('--tag',default='final-cold-100');p.add_argument('--port',type=int,default=18085);p.add_argument('--pdf-ocr-workers',type=int);args=p.parse_args()
 root=Path(__file__).resolve().parents[1];project=root.parent
 out=root/'artifacts'/(args.tag+'-runtime');assert not out.exists(),'Existing run; do not duplicate inference'
 assert args.tag.replace('-','').replace('_','').isalnum()
 assert not subprocess.check_output(['git','-C',str(project),'status','--porcelain','--','backend'],text=True).strip(),'Commit first'
 out.mkdir();commit=subprocess.check_output(['git','-C',str(project),'rev-parse','HEAD'],text=True).strip()
 archive=out/'source.zip';subprocess.run(['git','-C',str(project),'archive','--format=zip','--output',str(archive),commit,'backend'],check=True)
 with zipfile.ZipFile(archive) as z:z.extractall(out)
 work=out/'backend';(work/'.tools').symlink_to(root/'.tools',target_is_directory=True)
 (out/'datasets').symlink_to(project/'datasets',target_is_directory=True)
 (out/'original-html.zip').symlink_to(next(project.glob('*html*.zip')))
 manifest=root/'artifacts/luna-xhigh-100/input-manifest.json';assert json.loads(manifest.read_text())['count']==100
 s=get_settings();fields=['model_family','model_name','model_version','model_parameter_scale','model_base_url','model_provider','model_reasoning_effort','model_timeout_seconds','model_max_concurrency','model_prompt_version','codex_binary','model_candidate_chars','ocr_enabled','max_pdf_pages','max_ocr_pages','vision_enabled','model_max_images','model_proxy_url','model_response_format','model_max_output_tokens','model_evaluation_proxy_for','model_compliance_verified','parser_workers','parser_prefetch_workers']
 values=['APP_ENV=production','DATABASE_URL=sqlite:///./data/app.db','UPLOAD_DIR=./data/uploads','CACHE_DIR=./data/cache']
 values += [k.upper()+'='+(str(getattr(s,k)).lower() if isinstance(getattr(s,k),bool) else str(getattr(s,k))) for k in fields]
 values+=['PDF_OCR_WORKERS='+str(args.pdf_ocr_workers or s.pdf_ocr_workers)]
 (work/'.env').write_text('\n'.join(values)+'\n');(work/'.env').chmod(0o600)
 env=os.environ.copy();env['PYTHONPATH']=str(work);env['NO_PROXY']='127.0.0.1,localhost';env['OMP_NUM_THREADS']='1';env['OPENBLAS_NUM_THREADS']='1'
 executable=str(Path(sys.executable).absolute());subprocess.run([executable,'-m','alembic','upgrade','head'],cwd=work,env=env,check=True)
 state={'source_commit':commit,'source_zip_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'work_directory':str(work),'port':args.port,'cold_application_cache':True,'input_count':100,'manifest_sha256':hashlib.sha256(manifest.read_bytes()).hexdigest(),'pdf_ocr_workers':args.pdf_ocr_workers or s.pdf_ocr_workers,'parser_workers':s.parser_workers,'parser_prefetch_workers':s.parser_prefetch_workers,'model_max_concurrency':s.model_max_concurrency,'processes':{}}
 def start(name,command):
  log=(out/(name+'.log')).open('ab');proc=subprocess.Popen(command,cwd=work,env=env,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True);state['processes'][name]=proc.pid
 start('api',[executable,'-m','uvicorn','app.main:app','--host','127.0.0.1','--port',str(args.port)])
 for _ in range(80):
  try:urllib.request.urlopen(f'http://127.0.0.1:{args.port}/api/v1/health/live',timeout=1);break
  except Exception:time.sleep(.25)
 else:raise RuntimeError('Benchmark API unavailable')
 start('worker',[executable,'-m','app.worker'])
 start('monitor',[executable,'tools/run_official_rehearsal.py','--manifest',str(manifest),'--tag',args.tag,'--url',f'http://127.0.0.1:{args.port}'])
 (out/'run-state.json').write_text(json.dumps(state,indent=2));print(json.dumps(state))

if __name__=='__main__':main()
