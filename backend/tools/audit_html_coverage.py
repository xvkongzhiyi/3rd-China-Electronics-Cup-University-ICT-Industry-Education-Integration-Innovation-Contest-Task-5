"""Source-only comparison of the frozen HTML parser and full prose preservation."""
import json,zipfile,re,unicodedata,importlib.util,time
from pathlib import Path
from lxml import html
from app.parsers.html import parse_html
root=Path(__file__).resolve().parents[2];out=root/'backend/artifacts/full-input-audit'
frozen=root/'backend/artifacts/full-v4-runtime/backend/app/parsers/html.py'
spec=importlib.util.spec_from_file_location('app.parsers._frozen_html_control',frozen);old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
def n(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
records=[];facts=[];start=time.monotonic()
with zipfile.ZipFile(next(root.glob('*html*.zip'))) as z:
 for entry in z.infolist():
  if not entry.filename.endswith('.html'):continue
  uid=Path(entry.filename).stem;data=z.read(entry);before=old.parse_html(data);after=parse_html(data)
  b=n(''.join(f.text for f in before.fragments));a=n(''.join(f.text for f in after.fragments))
  dom=html.fromstring(data.decode('utf-8-sig'))
  for element in dom.xpath('//script|//style|//nav|//footer|//noscript'):element.drop_tree()
  text=re.sub(r'\s+',' ',' '.join(dom.itertext()))
  names=[]
  for match in re.finditer(r'(?:供应商名称|中标供应商名称)\s*[:：]\s*([^:：；;]{2,160})',text):
   name=re.split(r'供应商地址|中标[（(]|成交金额|供应商代码',match[1])[0].strip()
   if not name or len(name)>100:continue
   key=(uid,n(name))
   if key in names:continue
   names.append(key);fact={'uuid':uid,'supplier':name,'original_html_label':'供应商名称','before':n(name) in b,'after':n(name) in a}
   facts.append(fact)
  records.append({'uuid':uid,'old_fragments':len(before.fragments),'new_fragments':len(after.fragments),'old_chars':len(b),'new_chars':len(a),
    'recovered_named_winners':sum(not f['before'] and f['after'] for f in facts if f['uuid']==uid)})
result={'kind':'source-only parser coverage comparison','predictions_read':False,'notices':len(records),'records':records,'supplier_label_facts':facts,
 'before_supported':sum(f['before'] for f in facts),'after_supported':sum(f['after'] for f in facts),'seconds':time.monotonic()-start}
(out/'html-prose-upgrade-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in {'records','supplier_label_facts'}}))
