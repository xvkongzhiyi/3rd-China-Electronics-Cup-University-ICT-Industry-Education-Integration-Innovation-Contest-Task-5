import json
from types import SimpleNamespace
from app.extraction.contracts import Extraction,PackageData,ItemData,AwardData
from app.extraction.quote_reconciler import reconcile_quotes
from app.extraction.normalizer import money_fen

def quote(fid,name,model,price,currency='元',header='响应报价'):
 return SimpleNamespace(id=fid,document_id=fid,page_no=1,text='',bbox_json=json.dumps(dict(native_table=True,header=False,
  headers=['货物名称','规格型号','单价','数量',header],cells=[name,model,str(price),'1',str(price)],currency=currency,source_name='报价表.pdf')))

def test_watermarked_model_does_not_add_duplicate_source_row():
 p=PackageData(key='1',items=[ItemData(name='系统',model='V2',total_price_raw='100元')],awards=[AwardData(supplier='甲',amount_raw='100元')])
 r=Extraction(project_name='测试',packages=[p]);reconcile_quotes(r,[quote(1,'系统','水印V2',100)])
 assert len(p.items)==1 and p.items[0].model=='V2'

def test_only_final_sum_matching_quote_supersedes_price():
 p=PackageData(key='1',items=[ItemData(name='系统',unit_price_raw='110元',total_price_raw='100元')],awards=[AwardData(supplier='甲',amount_raw='100元')])
 r=Extraction(project_name='测试',packages=[p]);reconcile_quotes(r,[quote(1,'系统','',110),quote(2,'系统','',100)])
 assert money_fen(p.items[0].unit_price_raw,p.items[0].amount_unit)==10000

def test_matching_primary_line_supplies_disclosed_currency():
 p=PackageData(key='1',items=[ItemData(name='施工',total_price_raw='100元',amount_unit='元')],awards=[AwardData(supplier='甲',amount_raw='100元')])
 r=Extraction(project_name='测试',packages=[p]);reconcile_quotes(r,[quote(1,'施工','',100,None)])
 assert money_fen(p.items[0].unit_price_raw,p.items[0].amount_unit)==10000

def test_final_source_manufacturer_corrects_a_polluted_earlier_reading():
 f=quote(1,'系统','V2',100)
 m=json.loads(f.bbox_json);m['headers'].append('制造商名称');m['cells'].append('厂商甲有限公司');f.bbox_json=json.dumps(m)
 p=PackageData(key='1',items=[ItemData(name='系统',manufacturer='厂 | 商甲有限公司')],awards=[AwardData(supplier='甲',amount_raw='100元')])
 r=Extraction(project_name='测试',packages=[p]);reconcile_quotes(r,[f])
 assert p.items[0].manufacturer=='厂商甲有限公司'

def test_continuation_quote_prices_use_cited_earlier_same_document_currency():
 f=quote(2,'施工','',100,None);f.document_id=10;f.page_no=2
 heading=SimpleNamespace(id=1,document_id=10,page_no=1,text='货币及单位：人民币/元',bbox_json=None)
 p=PackageData(key='1',items=[ItemData(name='施工')],awards=[AwardData(supplier='甲',amount_raw='100元')])
 r=Extraction(project_name='测试',packages=[p]);reconcile_quotes(r,[heading,f])
 assert money_fen(p.items[0].unit_price_raw,p.items[0].amount_unit)==10000
 assert set(p.items[0].evidence_ids)=={1,2}

def test_other_document_currency_does_not_supply_an_unknown_quote_unit():
 f=quote(2,'施工','',100,None);f.document_id=20;f.page_no=2
 heading=SimpleNamespace(id=1,document_id=10,page_no=1,text='人民币/万元',bbox_json=None)
 p=PackageData(key='1',items=[ItemData(name='施工')],awards=[AwardData(supplier='甲',amount_raw='100元')])
 reconcile_quotes(Extraction(project_name='测试',packages=[p]),[heading,f])
 assert p.items[0].unit_price_raw is None

def test_only_final_matching_quote_can_recover_actual_classification():
 p=PackageData(key='1',pricing_basis='total',items=[ItemData(name='系统',record_type='unit_price'),ItemData(name='备件',record_type='unit_price')],awards=[AwardData(supplier='甲',amount_raw='100元')])
 reconcile_quotes(Extraction(project_name='测试',packages=[p]),[quote(1,'系统','',100),quote(2,'备件','',50)])
 assert [i.record_type for i in p.items]==['actual_award','unit_price']

def test_matching_quote_never_promotes_requirement_or_indicative_contract():
 for basis,record_type in [('total','requirement'),('unit_price','unit_price')]:
  p=PackageData(key='1',pricing_basis=basis,items=[ItemData(name='系统',record_type=record_type)],awards=[AwardData(supplier='甲',amount_raw='100元')])
  reconcile_quotes(Extraction(project_name='测试',packages=[p]),[quote(1,'系统','',100)])
  assert p.items[0].record_type==record_type
