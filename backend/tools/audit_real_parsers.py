"""Find and parse two real XLSX attachments without executing workbook content."""
import io
import json
import zipfile
from pathlib import Path

from app.core.config import get_settings
from app.parsers.archive import detect_kind, validate_entries
from app.parsers.registry import parse_document

root=Path(__file__).resolve().parents[2];s=get_settings();found=[]


def visit(data, name, depth=0):
    if depth>3 or len(found)>=2:return
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos=validate_entries(z,s)
        for f in infos:
            if f.is_dir():continue
            if f.filename.lower().endswith('.xlsx'):
                content=z.read(f)
                if detect_kind(content,f.filename)!='xlsx':continue
                parsed=parse_document(content,f.filename,s,batch_id=0)
                found.append({'source':name+'/'+f.filename,'kind':'xlsx','fragments':len(parsed.fragments),
                              'sample':[v.text for v in parsed.fragments[:3]],'metrics':parsed.metrics})
                print(json.dumps(found[-1],ensure_ascii=False),flush=True)
                if len(found)>=2:return
        for f in infos:
            if f.filename.lower().endswith('.zip'):
                content=z.read(f)
                if detect_kind(content,f.filename)=='zip':visit(content,name+'/'+f.filename,depth+1)
                if len(found)>=2:return


with zipfile.ZipFile(root/'datasets/attachments.zip') as outer:
    for i,f in enumerate(outer.infolist()):
        if f.is_dir():continue
        try:visit(outer.read(f),f.filename)
        except Exception as exc:print('skip',f.filename,type(exc).__name__,flush=True)
        if len(found)>=2:break
(root/'backend/artifacts/xlsx-parser-report.json').write_text(json.dumps(found,ensure_ascii=False,indent=2),encoding='utf-8')
if len(found)<2:raise SystemExit('Two real XLSX inputs not found')
