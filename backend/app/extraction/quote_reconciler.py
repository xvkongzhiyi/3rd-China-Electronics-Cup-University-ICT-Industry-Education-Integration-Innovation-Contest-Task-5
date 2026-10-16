"""Source-exact native quotation table reconciliation with total-price checks."""
import json,re
from collections import defaultdict
from decimal import Decimal
from .normalizer import normalized_text,money_fen,quantity
from .contracts import ItemData
from .table_reconciler import first,package_number

def native_rows(fragments):
    # Quotation tables continue across pages but often print currency only on
    # the first page. Use an explicit earlier heading in the same document.
    # Award totals and currency declarations in other files are not substitutes.
    headings=defaultdict(list)
    for f in fragments:
        matches=set(re.findall(r'人民币[/／]?(亿元|万元|元)',normalized_text(f.text)))
        if len(matches)==1:headings[f.document_id].append((f.page_no or 0,f.id,matches.pop()))
    for f in fragments:
        try:m=json.loads(f.bbox_json or '{}')
        except (ValueError,TypeError):continue
        if not isinstance(m,dict) or not m.get('native_table') or m.get('header'):continue
        name=m.get('source_name','')
        if re.search(r'文件集|招标文件|磋商文件|采购需求',name):continue
        values={normalized_text(h):re.sub(r'\s+','',v or '') for h,v in zip(m['headers'],m['cells'])}
        item_name=first(values,['货物名称','服务名称','工程名称'])
        if not item_name or re.search(r'^(?:货物名称|服务名称|工程名称|合计|总计|填写|XX|xxx|[.。/—-]+)$',item_name):continue
        q=first(values,['数量']);unit_price=first(values,['单价']);total=first(values,['总价','响应报价'])
        if q is None and unit_price is None and total is None:continue
        currency=m.get('currency')
        if not currency:
            preceding=[h for h in headings[f.document_id] if h[0]<=(f.page_no or 0)]
            if preceding:
                page=max(h[0] for h in preceding);nearest=[h for h in preceding if h[0]==page]
                if len({h[2] for h in nearest})==1:
                    m={**m,'currency_evidence_id':nearest[0][1]};currency=nearest[0][2]
        yield f,m,dict(name=item_name,brand=first(values,['品牌']),model=first(values,['规格型号']),
            manufacturer=first(values,['制造商名称','生产厂家']),quantity_raw=q,unit_price_raw=unit_price,
            total_price_raw=total,amount_unit=currency)

def reconcile_quotes(result,fragments):
    issues=[];groups=defaultdict(list)
    for f,m,row in native_rows(fragments):
        number=m.get('package_number');ps=[p for p in result.packages if number and package_number(p.key)==str(int(number))]
        p=ps[0] if len(ps)==1 else result.packages[0] if len(result.packages)==1 else None
        if p is None or p.status!='awarded' or result.notice_type!='award':continue
        # A matching published line total supplies explicit currency when a
        # quotation page omits its repeated currency heading.
        if not row['amount_unit']:
            for item in p.items:
                if normalized_text(item.name)!=normalized_text(row['name']):continue
                currency=item.amount_unit
                if currency and money_fen(item.total_price_raw,currency)==money_fen(row['total_price_raw'],currency):
                    row['amount_unit']=currency;break
        groups[(id(p),f.document_id)].append((p,f,row,m.get('currency_evidence_id')))
    for rows in groups.values():
        p=rows[0][0];totals=[money_fen(r['total_price_raw'],r['amount_unit']) for _,f,r,_ in rows]
        shared={money_fen(a.amount_raw,a.amount_unit) for a in p.awards if a.is_joint and a.amount_scope=='package'};shared.discard(None)
        independent=[money_fen(a.amount_raw,a.amount_unit) for a in p.awards if not(a.is_joint and a.amount_scope=='package')]
        target=sum(shared)+sum(v for v in independent if v is not None) if shared or any(v is not None for v in independent) else None
        exact_total=target is not None and all(t is not None for t in totals) and sum(totals)==target
        # A lower final award means the submitted quote may have been superseded.
        prices_safe=exact_total or target is None or all(t is None for t in totals)
        if not prices_safe:issues.append('QUOTATION_TOTAL_NEEDS_REVIEW')
        used=set()
        for _,f,data,currency_evidence in rows:
            candidates=[(i,x) for i,x in enumerate(p.items) if i not in used and normalized_text(x.name)==normalized_text(data['name'])]
            if candidates:
                i,item=max(candidates,key=lambda v:(int(bool(data['model']) and normalized_text(v[1].model)==normalized_text(data['model'])),
                    int(money_fen(v[1].total_price_raw,v[1].amount_unit)==money_fen(data['total_price_raw'],data['amount_unit']))));used.add(i)
            elif exact_total:
                item=ItemData(name=data['name'],evidence_ids=[f.id]);p.items.append(item);used.add(len(p.items)-1);issues.append('QUOTATION_ROW_RECOVERED')
            else:continue
            for field,value in data.items():
                if field=='name' or value is None:continue
                if field in {'unit_price_raw','total_price_raw'}:
                    if not prices_safe or not data['amount_unit']:continue
                    if '元' not in value:value+=data['amount_unit']
                if field in {'brand','model','manufacturer'} and re.search(r'详见|未公示|未提供',value):continue
                # Only a quote whose complete sum equals the final award may
                # supersede an earlier price. Names/models remain source-stable.
                current=getattr(item,field)
                numeric_invalid=field in {'unit_price_raw','total_price_raw'} and money_fen(current,item.amount_unit) is None
                if not current or numeric_invalid or (exact_total and field in {'unit_price_raw','total_price_raw','manufacturer'}):
                    setattr(item,field,value);issues.append('QUOTATION_FIELD_RECOVERED')
            item.evidence_ids=sorted(set(item.evidence_ids+[f.id]+([currency_evidence] if currency_evidence else [])))
            if exact_total and item.record_type=='unit_price' and p.pricing_basis=='total':
                item.record_type='actual_award';issues.append('FINAL_QUOTATION_ITEM_CLASSIFICATION_RECOVERED')
        if exact_total and len(rows)>1:
            actual_names={normalized_text(r['name']) for _,f,r,_ in rows}
            for item in p.items:
                is_aggregate=normalized_text(item.name) in {normalized_text(p.name),normalized_text(result.project_name)}
                if is_aggregate and normalized_text(item.name) not in actual_names:
                    item.record_type='summary';issues.append('AGGREGATE_ITEM_SEPARATED')
    return sorted(set(issues))
