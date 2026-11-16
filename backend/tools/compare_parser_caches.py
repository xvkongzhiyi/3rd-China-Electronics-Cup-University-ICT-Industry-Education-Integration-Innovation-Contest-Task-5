"""Compare every parsed source fragment in two isolated cold runs."""
import argparse,json,hashlib
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--left',type=Path,required=True);p.add_argument('--right',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
left={f.name:f for f in a.left.glob('*.json')};right={f.name:f for f in a.right.glob('*.json')};differences=[];pages=0;fragments=0
def canonical(path):
 value=json.loads(path.read_text());result=[]
 for f in value['fragments']:
  f=dict(f)
  if f.get('bbox_json'):
   try:
    m=json.loads(f['bbox_json'])
    if isinstance(m,dict) and 'image_path' in m:m['image_path']=Path(m['image_path']).name
    f['bbox_json']=m
   except (TypeError,ValueError):pass
  result.append(f)
 return {'fragments':result,'warnings':value['warnings']}
for name in sorted(set(left)|set(right)):
 if name not in left or name not in right:differences.append({'cache_key':name,'reason':'missing_source_result'});continue
 x=canonical(left[name]);y=canonical(right[name]);fragments+=len(x['fragments']);pages+=len({f['page_no'] for f in x['fragments'] if f['page_no'] is not None})
 if x!=y:differences.append({'cache_key':name,'reason':'source_fragment_or_warning_difference','left_fragments':len(x['fragments']),'right_fragments':len(y['fragments'])})
report={'kind':'complete source parser equivalence for identical cold100 inputs','left_documents':len(left),'right_documents':len(right),'fragments_compared':fragments,'document_pages_with_fragments':pages,'all_equal':not differences,'differences':differences,'ignored':'Runtime/cache metrics and the absolute cache root of otherwise identical source images only.','model_outputs_compared':False,'official_score':None}
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,indent=2));print(json.dumps(report));assert report['all_equal']
