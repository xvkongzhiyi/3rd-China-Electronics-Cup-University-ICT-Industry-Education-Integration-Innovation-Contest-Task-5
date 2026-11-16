from app.models import DocumentFragment
from app.extraction.contracts import Extraction,PackageData,ItemData
from app.extraction.validator import validate_extraction

def test_next_fragment_number_does_not_change_a_disclosed_price():
 fs=[DocumentFragment(id=1,document_id=1,text='项目甲 商品甲 数量1套 单价258000.000000'),
     DocumentFragment(id=2,document_id=2,text='1.（标的名称）商品甲，生产厂家说明')]
 r=Extraction(project_name='项目甲',packages=[PackageData(key='1',evidence_ids=[1],items=[ItemData(name='商品甲',quantity_raw='1套',unit_price_raw='258000.000000元',amount_unit='元',evidence_ids=[1,2])])])
 result,issues=validate_extraction(r,fs)
 assert result.packages[0].items[0].unit_price_raw=='258000.000000元'
 assert 'UNGROUNDED_UNIT_PRICE_RAW' not in issues
