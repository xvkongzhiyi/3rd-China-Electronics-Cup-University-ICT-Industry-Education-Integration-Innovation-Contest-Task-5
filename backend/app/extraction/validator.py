from decimal import Decimal
import re
import json

from .normalizer import money_fen, normalized_text, quantity
from .table_reconciler import reconcile_primary_tables
from .quote_reconciler import reconcile_quotes


class EvidenceError(ValueError):
    pass


def number_supported(raw, source):
    if raw is None: return True
    if normalized_text(raw) in normalized_text(source): return True
    def numbers(value):
        return {Decimal(m.replace(",", "").replace("，", ""))
                for m in re.findall(r"(?<![\d.])-?\d[\d,，]*(?:\.\d+)?", value)}
    wanted = numbers(raw)
    return bool(wanted) and wanted.issubset(numbers(source))


def supporting_text(fragments):
    """Rejoin wrapped OCR cells by overlapping x coordinates, within one page.

    Reading lines alone interleaves neighboring columns between two halves of a
    valid product name. Coordinate-based evidence preserves those actual words.
    """
    columns = []
    for f in fragments:
        if not f.bbox_json: continue
        try: boxes = json.loads(f.bbox_json)
        except (ValueError, TypeError): continue
        tokens = f.text.split(" | ")
        if not isinstance(boxes, list) or len(boxes) != len(tokens): continue
        for token, box in zip(tokens, boxes):
            if not isinstance(box, list) or len(box) != 4 or not isinstance(box[0], list): continue
            left = min(p[0] for p in box);right = max(p[0] for p in box)
            group = next((g for g in columns if g[0] == f.document_id and g[1] == f.page_no
                and min(right,g[3])-max(left,g[2]) >= .5 * min(max(right-left,1),max(g[3]-g[2],1))), None)
            if group is None:
                group = [f.document_id,f.page_no,left,right,[]];columns.append(group)
            group[4].append(token)
    return "\n".join([f.text for f in fragments] + ["".join(g[4]) for g in columns]
        + ["".join(re.sub(r"^\d{1,3}(?=[\u4e00-\u9fff])","",token) for token in g[4]) for g in columns])


def is_visual(fragment):
    try:return bool(json.loads(fragment.bbox_json or '{}').get('visual'))
    except (ValueError,AttributeError,TypeError):return False


def repair_name_citations(result,fragments):
    """Locate literal entity names in real source fragments; never invent F IDs."""
    issues=[];known={f.id:f for f in fragments}
    for p in result.packages:
        for row in p.awards+p.bids+p.items:
            name=getattr(row,'supplier',None) if row in p.awards else row.name
            if not name or not row.evidence_ids or any(i not in known for i in row.evidence_ids):continue
            needle=normalized_text(name)
            if needle in normalized_text(supporting_text([known[i] for i in row.evidence_ids])):continue
            if any(is_visual(known[i]) for i in row.evidence_ids):continue
            cited_docs={known[i].document_id for i in row.evidence_ids}
            ordered=sorted(fragments,key=lambda f:(f.document_id not in cited_docs,getattr(f,'source_order',f.id)))
            found=next(([f.id] for f in ordered if needle in normalized_text(f.text)),None)
            if found is None:
                groups={}
                for f in ordered:groups.setdefault((f.document_id,f.page_no),[]).append(f)
                for fs in groups.values():
                    for start in range(len(fs)):
                        window=fs[start:start+5]
                        joined='';ids=[]
                        for f in window:
                            joined+=normalized_text(f.text);ids.append(f.id)
                            if len(joined)>4000:break
                            if needle in joined:found=ids;break
                        if found:break
                    if found:break
            if found:
                row.evidence_ids=sorted(set(row.evidence_ids+found));issues.append('LITERAL_NAME_CITATION_RECOVERED')
    return issues


def validate_extraction(result, fragments):
    """Reject invalid references; quarantine unsupported fields rather than invent facts."""
    issues = reconcile_primary_tables(result, fragments)
    issues += reconcile_quotes(result,fragments)
    issues += repair_name_citations(result,fragments)
    for p in result.packages:
        named_items=[i for i in p.items if i.name and i.name.strip()]
        if len(named_items)!=len(p.items):issues.append('UNNAMED_ITEM_WITHHELD')
        p.items=named_items
    fatal_errors = []
    texts = {f.id: f.text for f in fragments}
    all_text = normalized_text("\n".join(texts.values()))
    if not result.project_name.strip() or normalized_text(result.project_name) not in all_text:
        raise EvidenceError("UNGROUNDED_PROJECT")
    if result.purchaser is None:
        buyers = {f.text.split(" | ", 1)[1].strip() for f in fragments
                  if f.table_no == 0 and f.text.startswith("采购单位 | ") and f.text.count(" | ") == 1}
        buyers.discard("")
        if len(buyers) == 1:
            result.purchaser = next(iter(buyers));issues.append("PRIMARY_METADATA_RECOVERED")
    if result.purchaser and normalized_text(result.purchaser) not in all_text:
        raise EvidenceError(f"UNGROUNDED_PURCHASER: name={result.purchaser!r}; use the exact procurement-unit name in the primary HTML evidence, or null if truly missing")
    seen = set()
    for p in result.packages:
        if p.key in seen: raise EvidenceError("DUPLICATE_PACKAGE_KEY")
        seen.add(p.key)
        if result.notice_type != "award" or p.status != "awarded":
            if p.awards: issues.append("NON_AWARD_SUPPLIERS_QUARANTINED")
            p.awards = []
            for item in p.items:
                item.record_type = "framework" if result.notice_type == "framework" or p.status == "framework" else "requirement"
        for row in [p] + p.awards + p.bids + p.items:
            if row.confidence is not None and row.confidence < .7: issues.append("LOW_CONFIDENCE")
            if not row.evidence_ids or any(i not in texts for i in row.evidence_ids):
                fatal_errors.append(f"INVALID_EVIDENCE_REFERENCE: {type(row).__name__} package={p.key!r} ids={row.evidence_ids}; use nonempty real F ids")
                continue
            raw_source=supporting_text([f for f in fragments if f.id in row.evidence_ids])
            source = normalized_text(raw_source)
            visual = any(is_visual(f) for f in fragments if f.id in row.evidence_ids)
            if visual:issues.append("VISUAL_EVIDENCE_USED")
            from .contracts import AwardData, BidData, ItemData
            name = row.supplier if isinstance(row, AwardData) else row.name if isinstance(row, (BidData, ItemData)) else None
            if name and normalized_text(name) not in source and not visual:
                fatal_errors.append(f"UNGROUNDED_ENTITY_NAME: {type(row).__name__} name={name!r} ids={row.evidence_ids}; cite exact supporting fragments or remove this unsupported record")
            for field in ("amount_raw", "unit_price_raw", "total_price_raw", "quantity_raw"):
                if not visual and hasattr(row, field) and getattr(row, field) and not number_supported(getattr(row, field), raw_source):
                    setattr(row, field, None); issues.append("UNGROUNDED_" + field.upper())
        for item in p.items:
            source = normalized_text(supporting_text([f for f in fragments if f.id in item.evidence_ids]))
            visual = any(is_visual(f) for f in fragments if f.id in item.evidence_ids)
            for field in ("category", "brand", "model", "manufacturer", "supplier"):
                value = getattr(item, field)
                if value and value.strip() in {"/", "-", "—", "无", "未提供", "未公示", "详见附件", "详见采购文件"}:
                    setattr(item, field, None);continue
                if value and normalized_text(value) not in source and not visual:
                    setattr(item, field, None); issues.append("UNGROUNDED_" + field.upper())
            q, _ = quantity(item.quantity_raw)
            unit = money_fen(item.unit_price_raw, item.amount_unit)
            total = money_fen(item.total_price_raw, item.amount_unit)
            if q is not None and unit is not None and total is not None and abs(Decimal(q) * unit - total) > 100:
                issues.append("ITEM_AMOUNT_MISMATCH")
        if p.mapping_status == "unknown": issues.append("PACKAGE_MAPPING_UNKNOWN")
    if fatal_errors:
        # One failed row previously hid all later errors. Three repair attempts
        # could then fix three rows and still fail an otherwise valid notice.
        # Report the independent problems together; every constraint stays strict.
        detail='\n'.join(fatal_errors[:32])
        if len(fatal_errors)>32:detail+=f'\n{len(fatal_errors)-32} additional evidence errors.'
        raise EvidenceError('EVIDENCE_VALIDATION_ERRORS:\n'+detail)
    return result, sorted(set(issues))
