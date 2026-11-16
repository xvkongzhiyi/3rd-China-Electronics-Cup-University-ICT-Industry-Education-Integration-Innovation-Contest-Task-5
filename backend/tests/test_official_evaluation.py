import io
from copy import deepcopy
import pytest
from openpyxl import Workbook
from app.evaluation.official import (BLUE,POINTS,compare_scenarios,compare_workbooks,pipeline_timing,
                                     protocol_report,render_timing,weighted_accuracy,workbook_format)
from app.services.export_xlsx import HEADERS


def book(rows=None):
    from openpyxl.styles import PatternFill
    w=Workbook();w.remove(w.active)
    for name,headers in HEADERS.items():
        s=w.create_sheet(name);s.append(headers)
        for i in BLUE[name]:s.cell(1,i+1).fill=PatternFill('solid',fgColor='1F4E79')
        for row in (rows or {}).get(name,[]):s.append(row)
    b=io.BytesIO();w.save(b);return b.getvalue()


def test_official_clock_includes_queue_and_uses_batch_wall_time():
    job={'import_completed_at':'2026-10-15T00:00:00Z','started_at':'2026-10-15T00:00:20Z',
         'finished_at':'2026-10-15T00:01:40Z','total':5,'processed':5,'failed':0}
    result=pipeline_timing(job)
    assert result['elapsed_seconds']==100 and result['seconds_per_announcement']==20
    assert pipeline_timing({'started_at':job['started_at']})['seconds_per_announcement'] is None


def test_no_gold_or_rank_never_fabricates_accuracy_or_score():
    report=protocol_report({}, {'models':[['gpt-5.6-luna','xhigh','alias']]},book())
    assert report['official_points'] is None and report['extraction_accuracy']['weighted_value'] is None
    assert report['business_scenarios']['reference_match_points'] is None
    assert report['query_efficiency']['mean_seconds'] is None
    assert report['deepseek_performance_estimate'] is False
    assert all(sum(v.values())==100 for v in POINTS.values())
    assert weighted_accuracy({'accuracy':.9,'precision':.8,'recall':.7})==.81
    with pytest.raises(ValueError):weighted_accuracy({'accuracy':float('nan'),'precision':1,'recall':1})


def test_scenario_mismatch_fails_entire_scenario_and_missing_is_unscored():
    cases=[{'case_id':'a','scenario':'S1','expected_data':[{'organization_name':'公司A','amount_fen':100}]},
           {'case_id':'b','scenario':'S1','expected_data':[]}]
    result=compare_scenarios(cases,{'a':[{'organization_id':123,'organization_name':'公司A','amount_fen':100}],'b':[1]})
    assert result['scenarios']['S1'] is False and result['scenarios']['S2'] is None
    assert result['reference_match_points'] is None


def test_renderer_clock_rejects_http_only_and_averages_five_scenarios():
    with pytest.raises(ValueError):render_timing([{'source':'backend-http'}])
    traces=[{'source':'browser-performance','scenario':f'S{i}','request_started_ms':100,'render_completed_ms':900} for i in range(1,6)]
    assert render_timing(traces)['published_threshold_points']['final_group']==10
    assert render_timing(traces[:-1])['mean_seconds'] is None


def test_exact_blue_row_diagnostic_ignores_order_grey_fields_but_keeps_duplicates_names_and_money():
    a=[1,'https://a','uuid','包1','项目（一期）','采购人','公司A',1.23]
    b=[2,None,'uuid','包2','项目（一期）','采购人','公司B',2.34]
    gold=book({'总表':[a,b]})
    altered=deepcopy(a);altered[0]=99;altered[1]=None
    prediction=book({'总表':[b,altered]})
    report=compare_workbooks(gold,prediction)
    assert report['sheets']['总表']['matched_blue_rows']==2
    altered[4]='项目一期'
    bad=compare_workbooks(gold,book({'总表':[b,altered,b]}))['sheets']['总表']
    assert bad['matched_blue_rows']==1 and bad['missing_blue_rows']==1 and bad['extra_or_changed_blue_rows']==2
    assert report['official_accuracy_score'] is None


def test_formula_input_cannot_pass_output_contract():
    assert not workbook_format(book({'总表':[[1,None,'uuid','包1','=NOW()']]}))['passed']


def test_benchmark_subset_matches_exact_uuid_not_a_prefix(tmp_path):
    import zipfile
    from tools.run_benchmark import subset
    source=tmp_path/'all.zip';target=tmp_path/'selected.zip'
    with zipfile.ZipFile(source,'w') as z:
        z.writestr('nested/t20260101_1.html','one');z.writestr('t20260101_10.html','ten')
    assert subset(source,target,['t20260101_1'])==1
    with zipfile.ZipFile(target) as z:assert z.namelist()==['t20260101_1.html']


def test_evidence_repair_reports_all_bad_rows_without_relaxing_validation():
    from app.extraction.contracts import Extraction
    from app.extraction.validator import EvidenceError,validate_extraction
    from app.models import DocumentFragment
    result=Extraction.model_validate({'project_name':'真实项目','packages':[{'key':'未分包','evidence_ids':[1],
        'items':[{'name':'错误条目甲','evidence_ids':[1]},{'name':'错误条目乙','evidence_ids':[1]}]}]})
    with pytest.raises(EvidenceError) as error:
        validate_extraction(result,[DocumentFragment(id=1,document_id=1,text='真实项目，原始产品')])
    assert '错误条目甲' in str(error.value) and '错误条目乙' in str(error.value)


def test_deepseek_json_object_schema_and_thinking_are_explicit(monkeypatch):
    import httpx,json
    from app.core.config import Settings
    from app.extraction.llm_client import LLMClient
    from app.extraction import llm_client
    original=httpx.Client;seen=[]
    def handle(request):
        payload=json.loads(request.content);seen.append(payload)
        return httpx.Response(200,json={'model':'gateway-reported-alias','choices':[{'message':{'content':'{}'}}]})
    monkeypatch.setattr(llm_client.httpx,'Client',lambda **kw:original(transport=httpx.MockTransport(handle),**kw))
    settings=Settings(model_name='deepseek-v4-flash',model_response_format='json_object',model_thinking_enabled=True,
                      model_reasoning_effort='high',model_base_url='https://gateway.invalid/v1')
    output,usage=LLMClient(settings)._http('source')
    assert seen[0]['response_format']=={'type':'json_object'} and seen[0]['thinking']=={'type':'enabled'}
    assert 'properties' in seen[0]['messages'][0]['content'] and 'temperature' not in seen[0]
    assert usage['provider_reported_model']=='gateway-reported-alias'


def test_model_alias_does_not_prove_compliance_and_proxy_stays_gpt():
    from app.core.config import Settings
    assert not Settings(model_name='deepseek-v4-flash').competition_model_compliant
    assert Settings(model_name='deepseek-v4-flash',model_compliance_verified=True).competition_model_compliant
    assert not Settings(model_name='gpt-5.6-luna',model_compliance_verified=True,
                        model_evaluation_proxy_for='deepseek-v4-flash').competition_model_compliant


@pytest.mark.parametrize('legacy',[True,False])
def test_alembic_fresh_and_legacy_keep_data_and_add_official_clock(tmp_path,legacy):
    import os,sqlite3,subprocess,sys
    from pathlib import Path
    path=tmp_path/'migration.db'
    if legacy:
        with sqlite3.connect(path) as c:
            c.execute('create table alembic_version (version_num varchar(32) primary key)')
            c.execute("insert into alembic_version values ('0001')")
            c.execute('create table ingestion_job (id integer primary key)')
            c.execute('insert into ingestion_job values (123)')
            c.execute('create table line_item (id integer primary key,raw_name text)')
            c.execute("insert into line_item values (456,'保留原始标的')")
    env=os.environ.copy();env['DATABASE_URL']='sqlite:///'+str(path)
    root=Path(__file__).resolve().parents[1]
    subprocess.run([sys.executable,'-m','alembic','upgrade','head'],cwd=root,env=env,check=True,capture_output=True)
    with sqlite3.connect(path) as c:
        assert c.execute('select version_num from alembic_version').fetchone()[0]=='0004'
        if not legacy: assert 'is_hidden' in {r[1] for r in c.execute('pragma table_info(dataset_batch)')}
        assert {'unit_price_raw','price_amount_unit'}<={r[1] for r in c.execute('pragma table_info(line_item)')}
        if legacy:assert c.execute('select raw_name from line_item where id=456').fetchone()[0]=='保留原始标的'
        assert 'import_completed_at' in [r[1] for r in c.execute('pragma table_info(ingestion_job)')]
        if legacy:assert c.execute('select id,import_completed_at from ingestion_job').fetchone()==(123,None)


def test_programmatic_migration_override_never_changes_live_source_database(tmp_path,monkeypatch):
    import sqlite3
    from pathlib import Path
    from alembic.config import Config
    from alembic import command
    live=tmp_path/'live.db';candidate=tmp_path/'candidate.db'
    with sqlite3.connect(live) as db:db.execute('create table untouched (id integer)');db.execute('insert into untouched values (7)')
    monkeypatch.setenv('DATABASE_URL','sqlite:///'+str(live))
    root=Path(__file__).resolve().parents[1];cfg=Config(str(root/'alembic.ini'));cfg.set_main_option('script_location',str(root/'alembic'))
    cfg.attributes['database_url_override']='sqlite:///'+str(candidate);command.upgrade(cfg,'head')
    with sqlite3.connect(candidate) as db:assert 'unit_price_raw' in {r[1] for r in db.execute('pragma table_info(line_item)')}
    with sqlite3.connect(live) as db:
        assert db.execute('select id from untouched').fetchone()==(7,)
        assert db.execute("select name from sqlite_master where name='alembic_version'").fetchone() is None
