from concurrent.futures import ThreadPoolExecutor
from sqlalchemy.orm import Session
from app.core.database import build_engine,Base
from app.models import DatasetBatch,SourceDocument,DocumentFragment
from app.services.ingestion import snapshot_fragments

def test_model_evidence_remains_readable_after_owner_session_rollback(tmp_path):
 engine=build_engine('sqlite:///'+str(tmp_path/'source.db'));Base.metadata.create_all(engine)
 with Session(engine) as db:
  b=DatasetBatch(name='snapshot');db.add(b);db.flush()
  d=SourceDocument(batch_id=b.id,kind='html',filename='source.html',sha256='0'*64,size=1);db.add(d);db.flush()
  f=DocumentFragment(document_id=d.id,text='original evidence');db.add(f);db.commit()
  frozen=snapshot_fragments([f]);fid=f.id;db.rollback()
 # The ORM instance is now detached and expired. Evidence uses plain data only.
 engine.dispose()
 with ThreadPoolExecutor(max_workers=2) as pool:
  assert list(pool.map(lambda _: (frozen[0].id,frozen[0].text),range(4)))==[(fid,'original evidence')]*4
