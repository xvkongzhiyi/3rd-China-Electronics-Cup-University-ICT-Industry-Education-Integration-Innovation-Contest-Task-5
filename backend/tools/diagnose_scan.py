"""Inspect a difficult development sample with traceable model attempts."""
import json
from pathlib import Path
from sqlalchemy import select
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import SourceDocument,DocumentFragment
from app.extraction.candidate_locator import locate_candidates
from app.extraction.llm_client import LLMClient

uid='t20260206_26155241';settings=get_settings()
with SessionLocal() as db:
    docs=db.scalars(select(SourceDocument).where(SourceDocument.batch_id==2,SourceDocument.source_uuid==uid)).all()
    fs=db.scalars(select(DocumentFragment).where(DocumentFragment.document_id.in_([d.id for d in docs])).order_by(DocumentFragment.id)).all()
    text,ids,cropped=locate_candidates(fs,{d.id:d for d in docs},settings.model_candidate_chars)
client=LLMClient(settings);original=client._codex;attempt=[0]
def traced(prompt,images=None):
    result,usage=original(prompt,images);attempt[0]+=1
    Path(f'artifacts/scan-attempt-{attempt[0]}.json').write_text(result,encoding='utf-8')
    return result,usage
client._codex=traced
result,metrics=client.extract(text,2,[f for f in fs if f.id in ids])
Path('artifacts/scan-extraction.json').write_text(result.model_dump_json(indent=2),encoding='utf-8')
print(json.dumps({'metrics':metrics,'packages':len(result.packages),'items':sum(len(p.items) for p in result.packages)},ensure_ascii=False))
