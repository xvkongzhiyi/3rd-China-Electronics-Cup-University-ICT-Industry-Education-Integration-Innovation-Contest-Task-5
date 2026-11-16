import json
from app.parsers.html import parse_html
from app.models import DocumentFragment
from app.extraction.contracts import Extraction
from app.extraction.validator import validate_extraction
from app.extraction.normalizer import quantity,money_fen
from app.extraction.table_reconciler import reconcile_primary_tables


def fragments(body):
    html='<html><p>项目甲 采购单位甲</p>'+body+'</html>'
    return [DocumentFragment(id=i+1,document_id=1,**f.__dict__) for i,f in enumerate(parse_html(html.encode()).fragments)]


def result(packages=None):
    return Extraction(project_name='项目甲',purchaser='采购单位甲',packages=packages or [dict(key='1',evidence_ids=[1])])


GOODS='<table><tr><td>品目号</td><td>品目名称</td><td>采购标的</td><td>报价明细内容</td><td>品牌</td><td>规格型号</td><td>数量</td><td>单位</td><td>单价(元)</td><td>总价(元)</td></tr><tr><td>1-1-1</td><td>信息设备</td><td>项目甲</td><td>主机</td><td>品牌甲</td><td>X1</td><td>2</td><td>台</td><td>100.25</td><td>200.50</td></tr><tr><td>1-1-2</td><td>信息设备</td><td>项目甲</td><td>屏幕</td><td>品牌乙</td><td>S1</td><td>1</td><td>台</td><td>50</td><td>50</td></tr></table>'


def test_leaf_table_recovery_rejects_layout_duplication_and_missing_rows():
    fs=fragments('<table><tr><td><p>四、主要标的信息</p>'+GOODS+'</td></tr></table>')
    assert len([f for f in fs if f.table_no is not None])==3
    r=result([dict(key='采购包1',evidence_ids=[1],items=[dict(name='主机',quantity_raw='2',evidence_ids=[1])])])
    r,issues=validate_extraction(r,fs)
    assert [x.name for x in r.packages[0].items]==['主机','屏幕']
    assert r.packages[0].items[0].quantity_raw=='2台'
    assert money_fen(r.packages[0].items[1].total_price_raw,r.packages[0].items[1].amount_unit)==5000
    assert 'RESULT_TABLE_ROW_RECOVERED' in issues
    before=r.model_dump();validate_extraction(r,fs);assert r.model_dump()==before


def test_requirement_tables_never_fill_actual_award():
    fs=fragments('<p>四、采购需求</p>'+GOODS)
    r=result();reconcile_primary_tables(r,fs)
    assert not r.packages[0].items


def test_unknown_package_mapping_is_not_assigned_by_row_order():
    fs=fragments('<p>四、主要标的信息</p>'+GOODS.replace('1-1-','3-1-'))
    r=result([dict(key='1',evidence_ids=[1]),dict(key='2',evidence_ids=[1])]);reconcile_primary_tables(r,fs)
    assert all(not p.items for p in r.packages)


def test_duplicate_names_keep_separate_models_and_final_attachment_price():
    fs=fragments('<p>四、主要标的信息</p>'+GOODS.replace('屏幕','主机'))
    r=result([dict(key='1',evidence_ids=[1],items=[dict(name='主机',model='S1',total_price_raw='49',amount_unit='元',evidence_ids=[1])])])
    reconcile_primary_tables(r,fs)
    assert len(r.packages[0].items)==2
    assert {x.model for x in r.packages[0].items}=={'X1','S1'}
    assert next(x for x in r.packages[0].items if x.model=='S1').total_price_raw=='49'


def test_discount_preserves_winner_but_never_actual_amount():
    fs=fragments('<p>三、采购结果</p><p>合同包1</p><table><tr><td>供应商名称</td><td>中标（成交）金额</td></tr><tr><td>公司甲</td><td>折扣率：95%</td></tr></table>')
    r=result([dict(key='1',evidence_ids=[1],awards=[dict(supplier='公司甲',amount_raw='3660000',amount_unit='元',evidence_ids=[1])],items=[dict(name='维护',unit_price_raw='3660000',total_price_raw='3660000',evidence_ids=[1])])])
    reconcile_primary_tables(r,fs)
    p=r.packages[0]
    assert p.pricing_basis=='discount' and p.awards[0].supplier=='公司甲'
    assert p.awards[0].amount_raw is None and p.items[0].total_price_raw is None
    assert p.items[0].unit_price_raw is None and p.items[0].record_type=='discount'


def test_unit_price_results_keep_unit_quote_out_of_actual_awards():
    fs=fragments('<p>三、采购结果</p><p>采购包2</p><table><tr><td>供应商名称</td><td>中标（成交）金额</td><td>执行标准</td></tr><tr><td>公司乙</td><td>单价：13000元</td><td>单价：12985元</td></tr></table>')
    r=result([dict(key='1',evidence_ids=[1]),dict(key='2',evidence_ids=[1],awards=[dict(supplier='公司乙',amount_raw='13000',amount_unit='元',evidence_ids=[1])],items=[dict(name='终端',unit_price_raw='12985',total_price_raw='12985',evidence_ids=[1])])])
    reconcile_primary_tables(r,fs);p=r.packages[1]
    assert p.pricing_basis=='unit_price' and p.awards[0].amount_raw is None
    assert p.items[0].unit_price_raw=='12985' and p.items[0].record_type=='unit_price'
    assert p.items[0].total_price_raw is None


def test_thousands_separators_and_bad_grouping():
    assert quantity('1,200.0000(条)')==('1200.0000','条')
    assert quantity('2，000米')==('2000','米')
    assert quantity('12,34米')==(None,None)


def test_service_scope_is_not_a_duplicate_item_name():
    body='<p>四、主要标的信息</p><table><tr><td>品目号</td><td>品目名称</td><td>采购标的</td><td>服务范围</td><td>金额(元)</td></tr><tr><td>1-1</td><td>软件服务</td><td>课程建设</td><td>建设课程并配套服务</td><td>500</td></tr></table>'
    fs=fragments(body);row=next(f for f in fs if '1-1' in f.text)
    r=result([dict(key='1',evidence_ids=[1],items=[dict(name='建设课程并配套服务',category='错误品目',quantity_raw='1项',unit_price_raw='500',total_price_raw='500',amount_unit='元',evidence_ids=[row.id])])])
    validate_extraction(r,fs)
    assert len(r.packages[0].items)==1
    assert r.packages[0].items[0].name=='课程建设'
    assert r.packages[0].items[0].category=='软件服务'


def test_unnamed_result_does_not_manufacture_a_named_actual_item():
    r=result([dict(key='1',evidence_ids=[1],items=[dict(name=None,total_price_raw='50',evidence_ids=[1])])])
    _,issues=validate_extraction(r,fragments(''))
    assert not r.packages[0].items and 'UNNAMED_ITEM_WITHHELD' in issues


def test_mixed_currency_units_do_not_change_source_amount():
    fs=fragments('<p>四、主要标的信息</p>'+GOODS)
    r=result([dict(key='1',evidence_ids=[1],items=[dict(name='主机',unit_price_raw='0.010025万元',amount_unit='万元',evidence_ids=[1])])])
    reconcile_primary_tables(r,fs);item=r.packages[0].items[0]
    assert money_fen(item.total_price_raw,item.amount_unit)==20050

def test_letter_packages_with_identical_service_names_and_unit_rates():
    body='<p>三、采购结果</p>'
    for key,vendor,price in [('A','公司甲','150'),('B','公司乙','131')]:
        body+=f'<p>{key}包:</p><table><tr><td>供应商名称</td><td>中标（成交）金额</td></tr><tr><td>{vendor}</td><td>{price}元/月/条</td></tr></table>'
    body+='<p>四、主要标的信息</p>'
    for key,vendor,price in [('A','公司甲','150'),('B','公司乙','131')]:
        body+=f'<p>{key}包(专线):</p><p>服务类（{vendor}）</p><table><tr><td>采购标的</td><td>服务范围</td><td>单位</td><td>金额(元)</td></tr><tr><td>专线服务</td><td>联网</td><td>月/条</td><td>{price}</td></tr></table>'
    r=result([dict(key='A包',evidence_ids=[1],awards=[dict(supplier='公司甲',amount_raw='150元/月/条',evidence_ids=[1])]),dict(key='B包',evidence_ids=[1],awards=[dict(supplier='公司乙',amount_raw='131元/月/条',evidence_ids=[1])])])
    reconcile_primary_tables(r,fragments(body))
    assert [len(p.items) for p in r.packages]==[1,1]
    assert [money_fen(p.items[0].unit_price_raw,p.items[0].amount_unit) for p in r.packages]==[15000,13100]
    assert all(p.pricing_basis=='unit_price' and p.items[0].total_price_raw is None and p.awards[0].amount_raw is None for p in r.packages)

def test_explicit_chinese_package_numbers_do_not_require_row_order():
    from app.extraction.table_reconciler import package_number,package_in_context
    assert package_number('合同包十二')=='12'
    assert package_number('第两包')=='2'
    assert package_in_context(['合同包一','合同包十二（服务）'])=='12'
    assert package_in_context(['A包和B包共同']) is None

def test_explicit_joint_award_members_are_distinct_entities_with_shared_amount():
    body='<p>三、采购结果</p><table><tr><td>供应商名称</td><td>中标（成交）金额(元)</td></tr><tr><td>牵头供应商：研究院甲（甲、乙站） 投标联合体：研究院甲（甲、乙站）、公司乙</td><td>100</td></tr></table>'
    fs=fragments(body);row=next(f for f in fs if '牵头供应商' in f.text)
    r=result([dict(key='1',evidence_ids=[row.id],awards=[dict(supplier='研究院甲（甲、乙站）、公司乙',amount_raw='100元',evidence_ids=[row.id])],bids=[dict(name='研究院甲（甲、乙站）、公司乙',evidence_ids=[row.id])])])
    validate_extraction(r,fs);p=r.packages[0]
    assert {a.supplier for a in p.awards}=={'研究院甲（甲、乙站）','公司乙'}
    assert all(a.is_joint and a.amount_scope=='package' and money_fen(a.amount_raw,a.amount_unit)==10000 for a in p.awards)
    assert not p.bids
    before=r.model_dump();validate_extraction(r,fs);assert r.model_dump()==before

def test_supplier_punctuation_alone_does_not_imply_a_joint_award():
    from app.extraction.table_reconciler import split_joint_members
    assert split_joint_members('公司甲、公司乙')==[]


def test_final_total_recovers_disclosed_goods_without_inventing_line_prices():
    body='<p>三、采购结果</p><table><tr><td>供应商名称</td><td>中标（成交）金额(元)</td></tr><tr><td>公司甲</td><td>250.50</td></tr></table><p>四、主要标的信息</p>'+GOODS
    fs=fragments(body)
    r=result([dict(key='1',evidence_ids=[1],awards=[dict(supplier='公司甲',amount_raw='250.50元',evidence_ids=[1])],items=[
        dict(name='主机',record_type='unit_price',evidence_ids=[1]),
        dict(name='屏幕',record_type='unit_price',evidence_ids=[1]),
        dict(name='备件目录',record_type='unit_price',evidence_ids=[1]),
        dict(name='招标需求',record_type='requirement',evidence_ids=[1])])])
    issues=reconcile_primary_tables(r,fs);p=r.packages[0]
    assert p.pricing_basis=='total'
    assert [i.record_type for i in p.items]==['actual_award','actual_award','unit_price','requirement']
    assert 'DISCLOSED_ACTUAL_ITEM_CLASSIFICATION_RECOVERED' in issues
    assert p.items[2].unit_price_raw is None and p.items[2].total_price_raw is None
    before=r.model_dump();reconcile_primary_tables(r,fs);assert r.model_dump()==before


def test_compound_primary_goods_names_allow_literal_components_with_unknown_prices():
    body='<p>三、采购结果</p><table><tr><td>供应商名称</td><td>中标（成交）金额(万元)</td></tr><tr><td>公司甲</td><td>12.50</td></tr></table><p>四、主要标的信息</p><table><tr><td>货物名称</td><td>品牌</td><td>规格型号</td></tr><tr><td>▲主机、屏幕、键盘等</td><td>品牌甲</td><td>X1等</td></tr></table>'
    fs=fragments(body)
    r=result([dict(key='1',evidence_ids=[1],items=[dict(name='主机',record_type='unit_price',evidence_ids=[1])])])
    reconcile_primary_tables(r,fs);item=r.packages[0].items[0]
    assert item.record_type=='actual_award'
    assert item.quantity_raw is None and item.unit_price_raw is None and item.total_price_raw is None


def test_unit_price_header_is_not_a_final_total():
    body='<p>三、采购结果</p><table><tr><td>供应商名称</td><td>成交单价(元)</td></tr><tr><td>公司甲</td><td>100</td></tr></table><p>四、主要标的信息</p>'+GOODS
    r=result();reconcile_primary_tables(r,fragments(body))
    assert r.packages[0].pricing_basis=='unit_price'
    assert all(i.record_type=='unit_price' and i.total_price_raw is None for i in r.packages[0].items)
