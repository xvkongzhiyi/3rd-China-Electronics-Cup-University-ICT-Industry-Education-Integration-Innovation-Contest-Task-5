import pytest
from app.extraction.contracts import Extraction,PackageData,BidData
from app.extraction.validator import validate_extraction,EvidenceError
from app.models import DocumentFragment

def test_recover_real_literal_name_fragment_without_changing_relation():
 fs=[DocumentFragment(id=1,document_id=1,text='项目甲 审查通过'),DocumentFragment(id=2,document_id=1,page_no=1,text='供应商甲有限公司')]
 r=Extraction(project_name='项目甲',packages=[PackageData(key='1',evidence_ids=[1],bids=[BidData(name='供应商甲有限公司',evidence_ids=[1])])])
 r,issues=validate_extraction(r,fs)
 assert r.packages[0].bids[0].evidence_ids==[1,2]
 assert 'LITERAL_NAME_CITATION_RECOVERED' in issues

def test_nonexistent_name_or_invented_ids_are_still_rejected():
 fs=[DocumentFragment(id=1,document_id=1,text='项目甲')]
 for name,ids in [('捏造供应商',[1]),('项目甲',[999])]:
  r=Extraction(project_name='项目甲',packages=[PackageData(key='1',evidence_ids=[1],bids=[BidData(name=name,evidence_ids=ids)])])
  with pytest.raises(EvidenceError):validate_extraction(r,fs)
