"""Recover directly disclosed result-table rows, never tender requirements.

Only source structure is used here. No evaluation IDs, names or reference files.
LLM interpretation remains necessary for non-tabular and attachment-only facts.
"""
import json
import re
from decimal import Decimal
from collections import defaultdict

from .contracts import ItemData,AwardData
from .normalizer import normalized_text, quantity,money_fen


def table_metadata(fragment):
    try:
        value = json.loads(fragment.bbox_json or '{}')
        return value if isinstance(value, dict) and value.get('html_table') else None
    except (TypeError, ValueError):
        return None


PACKAGE_TOKEN = r'(\d+|[A-Za-z]|[一二三四五六七八九十百零〇两]+)'

def canonical_package_token(value):
    if value.isdigit():return str(int(value))
    if re.fullmatch('[A-Za-z]',value):return value.upper()
    digits={c:i for i,c in enumerate('零一二三四五六七八九')};digits.update({'〇':0,'两':2})
    total=0;digit=0
    for c in value:
        if c in digits:digit=digits[c]
        elif c in {'十','百'}:total+=(digit or 1)*{'十':10,'百':100}[c];digit=0
        else:return None
    return str(total+digit)

def package_number(value):
    value = normalized_text(value)
    m = re.match(r'^(?:第|采购包|合同包|标包|标项|标段|分标|包)?'+PACKAGE_TOKEN+r'(?:包|标段|\b|[-:：(]|$)', value)
    return canonical_package_token(m[1]) if m else None

def package_in_context(context):
    for line in reversed(context):
        matches=list(re.finditer(r'(?:采购包|合同包|标包|标项|标段|分标|第)\s*'+PACKAGE_TOKEN+r'|'+PACKAGE_TOKEN+r'\s*(?:包|标段)',normalized_text(line)))
        if matches:
            tokens={canonical_package_token(m[1] or m[2]) for m in matches}
            if len(tokens)==1:return tokens.pop()
            return None
    return None


def primary_rows(fragments):
    rows = [(f, table_metadata(f)) for f in fragments]
    primary = min((f.document_id for f, m in rows if m), default=None)
    return [(f,m) for f,m in rows if m and f.document_id == primary]


def mapped_package(result, metadata, cells):
    headers = [normalized_text(h) for h in metadata['headers']]
    number = None
    if '品目号' in headers:
        number = package_number(cells[headers.index('品目号')])
    if number is None:
        number=package_in_context(metadata.get('context', []))
    if number is not None:
        candidates = [p for p in result.packages if package_number(p.key) == number]
        if len(candidates) == 1:
            return candidates[0]
        if len(result.packages) == 1 and number == '1':
            return result.packages[0]
        return None
    if len(result.packages) == 1:
        return result.packages[0]
    # Supplier labels may disambiguate multi-package tables with no numeric ID.
    candidates = [p for p in result.packages if any(normalized_text(a.supplier) in
        normalized_text(' '.join(metadata.get('context',[]))) for a in p.awards)]
    return candidates[0] if len(candidates) == 1 else None


def row_values(metadata):
    return {normalized_text(h): v.strip() for h,v in zip(metadata['headers'],metadata['cells']) if h}


def first(values, keys):
    for key in keys:
        for h,v in values.items():
            if h == key or h.startswith(key+'('):
                return v or None
    return None


def item_row(metadata):
    section = normalized_text(metadata.get('section',''))
    # Fail closed: generic goods tables in tenders/requirements are not awards.
    if not re.search(r'主要.*(?:标的信息|成交标的)',section):
        return None
    values = row_values(metadata)
    name = first(values,['报价明细内容','采购标的','货物名称','服务名称','工程名称','商品名称','名称'])
    if not name:
        return None
    # Header and empty/template rows cannot become actual products.
    if name in metadata['headers'] or not any(k in values for k in ('品牌','规格型号','规格要求','服务范围','施工范围')):
        return None
    return values, name


def split_joint_members(value):
    match=re.search(r'投标联合体[:：]\s*(.+)',value)
    if not match:return []
    depth=0;parts=[];current=''
    for char in match[1]:
        if char in '（([【':depth+=1
        elif char in '）)]】':depth=max(0,depth-1)
        if char in '、;；' and depth==0:
            if current.strip():parts.append(current.strip())
            current=''
        else:current+=char
    if current.strip():parts.append(current.strip())
    return list(dict.fromkeys(parts)) if 2<=len(parts)<=20 else []


def reconcile_joint_awards(result,rows):
    issues=[]
    for f,m in rows:
        if f.row_no==m['header_row']:continue
        values=row_values(m);vendor=first(values,['供应商名称','中标供应商名称'])
        amount=first(values,['中标(成交)金额','中标金额','成交金额'])
        members=split_joint_members(vendor or '')
        if not amount or not members or result.notice_type!='award':continue
        names={normalized_text(n) for n in members};joined=normalized_text('、'.join(members))
        def related(a):return normalized_text(a.supplier) in names or normalized_text(a.supplier)==joined
        package=mapped_package(result,m,m['cells'])
        if package is None:
            candidates=[p for p in result.packages if any(related(a) for a in p.awards)]
            package=candidates[0] if len(candidates)==1 else None
        if package is None or package.status!='awarded':continue
        anchors=[a for a in package.awards if related(a)]
        if not anchors:continue
        combined={a.supplier for a in anchors if normalized_text(a.supplier) not in names}
        template=anchors[0];currency='亿元' if '亿元' in ''.join(m['headers']) else '万元' if '万元' in ''.join(m['headers']) else '元' if '元' in ''.join(m['headers']) or '元' in amount else None
        raw=amount+(currency if currency and '元' not in amount else '')
        package.awards=[a for a in package.awards if a.supplier not in combined]
        package.bids=[b for b in package.bids if b.name not in combined]
        for member in members:
            existing=next((a for a in package.awards if normalized_text(a.supplier)==normalized_text(member)),None)
            if existing is None:
                existing=template.model_copy(deep=True,update={'supplier':member});package.awards.append(existing)
            existing.is_joint=True;existing.amount_scope='package';existing.evidence_ids=sorted(set(existing.evidence_ids+[f.id]))
            if money_fen(raw,currency) is not None:existing.amount_raw=raw;existing.amount_unit=currency
        issues.append('JOINT_AWARD_MEMBERS_SPLIT')
    return issues


def reconcile_primary_tables(result, fragments):
    """Add omitted source rows/fields and attach exact row-level evidence."""
    rows = primary_rows(fragments)
    if not rows:
        return []
    issues = reconcile_joint_awards(result,rows)
    all_source=normalized_text('\n'.join(f.text for f in fragments))
    primary_item_ids={f.id for f,m in rows if f.row_no!=m['header_row'] and item_row(m) is not None}
    headers = {(f.document_id,f.table_no): f for f,m in rows if f.row_no == m['header_row']}
    # Currency must be explicitly disclosed, including Qingdao's shared currency
    # heading where detail rows say only '明细报价'. Do not assume all prices yuan.
    currencies = []
    for f,m in rows:
        if re.search(r'中标.*金额.*[（(]元[）)]', f.text):
            currencies.append(f)
    used = defaultdict(set)
    for f,m in rows:
        if f.row_no == m['header_row']:
            continue
        data = item_row(m)
        if data is None:
            continue
        values, name = data
        package = mapped_package(result,m,m['cells'])
        if package is None or result.notice_type != 'award' or package.status != 'awarded':
            continue
        evidence = [f.id, headers[(f.document_id,f.table_no)].id]
        brand = first(values,['品牌']); model = first(values,['规格型号','规格要求'])
        if brand and re.search(r'详见|见附件|未披露|未公示',brand):brand=None
        if model and re.search(r'详见|见附件|未披露|未公示',model):model=None
        category = first(values,['品目名称','品目编号及品目名称'])
        qraw = first(values,['数量/单位','数量'])
        qunit = first(values,['计量单位','单位'])
        if qraw and qunit and quantity(qraw)[1] is None:
            qraw += qunit
        unit_price = first(values,['单价'])
        total_price = first(values,['总价','明细报价','金额'])
        currency = '亿元' if any('亿元' in h for h in values) else '万元' if any('万元' in h for h in values) else '元' if any('元' in h for h in values) else None
        if currency is None and currencies:
            currency = '元';evidence.append(currencies[0].id)
        if currency is None:
            unit_price = total_price = None
        else:
            # Explicit suffixes prevent mixing a model's 万元 with newly filled
            # source prices in 元 on the same item.
            if unit_price and '元' not in unit_price:unit_price+=currency
            if total_price and '元' not in total_price:total_price+=currency
        # A single disclosed unit has the same unit and line amount, without
        # inferring prices for multi-unit rows or completing price differences.
        if total_price and not unit_price and qraw and quantity(qraw)[0] is not None and Decimal(quantity(qraw)[0]) == 1:
            unit_price = total_price
        # A copied service scope is not another product. Correct only an exact
        # wrong-column copy tied to this very source row, never a fuzzy alias.
        wrong_columns={normalized_text(v) for h,v in values.items() if h in {'服务范围','服务要求','施工范围','服务标准'} and v}
        for existing in package.items:
            if f.id in existing.evidence_ids and normalized_text(existing.name) in wrong_columns:
                existing.name=name;issues.append('RESULT_TABLE_NAME_COLUMN_CORRECTED')
            elif (existing.name and f.id in existing.evidence_ids and sum(i in primary_item_ids for i in existing.evidence_ids)==1 and normalized_text(existing.name) not in all_source
                  and name not in m['headers']):
                # Correct a model-added suffix or paraphrase only when it cites
                # this exact published row. A real attachment name is retained.
                existing.name=name;issues.append('RESULT_TABLE_LITERAL_NAME_RECOVERED')
        choices = [(i,x) for i,x in enumerate(package.items) if i not in used[id(package)]
            and normalized_text(x.name)==normalized_text(name)
            and not (x.model and model and normalized_text(x.model)!=normalized_text(model))
            and not (x.brand and brand and normalized_text(x.brand)!=normalized_text(brand))]
        if choices:
            # Distinguish duplicate names by source model/price, not row position.
            i,item = max(choices,key=lambda v:sum(normalized_text(a)==normalized_text(b) for a,b in [(v[1].model,model),(v[1].brand,brand),(v[1].total_price_raw,total_price)] if a and b))
            used[id(package)].add(i)
            item.evidence_ids = sorted(set(item.evidence_ids + evidence))
        else:
            item = ItemData(name=name,evidence_ids=sorted(set(evidence)))
            package.items.append(item);used[id(package)].add(len(package.items)-1)
            issues.append('RESULT_TABLE_ROW_RECOVERED')
        # Restore only missing values; stronger final attachment evidence is kept.
        for field,value in [('category',category),('brand',brand),('model',model),('quantity_raw',qraw),
                            ('unit_price_raw',unit_price),('total_price_raw',total_price)]:
            current=getattr(item,field)
            invalid_number=bool(current) and ((field in {'unit_price_raw','total_price_raw'} and money_fen(current,item.amount_unit) is None)
                or (field=='quantity_raw' and quantity(current)[0] is None))
            if (not current or invalid_number) and value:
                setattr(item,field,value);issues.append('RESULT_TABLE_FIELD_RECOVERED')
        if category and item.category!=category:
            item.category=category;issues.append('RESULT_TABLE_CATEGORY_CORRECTED')
        if currency and (unit_price or total_price) and item.amount_unit is None:
            item.amount_unit = currency
        if qraw and quantity(qraw)[0] is not None and item.quantity_raw and quantity(item.quantity_raw)[0] is not None:
            if Decimal(quantity(qraw)[0])!=Decimal(quantity(item.quantity_raw)[0]):
                item.quantity_raw=qraw;issues.append('PUBLISHED_QUANTITY_CONFLICT_RESOLVED')
        if qraw and item.quantity_raw:
            q,unit=quantity(item.quantity_raw);sq,sunit=quantity(qraw)
            if q is not None and sq is not None and Decimal(q)==Decimal(sq) and unit is None and sunit:
                item.quantity_raw += sunit;issues.append('RESULT_TABLE_QUANTITY_UNIT_RECOVERED')

    # Classify the result's actual pricing basis, separately from winner status.
    # In particular, a real awarded discount contract still has a real supplier.
    for f,m in rows:
        if f.row_no == m['header_row']:
            continue
        values=row_values(m)
        supplier=first(values,['供应商名称','中标供应商名称'])
        amount=first(values,['中标(成交)金额','中标金额','成交金额','中标单价','成交单价'])
        if not supplier or not amount:
            continue
        amount_headers=[h for h,v in values.items() if v==amount]
        currency='亿元' if any('亿元' in h for h in amount_headers) else '万元' if any('万元' in h for h in amount_headers) else '元' if any('元' in h for h in amount_headers) else None
        disclosed_total=money_fen(amount,currency)
        basis='discount' if re.search(r'折扣|下浮|费率|%',amount) else 'unit_price' if '单价' in amount or any('单价' in h for h in amount_headers) or '单价' in values.get('执行标准','') or re.search(r'元\s*[/／]',amount) else 'total' if disclosed_total is not None and disclosed_total>0 else None
        if basis is None:continue
        package=mapped_package(result,m,m['cells'])
        if package is None:
            candidates=[p for p in result.packages if any(normalized_text(a.supplier)==normalized_text(supplier) for a in p.awards)]
            package=candidates[0] if len(candidates)==1 else None
        if package is None:
            continue
        if basis=='total':
            if result.notice_type!='award' or package.status!='awarded':continue
            package.pricing_basis='total'
            # Missing per-line prices do not turn a disclosed actual purchase
            # into an indicative unit-price contract. Require a literal name
            # in the primary result table; do not promote requirement sheets,
            # framework entries or attachment-only quotation schedules.
            for item in package.items:
                if item.record_type!='unit_price' or not item.name:continue
                matching=[rf for rf,rm in rows if rf.row_no!=rm['header_row'] and item_row(rm)
                    and mapped_package(result,rm,rm['cells']) is package
                    and normalized_text(item.name) in normalized_text(item_row(rm)[1])]
                if matching:
                    item.record_type='actual_award'
                    item.evidence_ids=sorted(set(item.evidence_ids+[f.id]+[rf.id for rf in matching]))
                    issues.append('DISCLOSED_ACTUAL_ITEM_CLASSIFICATION_RECOVERED')
            continue
        package.pricing_basis=basis
        for a in package.awards:
            a.amount_raw=None;a.amount_unit=None
        for item in package.items:
            item.record_type=basis
            # Keep quoted unit prices separately; no fake actual line total.
            if basis=='unit_price' and not item.unit_price_raw:item.unit_price_raw=item.total_price_raw
            item.total_price_raw=None
            if basis=='discount':item.unit_price_raw=None
        issues.append('NON_TOTAL_PRICING_'+basis.upper())
    return sorted(set(issues))
