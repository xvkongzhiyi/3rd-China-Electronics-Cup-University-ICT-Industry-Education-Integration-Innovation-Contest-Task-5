"""Refresh native quote grids without repeating OCR or changing original PDFs."""
import hashlib,json,re
from collections import defaultdict
from app.models import DocumentFragment,ExtractionRun
from app.parsers.archive import walk_archive
from app.parsers.pdf import parse_pdf

def native_meta(f):
 try:
  value=json.loads(f.bbox_json or '{}')
  return value if isinstance(value,dict) and value.get('native_table') else None
 except (ValueError,TypeError):return None

def row_key(page,row,cells):
 return page,row,tuple(re.sub(r'\s+','',v or '') for v in cells)

def refresh_native_tables(db,documents,fragments,attachment_data,settings):
 native_documents={f.document_id for f in fragments if native_meta(f)}
 selected={d.id:d for d in documents if d.kind=='pdf' and (d.id in native_documents
    or (re.search(r'分项|报价|明细|成交清单',d.filename.rsplit('/',1)[-1]) and not re.search(r'招标文件|磋商文件|采购需求',d.filename)))}
 if not selected or not attachment_data:return {'updated':0,'added':0,'superseded':0}
 by_hash=defaultdict(list)
 for d in selected.values():by_hash[d.sha256].append(d)
 statistics={'updated':0,'added':0,'superseded':0}
 processed_hashes=set()
 for leaf in walk_archive(attachment_data,settings):
  digest=hashlib.sha256(leaf.data).hexdigest()
  if leaf.kind!='pdf' or digest not in by_hash or digest in processed_hashes:continue
  processed_hashes.add(digest)
  try:parsed=parse_pdf(leaf.data,settings.model_copy(update={'ocr_enabled':False,'vision_enabled':False}),source_name=leaf.name)
  except Exception:continue
  new=[f for f in parsed.fragments if native_meta(f)]
  for doc in by_hash[digest]:
   old=[f for f in fragments if f.document_id==doc.id and native_meta(f)];lookup=defaultdict(list);matched=set()
   if old and not new:
    statistics.setdefault('incomplete_refresh_retained',0);statistics['incomplete_refresh_retained']+=1
    continue
   for f in old:
    m=native_meta(f);lookup[row_key(f.page_no,f.row_no,m.get('source_cells',m['cells']))].append(f)
   for f in new:
    m=native_meta(f);key=row_key(f.page_no,f.row_no,m.get('source_cells',m['cells']));candidates=lookup.get(key,[])
    previous=next((r for r in candidates if r.id not in matched),None)
    if previous is not None:
     previous.text=f.text;previous.bbox_json=f.bbox_json;previous.table_no=f.table_no;matched.add(previous.id);statistics['updated']+=1
    else:db.add(DocumentFragment(document_id=doc.id,**f.__dict__));statistics['added']+=1
   for f in old:
    if f.id not in matched:
     metadata=native_meta(f);metadata['native_table']=False;metadata['native_table_superseded']=True
     f.bbox_json=json.dumps(metadata,ensure_ascii=False);statistics['superseded']+=1
   db.add(ExtractionRun(document_id=doc.id,stage='parse',parser='native_table_refresh',status='parsed',cache_hit=False,
      duration_ms=0,metrics_json=json.dumps({'parser_version':'horizontal-native-v3','ocr_pages':0,'original_pdf_unchanged':True})))
 return statistics
