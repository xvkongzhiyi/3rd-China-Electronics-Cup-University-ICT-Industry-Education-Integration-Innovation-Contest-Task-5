from app.core.config import Settings
from app.extraction.llm_client import LLMClient
from app.models import DocumentFragment
from app.extraction.contracts import Extraction,PackageData,BidData
from app.extraction.contracts import AwardData
from pydantic import ValidationError
import pytest

def test_empty_supplier_is_repaired_before_it_can_fail_database_constraints():
 with pytest.raises(ValidationError):AwardData(supplier='  ')

def test_request_local_ids_are_mapped_back_on_fresh_and_cached_results(tmp_path,monkeypatch):
 s=Settings(cache_dir=tmp_path,model_provider='codex_cli',model_name='gpt-5.6-luna',model_version='alias',model_parameter_scale='undisclosed',model_base_url='codex://cli')
 c=LLMClient(s);calls=[]
 def generate(prompt):
  calls.append(prompt);assert '[F1;' in prompt and '[F900001;' not in prompt
  return Extraction(project_name='项目甲',packages=[PackageData(key='1',evidence_ids=[1],bids=[BidData(name='公司甲',evidence_ids=[1])])]).model_dump_json(),{}
 monkeypatch.setattr(c,'_codex',generate)
 fs=[DocumentFragment(id=900001,document_id=31,text='项目甲 公司甲')]
 for _ in range(2):
  result,metrics=c.extract('[F900001;D1;page=None] 项目甲 公司甲',1,fs)
  assert result.packages[0].evidence_ids==[900001] and result.packages[0].bids[0].evidence_ids==[900001]
 assert len(calls)==1 and metrics['cache_hit']

def test_cache_recomputes_source_recovered_ids_after_unshown_evidence_changes(tmp_path,monkeypatch):
 s=Settings(cache_dir=tmp_path,model_provider='codex_cli',model_name='gpt-5.6-luna',model_version='alias',model_parameter_scale='undisclosed',model_base_url='codex://cli')
 c=LLMClient(s);calls=[]
 def generate(prompt):
  calls.append(prompt)
  return Extraction(project_name='项目甲',packages=[PackageData(key='1',evidence_ids=[1])]).model_dump_json(),{}
 def validate(result,fragments):
  assert result.packages[0].evidence_ids==[1], 'Cache must replay raw model IDs before deterministic recovery'
  supporting=next(f for f in fragments if f.text=='补充证据')
  result.packages[0].evidence_ids=[supporting.id]
  return result,[]
 monkeypatch.setattr(c,'_codex',generate)
 monkeypatch.setattr('app.extraction.llm_client.validate_extraction',validate)
 for extra,expected in [(False,900002),(True,900003)]:
  fs=[DocumentFragment(id=900001,document_id=31,text='项目甲')]
  if extra:fs.append(DocumentFragment(id=900002,document_id=31,text='其他未展示证据'))
  fs.append(DocumentFragment(id=expected,document_id=31,text='补充证据'))
  result,metrics=c.extract('[F900001;D1;page=None] 项目甲',1,fs)
  assert result.packages[0].evidence_ids==[expected]
 assert len(calls)==1 and metrics['cache_hit']
