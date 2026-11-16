"""Choose a cited data row for the single-fragment evidence API."""
import json
from app.extraction.normalizer import normalized_text

def evidence_index(fragments):
    result={}
    for f in fragments:
        try:m=json.loads(f.bbox_json or '{}')
        except (ValueError,TypeError):m={}
        if not isinstance(m,dict):m={}
        result[f.id]=(normalized_text(f.text),m, bool(m.get('header') or m.get('html_table') and f.row_no==m.get('header_row')))
    return result

def select_evidence(name,ids,index,values=()):
    needle=normalized_text(name or '');best=None
    for fid in ids:
        if fid not in index:continue
        text,m,header=index[fid]
        score=1000*int(bool(needle) and needle in text)+100*int(bool(m.get('native_table')))+50*int(bool(m.get('html_table')))-500*int(header)+20*int(bool(m.get('visual')))
        score+=sum(5 for v in values if v and normalized_text(str(v)) in text)
        rank=(score,-len(text),-fid)
        if best is None or rank>best[0]:best=(rank,fid)
    return best[1] if best else ids[0]
