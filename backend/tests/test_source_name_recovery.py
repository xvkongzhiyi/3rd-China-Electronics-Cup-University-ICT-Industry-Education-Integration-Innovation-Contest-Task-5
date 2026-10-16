from app.parsers.html import parse_html
from app.models import DocumentFragment
from app.extraction.contracts import Extraction,PackageData,ItemData
from app.extraction.validator import validate_extraction

def test_invented_row_suffix_is_replaced_with_its_exact_cited_name():
 data='<p>项目甲</p><p>四、主要标的信息</p><table><tr><td>采购标的</td><td>品牌</td><td>规格型号</td></tr><tr><td>监测设备</td><td>品牌甲</td><td>型号甲</td></tr></table>'
 fs=[DocumentFragment(id=i+1,document_id=1,**f.__dict__) for i,f in enumerate(parse_html(data.encode()).fragments)]
 row=next(f for f in fs if f.row_no==1)
 r=Extraction(project_name='项目甲',packages=[PackageData(key='1',evidence_ids=[row.id],items=[ItemData(name='监测设备02',evidence_ids=[row.id])])])
 r,issues=validate_extraction(r,fs)
 assert [x.name for x in r.packages[0].items]==['监测设备']
 assert 'RESULT_TABLE_LITERAL_NAME_RECOVERED' in issues
