"""Retry every failed legacy DOC in a new DB; original bytes/DB stay intact."""
import argparse,json,sqlite3,zipfile,hashlib,time,subprocess,sys
from pathlib import Path
from collections import defaultdict,Counter
from sqlalchemy import select,func,insert
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import build_engine
from app.models import SourceDocument,DocumentFragment,ExtractionRun
from app.services.ingestion import source_entries,issue
from app.parsers.archive import walk_archive
from app.parsers.registry import parse_document,_parse_identity

p=argparse.ArgumentParser();p.add_argument('--source-database',required=True,type=Path);p.add_argument('--tag',default='full-padding-source');a=p.parse_args()
root=Path(__file__).resolve().parents[1];out=root/'artifacts'/a.tag;out.mkdir(exist_ok=True);database=out/'app.db';assert not database.exists()
source=sqlite3.connect('file:'+str(a.source_database.resolve())+'?mode=ro',uri=True);target=sqlite3.connect(database);source.backup(target);target.close();source.close()
s=get_settings();began=time.monotonic();records=[];affected=set();stats=Counter()
with Session(build_engine('sqlite:///'+str(database))) as db,zipfile.ZipFile(root/'data/uploads/10/attachments.zip') as z:
    docs=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==10,SourceDocument.kind=='doc',SourceDocument.parse_status!='parsed')).all()
    by_uuid=defaultdict(list)
    for d in docs:by_uuid[d.source_uuid].append(d)
    index=source_entries(root/'data/uploads/10/attachments.zip','.zip')
    for uid,group in sorted(by_uuid.items()):
        lookup=defaultdict(list)
        for d in group:lookup[d.sha256].append(d)
        found=set()
        for leaf in walk_archive(z.read(index[uid]),s):
            digest=hashlib.sha256(leaf.data).hexdigest()
            if digest not in lookup:continue
            parsed=parse_document(leaf.data,leaf.name,s,10)
            for d in lookup[digest]:
                if d.id in found:continue
                found.add(d.id)
                assert db.scalar(select(func.count()).select_from(DocumentFragment).where(DocumentFragment.document_id==d.id))==0
                if parsed.fragments:
                    db.execute(insert(DocumentFragment),[dict(document_id=d.id,**f.__dict__) for f in parsed.fragments]);d.parse_status='parsed';affected.add(uid);stats['documents_recovered']+=1
                else:stats['still_unreadable']+=1
                for warning in parsed.warnings:issue(db,10,uid,warning,'Legacy DOC source retry: '+d.filename)
                db.add(ExtractionRun(document_id=d.id,stage='parse',parser='legacy_sector_padding',status=d.parse_status,cache_hit=parsed.metrics.get('cache_hit',False),duration_ms=parsed.metrics.get('duration_ms',0),metrics_json=json.dumps(parsed.metrics)))
                records.append({'document_id':d.id,'uuid':uid,'sha256':digest,'original_bytes':len(leaf.data),'filename':d.filename,'status':d.parse_status,'fragments':len(parsed.fragments),'text_characters':sum(len(f.text) for f in parsed.fragments),'parser_cache_key':_parse_identity(leaf.data,leaf.name,s)[1],**parsed.metrics})
            db.commit()
        assert found=={d.id for d in group},'Every failed original DOC must be matched by content hash'
        if len(records)%20==0:print(json.dumps({'processed_documents':len(records),'statistics':dict(stats)}),flush=True)
commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
report={'kind':'isolated legacy source-fragment refresh, before extraction revalidation','notices':1038,'documents_retried':len(records),'statistics':dict(stats),'affected_notice_count':len(affected),'elapsed_seconds':time.monotonic()-began,'original_database_preserved':str(a.source_database),'source_code_commit':commit,'model_calls':0,'reference_answers_used':False,'records':records}
(out/'refinement-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));(out/'fresh-manifest.json').write_text(json.dumps({'uuids':sorted(affected),'reason':'newly readable original DOC source evidence; regenerate interpretation without reference answers','count':len(affected)},indent=2));print(json.dumps({k:v for k,v in report.items() if k!='records'}))
