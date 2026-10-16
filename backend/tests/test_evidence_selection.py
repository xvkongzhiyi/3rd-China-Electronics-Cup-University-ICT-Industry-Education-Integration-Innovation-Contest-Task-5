from types import SimpleNamespace
import json
from app.services.evidence_selection import evidence_index,select_evidence

def test_source_data_row_is_selected_instead_of_earlier_table_header():
 fs=[SimpleNamespace(id=1,text='货物名称 | 品牌 | 数量',bbox_json=json.dumps({'html_table':True,'header_row':0}),row_no=0),SimpleNamespace(id=2,text='主机 | 品牌甲 | 2台',bbox_json=json.dumps({'html_table':True,'header_row':0}),row_no=1)]
 assert select_evidence('主机',[1,2],evidence_index(fs))==2

def test_selection_stays_within_cited_fragments_and_distinguishes_models():
 fs=[SimpleNamespace(id=i,text='主机 '+model,bbox_json=json.dumps({'native_table':True}),row_no=1) for i,model in [(1,'X1'),(2,'X2'),(3,'X3')]]
 index=evidence_index(fs)
 assert select_evidence('主机',[1,2],index,['X2'])==2
 assert select_evidence('主机',[1],index,['X3'])==1
