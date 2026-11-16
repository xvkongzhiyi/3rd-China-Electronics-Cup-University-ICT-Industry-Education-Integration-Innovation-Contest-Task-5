"""Recover missing alias sidecars from a reproducible cached request; no inference."""
import json,argparse
from pathlib import Path
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.core.database import build_engine
from app.core.config import get_settings
from app.models import SourceDocument,DocumentFragment
from app.extraction.llm_client import LLMClient
from app.extraction.candidate_locator import locate_candidates
p=argparse.ArgumentParser();p.add_argument('--database',required=True);p.add_argument('--batch-id',type=int,required=True);a=p.parse_args()
s=get_settings().model_copy(update={'model_prompt_version':'v7'});client=LLMClient(s)
def forbidden(*args):raise RuntimeError('Refuse new inference while recovering a cached alias map')
client._codex=forbidden;client._http=forbidden
with Session(build_engine('sqlite:///'+str(Path(a.database).resolve()))) as db:
 ids=db.scalars(select(SourceDocument.source_uuid).where(SourceDocument.batch_id==a.batch_id,SourceDocument.source_uuid.is_not(None)).distinct()).all()
 for uid in ids:
  ds=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==a.batch_id,SourceDocument.source_uuid==uid)).all()
  fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in ds])).order_by(DocumentFragment.document_id,DocumentFragment.id)).all()
  text,_,_=locate_candidates(fs,{d.id:d for d in ds},s.model_candidate_chars)
  _,metrics=client.extract(text,a.batch_id,fs);assert metrics['cache_hit'];print(uid,'cached mapping recovered',flush=True)
