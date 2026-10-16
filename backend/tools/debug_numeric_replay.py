"""Replay saved model JSON without inference and explain numeric quarantine."""
from pathlib import Path
import re,json
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.core.database import build_engine
from app.core.config import get_settings
from app.models import SourceDocument,DocumentFragment
from app.extraction.candidate_locator import locate_candidates
from app.extraction.llm_client import LLMClient
from app.extraction import validator
root=Path.cwd();s=get_settings();raw=next((s.cache_dir/'8/llm').glob('72c8788ed9262903efabac74715ba3a024b334a8ddc22d0d863e2b09b94168bd.attempt-*.raw.json'))
output=json.loads(raw.read_text())['output'];old=validator.number_supported
def observe(raw,source):
 value=old(raw,source)
 if raw and ('258' in raw or '240' in raw):print(json.dumps({'raw':raw,'supported':value,'source':source[:2500]},ensure_ascii=False))
 return value
validator.number_supported=observe
with Session(build_engine('sqlite:///'+str(root/'artifacts/full-v7-canary/app.db'))) as db:
 ds=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==8,SourceDocument.source_uuid=='t20260706_26881676')).all()
 fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in ds])).order_by(DocumentFragment.document_id,DocumentFragment.id)).all()
 text,_,_=locate_candidates(fs,{d.id:d for d in ds},s.model_candidate_chars)
 c=LLMClient(s.model_copy(update={'cache_dir':root/'artifacts/pure-numeric-replay-cache'}));c._codex=lambda *args:(output,{})
 result,metrics=c.extract(text,8,fs);print(result.model_dump_json());print(metrics['validation_issues'])
