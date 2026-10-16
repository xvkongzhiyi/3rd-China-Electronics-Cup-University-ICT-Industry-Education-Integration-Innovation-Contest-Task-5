"""Inventory every original input without LLM outputs; freeze independent review IDs."""
import json,zipfile,hashlib,re,time
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
from lxml import html
import pymupdf
from app.core.config import get_settings
from app.parsers.archive import walk_archive

def main():
 project=Path(__file__).resolve().parents[2];out=project/'backend/artifacts/full-input-audit';out.mkdir(parents=True,exist_ok=True)
 settings=get_settings();records=[];started=time.monotonic()
 with zipfile.ZipFile(next(project.glob('*html*.zip'))) as hz,zipfile.ZipFile(project/'datasets/attachments.zip') as az:
  hi={Path(i.filename).stem:i for i in hz.infolist() if i.filename.endswith('.html')};ai={Path(i.filename).stem:i for i in az.infolist() if not i.is_dir()}
  for index,uid in enumerate(sorted(hi)):
   data=hz.read(hi[uid]);doc=html.fromstring(data.decode('utf-8-sig'));text=' '.join(doc.itertext())
   tables=[]
   for n,t in enumerate(doc.xpath('//table[not(.//table)]')):
    rows=[[re.sub(r'\s+',' ',''.join(c.itertext())).strip() for c in r.xpath('./th|./td')] for r in t.xpath('.//tr')]
    tables.append({'table':n,'rows':rows})
   title=next((r[1] for t in tables for r in t['rows'] if len(r)==2 and r[0]=='采购项目名称'),'')
   buyer=next((r[1] for t in tables for r in t['rows'] if len(r)==2 and r[0]=='采购单位'),'')
   row={'uuid':uid,'title':title,'purchaser':buyer,'html_sha256':hashlib.sha256(data).hexdigest(),
    'html_chars':len(text),'tables':tables,'attachments':[]}
   if uid in ai:
    for leaf in walk_archive(az.read(ai[uid]),settings):
     name=leaf.name
     try:name=name.encode('cp437').decode('gbk')
     except (UnicodeEncodeError,UnicodeDecodeError):pass
     f={'name':name,'kind':leaf.kind,'bytes':len(leaf.data),'sha256':hashlib.sha256(leaf.data).hexdigest(),
      'result_likely':bool(re.search(r'报价|明细|分项|成交|中标',name)) and not bool(re.search(r'招标文件|磋商文件|采购需求',name))}
     if leaf.kind=='pdf':
      try:
       with pymupdf.open(stream=leaf.data,filetype='pdf') as pdf:
        f['pages']=len(pdf);f['scan_pages']=sum(len(''.join(p.get_text().split()))<20 for p in pdf)
      except Exception as e:f['read_error']=type(e).__name__
     row['attachments'].append(f)
   codes={r[0].split('-')[0] for t in tables for r in t['rows'][1:] if r and re.fullmatch(r'\d+-\d+(?:-\d+)?',r[0])}
   row['multi_package']=len(codes)>1
   row['result_scan']=any(f['result_likely'] and f.get('scan_pages',0) for f in row['attachments'])
   row['non_total_pricing']=bool(re.search(r'折扣率|中标单价|执行标准|框架协议|入围',text))
   row['service']=any(any('服务范围' in c for c in t['rows'][0]) for t in tables if t['rows'])
   records.append(row)
   if index%50==0:print(json.dumps({'audited':index+1,'total':len(hi),'seconds':round(time.monotonic()-started,1)}),flush=True)
 inventory={'created_utc':datetime.now(timezone.utc).isoformat(),'count':len(records),'original_attachments':len(ai),'records':records}
 (out/'inventory.json').write_text(json.dumps(inventory,ensure_ascii=False),encoding='utf-8')
 prior=set(json.loads((project/'backend/artifacts/luna-xhigh-100/input-manifest.json').read_text())['uuids'])
 from run_benchmark import DEV,VALIDATION
 prior.update(DEV+VALIDATION);seed='full-independent-review-20261016-v1';selected=[];strata={}
 for group,count,predicate in [('scanned_results',8,lambda r:r['result_scan']),('multiple_packages',8,lambda r:r['multi_package']),('non_total_or_framework',4,lambda r:r['non_total_pricing']),('services',8,lambda r:r['service']),('other',8,lambda r:True)]:
  candidates=[r['uuid'] for r in records if r['uuid'] not in prior and r['uuid'] not in selected and predicate(r)]
  chosen=sorted(candidates,key=lambda x:hashlib.sha256((seed+':'+group+':'+x).encode()).hexdigest())[:count];selected+=chosen;strata[group]=chosen
 manifest={'frozen_utc':datetime.now(timezone.utc).isoformat(),'seed':seed,'count':len(selected),'uuids':selected,'strata':strata,
  'purpose':'source-reviewed quality holdout; no predictions read for selection; no claim of official gold',
  'excluded_prior_notices':len(prior)}
 (out/'independent-review-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'notices':len(records),'leaf_kinds':dict(Counter(f['kind'] for r in records for f in r['attachments'])),
  'pdf_pages':sum(f.get('pages',0) for r in records for f in r['attachments']),'scan_pages':sum(f.get('scan_pages',0) for r in records for f in r['attachments']),
  'elapsed_seconds':round(time.monotonic()-started,2),'independent_notices':len(selected)},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
