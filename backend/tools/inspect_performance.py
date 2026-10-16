"""Inspect timings and file states without reading held-out extraction content."""
import sqlite3,json
from collections import Counter
db=sqlite3.connect('file:data/app.db?mode=ro',uri=True)
for batch in [10]:
 print(json.dumps({'parse_totals':db.execute('select r.parser,count(*),sum(r.duration_ms),max(r.duration_ms) from extraction_run r join source_document d on d.id=r.document_id where d.batch_id=? and r.stage=? group by r.parser',(batch,'parse')).fetchall()}))
 print(json.dumps({'pending_files':db.execute('select source_uuid,kind,filename,size from source_document where batch_id=? and parse_status=?',(batch,'processing')).fetchall()},ensure_ascii=False))
 print(json.dumps({'completed_extract':db.execute('select count(*),sum(r.duration_ms),max(r.duration_ms) from extraction_run r join source_document d on d.id=r.document_id where d.batch_id=? and r.stage=?',(batch,'extract')).fetchall()}))
