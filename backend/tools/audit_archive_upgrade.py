"""Audit every archive after enabling in-memory RAR/7z readers."""
import zipfile,json,time,os,argparse,hashlib
from pathlib import Path
from collections import Counter
from app.parsers.archive import walk_archive
from app.core.config import get_settings
root=Path(__file__).resolve().parents[2];out=root/'backend/artifacts/full-input-audit'
p=argparse.ArgumentParser();p.add_argument('--output',type=Path,default=out/'archive-upgrade-audit.json');p.add_argument('--hashes',action='store_true');args=p.parse_args()
assert not args.output.exists(),'Preserve frozen audits; choose a new --output'
s=get_settings();counts=Counter();unknown=[];started=time.monotonic();by_id=[]
with zipfile.ZipFile(root/'datasets/attachments.zip') as outer:
 for index,entry in enumerate(outer.infolist()):
  if entry.is_dir():continue
  leaves=list(walk_archive(outer.read(entry),s));local=Counter(l.kind for l in leaves);counts.update(local)
  record={'uuid':Path(entry.filename).stem,'kinds':dict(local),'leaf_count':len(leaves)}
  if args.hashes:record['leaves']=[{'name':l.name,'kind':l.kind,'sha256':hashlib.sha256(l.data).hexdigest(),'bytes':len(l.data)} for l in leaves]
  by_id.append(record)
  for l in leaves:
   if l.kind in {'unsupported_format','invalid_archive','archive_reader_unavailable','invalid_zip'}:
    unknown.append({'uuid':Path(entry.filename).stem,'name':l.name,'kind':l.kind,'bytes':len(l.data),
     'head_hex':l.data[:40].hex(),'head_text':l.data[:120].decode('utf-8','replace')})
  if index%100==0:print(index,dict(counts),flush=True)
result={'kinds':dict(counts),'unknown':unknown,'by_notice':by_id,'elapsed_seconds':time.monotonic()-started}
args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'kinds':dict(counts),'unknown_count':len(unknown),'elapsed_seconds':result['elapsed_seconds']}),flush=True)
