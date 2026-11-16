import io,json
from pathlib import Path
import pytest
from app.core.config import Settings
from app.extraction.contracts import Extraction,PackageData,AwardData,ItemData
from app.extraction.validator import validate_extraction
from app.models import DocumentFragment,SourceDocument
from app.parsers.docx import parse_docx
from app.parsers.pdf import parse_pdf

def test_word_embedded_scan_is_not_lost(monkeypatch,tmp_path):
    from docx import Document
    from PIL import Image
    from app.parsers import image
    from app.parsers.base import Fragment,ParseResult
    drawing=io.BytesIO();Image.new('RGB',(1000,1400),'white').save(drawing,format='PNG');drawing.seek(0)
    doc=Document();doc.add_picture(drawing);data=io.BytesIO();doc.save(data)
    monkeypatch.setattr(image,'parse_image',lambda *a:ParseResult([Fragment('扫描商品 | 2套')],metrics={'ocr_pages':1,'ocr_api_calls':1,'ocr_inference_ms':12,'ocr_prepare_ms':3}))
    result=parse_docx(data.getvalue(),Settings(vision_enabled=True),tmp_path,'成交报价明细.docx')
    assert any('扫描商品' in f.text for f in result.fragments)
    assert result.metrics['ocr_pages']==1
    assert result.metrics['ocr_api_calls']==1
    assert result.metrics['ocr_inference_ms']==12
    assert result.metrics['ocr_prepare_ms']==3
    assert any('VISUAL_PAGE:' in f.text for f in result.fragments)

def test_uncalculable_price_is_recovered_from_exact_source_row():
    from app.parsers.html import parse_html
    text='<p>项目甲 采购单位甲</p><p>四、主要标的信息</p><table><tr><td>名称</td><td>品牌</td><td>数量</td><td>单价(元)</td><td>总价(元)</td></tr><tr><td>设备甲</td><td>品牌甲</td><td>1套</td><td>100</td><td>100</td></tr></table>'
    fs=[DocumentFragment(id=i+1,document_id=1,**f.__dict__) for i,f in enumerate(parse_html(text.encode()).fragments)]
    result=Extraction(project_name='项目甲',packages=[PackageData(key='1',evidence_ids=[1],items=[ItemData(name='设备甲',unit_price_raw='100/1套',amount_unit='元',evidence_ids=[1])])])
    result,_=validate_extraction(result,fs)
    assert result.packages[0].items[0].unit_price_raw=='100元'

def test_native_quote_recovery_preserves_currency_and_package():
    fs=[DocumentFragment(id=1,document_id=1,text='项目甲 公司甲 商品甲'),
      DocumentFragment(id=2,document_id=2,text='商品甲 | 2套 | 50 | 100',bbox_json=json.dumps({'native_table':True,'header':False,'source_name':'合同包1报价明细.pdf','package_number':'1','currency':'万元','headers':['货物名称','数量','单价','总价'],'cells':['商品甲','2套','50','100']}))]
    result=Extraction(project_name='项目甲',packages=[PackageData(key='1',evidence_ids=[1],awards=[AwardData(supplier='公司甲',amount_raw='100万元',evidence_ids=[1])],items=[ItemData(name='商品甲',evidence_ids=[1])])])
    result,_=validate_extraction(result,fs)
    item=result.packages[0].items[0]
    assert item.amount_unit=='万元' and item.total_price_raw=='100万元'

def test_earlier_quote_does_not_replace_final_award_price():
    from app.extraction.quote_reconciler import reconcile_quotes
    f=DocumentFragment(id=2,document_id=2,text='商品甲 | 110',bbox_json=json.dumps({'native_table':True,'header':False,'source_name':'报价明细.pdf','currency':'元','headers':['货物名称','总价'],'cells':['商品甲','110']}))
    r=Extraction(project_name='项目甲',packages=[PackageData(key='1',evidence_ids=[2],awards=[AwardData(supplier='公司',amount_raw='100元')],items=[ItemData(name='商品甲',total_price_raw='100元')])])
    issues=reconcile_quotes(r,[f]);assert r.packages[0].items[0].total_price_raw=='100元'
    assert 'QUOTATION_TOTAL_NEEDS_REVIEW' in issues
