"""Conservative source-table path; uncertain cases still use the configured LLM."""
import re,time
from .contracts import Extraction,PackageData,AwardData,BidData
from .normalizer import normalized_text,money_fen,quantity
from .table_reconciler import primary_rows,first,mapped_package,package_number,package_in_context
from .validator import validate_extraction,EvidenceError

def try_structured(fragments,documents):
    start=time.perf_counter();rows=primary_rows(fragments)
    if not rows:return None
    name=buyer=None
    for f,m in rows:
        cells=m['cells']
        if len(cells)>=2:
            if cells[0]=='采购项目名称':name=cells[1]
            if cells[0]=='采购单位' and cells[1]:buyer=cells[1]
    if not name or not buyer:return None
    if re.search(r'框架协议|入围|废标|终止|流标',name):return None
    result=Extraction(project_name=name,purchaser=buyer);packages={};award_rows=[];bid_rows=[]
    for f,m in rows:
        if f.row_no==m['header_row']:continue
        values={normalized_text(h):v for h,v in zip(m['headers'],m['cells'])}
        vendor=first(values,['供应商名称','中标供应商名称'])
        award=first(values,['中标(成交)金额','中标金额','成交金额'])
        if vendor and award:
            if re.search(r'联合体|入围|框架',vendor):return None
            number=package_in_context(m.get('context',[]))
            award_rows.append((f,m,vendor,award,number))
        elif any(h in values for h in ['资格性审查','符合性审查','评审结果','综合得分']):bid_rows.append((f,m,values))
    if not award_rows:return None
    if len(award_rows)>1 and any(r[-1] is None for r in award_rows):return None
    for f,m,vendor,raw,number in award_rows:
        key=number or '未分包'
        if key in packages:return None
        header=''.join(m['headers']);currency='亿元' if '亿元' in header else '万元' if '万元' in header else '元' if '元' in header or '元' in raw else None
        if money_fen(raw,currency) is None and not re.search(r'折扣|下浮|费率|单价|%',raw):return None
        p=PackageData(key=key,evidence_ids=[f.id],awards=[AwardData(supplier=vendor,amount_raw=raw,amount_unit=currency,evidence_ids=[f.id])])
        for line in reversed(m.get('context',[])):
            label=re.search(r'(?:采购包|合同包)\s*\d+[（(](.+)[）)]\s*[:：]?$',line)
            if label:p.name=label[1];break
        packages[key]=p;result.packages.append(p)
    for f,m,values in bid_rows:
        vendor=first(values,['供应商','供应商名称','投标单位','投标人'])
        if not vendor:return None
        p=mapped_package(result,m,m['cells'])
        if p is None:return None
        status=first(values,['资格性审查','评审结果'])
        p.bids.append(BidData(name=vendor,review_status=status,score=first(values,['综合得分','总得分']),evidence_ids=[f.id]))
    try:result,issues=validate_extraction(result,fragments)
    except (EvidenceError,ValueError):return None
    for p in result.packages:
        if not p.items:return None
        for item in p.items:
            if item.record_type in {'discount','unit_price','summary'}:continue
            # Do not call an aggregate project label a physical product.
            if item.brand and (normalized_text(item.name)==normalized_text(name) or normalized_text(item.name).startswith(normalized_text(name))):return None
            if item.category and not re.search(r'服务|工程',item.category) and (not item.brand or not item.model):return None
            if any(getattr(item,f) is None for f in ['quantity_raw','unit_price_raw','total_price_raw']):return None
            if quantity(item.quantity_raw)[0] is None or money_fen(item.unit_price_raw,item.amount_unit) is None or money_fen(item.total_price_raw,item.amount_unit) is None:return None
    # Result scans and unstructured quotation documents require visual/semantic review.
    if any(f.text.startswith('VISUAL_PAGE:') for f in fragments):return None
    if any(d.kind=='doc' and re.search(r'报价|明细|分项',d.filename) and not re.search(r'文件集|招标|磋商',d.filename) for d in documents):return None
    return result,{'model':'deterministic-source-tables','provider':'rules','reasoning_effort':None,'prompt_version':'source-v1',
        'duration_ms':round((time.perf_counter()-start)*1000),'cache_hit':False,'attempts':0,'competition_compliant':True,
        'validation_issues':issues,'coverage_basis':'complete directly disclosed source rows with calculable quantities and prices'}
