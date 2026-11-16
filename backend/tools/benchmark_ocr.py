"""Measure identical original development pages, no model calls or gold editing."""
import argparse,time,json,hashlib,os
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--tag',required=True);args=p.parse_args()
from app.parsers.image import parse_image,ocr_engine
import pymupdf
source=Path('artifacts/quality-eval-v1/sources/t20260601_26667066')
images=[source/'0.image']
for index in [3,6]:
 with pymupdf.open(source/(str(index)+'.pdf')) as doc:
  out=Path('artifacts/full-input-audit')/f'ocr-benchmark-{index}.png'
  if not out.exists():out.write_bytes(doc[0].get_pixmap(matrix=pymupdf.Matrix(1.8,1.8)).tobytes('png'))
  images.append(out)
assert images
start=time.perf_counter();engine=ocr_engine();initial=time.perf_counter()-start
rows=[]
for path in images:
 started=time.perf_counter();r=parse_image(path.read_bytes());text='\n'.join(f.text for f in r.fragments)
 rows.append({'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'seconds':time.perf_counter()-started,'text':text,'fragments':len(r.fragments)})
sessions=[]
for name in ('text_detector','text_recognizer','text_cls'):
 for value in vars(getattr(engine,name,object())).values():
  if hasattr(value,'session') and hasattr(value.session,'get_providers'):sessions.append(value.session)
result={'tag':args.tag,'device':os.getenv('ICT_OCR_DEVICE','cpu'),'initialization_seconds':initial,'pages':rows,
 'providers':[s.get_providers() for s in sessions]}
out=Path('artifacts/full-input-audit')/(args.tag+'.json');out.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'tag':args.tag,'initialization':initial,'seconds':[r['seconds'] for r in rows],'fragments':[r['fragments'] for r in rows],'providers':result['providers']}),flush=True)
