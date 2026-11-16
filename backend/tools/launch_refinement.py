"""Pin final source and launch complete revalidation after the original full pass."""
import subprocess,zipfile,os,json,sys,hashlib,argparse
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--tag',default='full-v8-all');p.add_argument('--code-directory',default='full-v8-code')
p.add_argument('--source-database',type=Path);p.add_argument('--skip-native-refresh',action='store_true');p.add_argument('--no-model',action='store_true');p.add_argument('--fresh-uuids-manifest',type=Path);args=p.parse_args()
root=Path(__file__).resolve().parents[1];project=root.parent;tag=args.tag
folder=root/'artifacts'/args.code_directory;folder.mkdir(exist_ok=True);archive=folder/'source.zip'
assert not archive.exists(),'Pinned release already exists'
commit=subprocess.check_output(['git','-C',str(project),'rev-parse','HEAD'],text=True).strip()
assert not subprocess.check_output(['git','-C',str(project),'status','--porcelain','--','backend'],text=True).strip(),'Commit code before pinning release'
subprocess.run(['git','-C',str(project),'archive','--format=zip','--output',str(archive),commit,'backend'],check=True)
with zipfile.ZipFile(archive) as z:z.extractall(folder)
code=folder/'backend';(code/'.source-commit').write_text(commit)
(code/'.tools').symlink_to(root/'.tools',target_is_directory=True)
env=os.environ.copy();env['PYTHONPATH']=str(code);env['OMP_NUM_THREADS']='1';env['OPENBLAS_NUM_THREADS']='1'
out=root/'artifacts'/tag;out.mkdir(exist_ok=True);log=(out/'refinement.log').open('ab')
command=[sys.executable,str(code/'tools/refine_full_batch.py'),'--batch-id','10','--tag',tag,'--live-backend',str(root),'--wait','--concurrency','16']
if args.source_database:command+=['--source-database',str(args.source_database.resolve())]
if args.skip_native_refresh:command+=['--skip-native-refresh']
if args.no_model:command+=['--no-model']
if args.fresh_uuids_manifest:command+=['--fresh-uuids-manifest',str(args.fresh_uuids_manifest.resolve())]
p=subprocess.Popen(command,cwd=root,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
metadata={'pid':p.pid,'source_commit':commit,'source_zip_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'source_directory':str(code),'starts_after_original_full_pass':True}
(out/'launch.json').write_text(json.dumps(metadata,indent=2),encoding='utf-8');print(json.dumps(metadata))
