"""Replay persistence in an isolated SQLite backup; never mutate the live batch."""
import argparse,sqlite3,time,json,traceback
from pathlib import Path
from sqlalchemy import create_engine,select,delete
from sqlalchemy.orm import Session
from app.models import SourceDocument,DocumentFragment,AnnouncementResult
from app.extraction.contracts import Extraction
from app.extraction.structured import try_structured
from app.services.ingestion import persist_extraction
p=argparse.ArgumentParser();p.add_argument('--batch-id',type=int,required=True);p.add_argument('--uuid',required=True);args=p.parse_args()
root=Path(__file__).resolve().parents[1];copy=root/'data'/f'isolated-replay-{int(time.time())}.sqlite'
source=sqlite3.connect('file:'+str(root/'data/app.db')+'?mode=ro',uri=True);target=sqlite3.connect(copy);source.backup(target);source.close();target.close()
with Session(create_engine('sqlite:///'+str(copy))) as db:
 ds=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==args.batch_id,SourceDocument.source_uuid==args.uuid)).all()
 fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in ds])).order_by(DocumentFragment.id)).all();ids={f.id for f in fs}
 pair=None
 for path in (root/'data/cache'/str(args.batch_id)/'llm').glob('*.json'):
  value=json.loads(path.read_text())
  if 'result' not in value:continue
  referenced={i for pkg in value['result']['packages'] for i in pkg['evidence_ids']}
  if referenced & ids:pair=(Extraction.model_validate(value['result']),value['metrics']);break
 if pair is None:pair=try_structured(fs,ds)
 assert pair is not None,'No successful extraction cache located'
 db.execute(delete(AnnouncementResult).where(AnnouncementResult.batch_id==args.batch_id,AnnouncementResult.source_uuid==args.uuid));db.commit()
 try:persist_extraction(db,args.batch_id,args.uuid,pair[0],fs,ds[0].id,pair[1]);print('Replay succeeded')
 except Exception:traceback.print_exc()
print('Isolated replay database:',copy)
