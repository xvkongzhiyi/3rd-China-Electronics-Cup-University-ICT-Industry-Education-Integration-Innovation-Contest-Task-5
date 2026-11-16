import re
from .table_reconciler import table_metadata

PATTERN = re.compile(r"中标|成交|供应商|投标|报价|品牌|型号|单价|总价|数量|标的|采购单位|项目名称|采购包|合同包|分项|得分|审查|生产厂家")


def locate_candidates(fragments, documents, max_chars=55000):
    """Keep nearby headers/rows together; a source label accompanies every fragment."""
    ranked = []
    for i, f in enumerate(fragments):
        doc = documents[f.document_id]
        score = len(PATTERN.findall(f.text))
        if f.text.startswith("VISUAL_PAGE:"): score += 100
        if doc.kind == "html": score += 8
        if re.search(r"分项|报价明细|标的|开标|得分|评审", doc.filename): score += 8
        if re.search(r"招标文件|磋商文件|采购需求", doc.filename): score -= 8
        ranked.append((score, i))
    selected = set(); length = 0
    doc_alias={did:i+1 for i,did in enumerate(documents)}
    manifests={did:f'[D{doc_alias[did]};{doc.kind};{doc.filename}]\n' for did,doc in documents.items()}
    included_docs=set()
    def line_for(f):
        doc=documents[f.document_id];meta=table_metadata(f);context=''
        if meta and f.row_no==meta['header_row']:
            context=';section='+meta['section']+';context='+' '.join(meta['context'])[-400:]
        return f"[F{f.id};D{doc_alias[f.document_id]};page={f.page_no};table={f.table_no};row={f.row_no}{context}] {f.text}\n"
    def include(i):
        nonlocal length
        f=fragments[i];line=line_for(f)
        extra=0 if f.document_id in included_docs else len(manifests[f.document_id])
        if length+len(line)+extra>max_chars:return
        selected.add(i);length+=len(line)+extra;included_docs.add(f.document_id)
    # Procurement metadata must survive attachment candidate cropping.
    primary_html = min((d.id for d in documents.values() if d.kind == "html"), default=None)
    for i, f in enumerate(fragments):
        if f.document_id == primary_html and (f.table_no == 0 or f.dom_path == "/html/head/title"):
            include(i)
    # The primary result tables are an enumerable coverage baseline. Preserve
    # them before long tender appendices and OCR pages compete for the budget.
    for i,f in enumerate(fragments):
        if i in selected or f.document_id!=primary_html:continue
        include(i)
    for score, i in sorted(ranked, reverse=True):
        if score <= 0: continue
        for j in range(max(0, i - 1), min(len(fragments), i + 3)):
            if j in selected: continue
            include(j)
    lines = [manifests[did].rstrip('\n') for did in documents if did in included_docs]
    for i in sorted(selected):
        lines.append(line_for(fragments[i]).rstrip('\n'))
    return "\n".join(lines), {fragments[i].id for i in selected}, len(selected) < len(fragments)
