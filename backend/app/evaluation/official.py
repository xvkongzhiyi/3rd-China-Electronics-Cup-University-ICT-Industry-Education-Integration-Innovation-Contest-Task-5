import io
import json
import math
from collections import Counter
from datetime import datetime
from decimal import Decimal

from openpyxl import load_workbook
from app.services.export_xlsx import HEADERS

POINTS = {
    'school_reference': dict(coverage=10, field_capability=10, extraction_accuracy=15, processing_speed=5,
                             scenarios=25, platform=15, stack=5, query_efficiency=5, materials_demo=10),
    'final_group': dict(coverage=10, field_capability=10, extraction_accuracy=10, processing_speed=10,
                        scenarios=20, platform=5, stack=5, query_efficiency=10, materials_demo=20),
}
BLUE = {'总表':list(range(2,8)), '标的表':list(range(1,10)), '投标人表':list(range(1,7))}  # zero based
FIELDS = ['产品服务名称','品目','品牌','规格型号','数量','单价','总价']
VOLATILE = {'id','batch_id','organization_id','organization_ids','project_id','package_id',
            'purchaser_id','supplier_id','query_ms'}


def weighted_accuracy(values):
    """Only consume externally supplied official metrics; do not define them."""
    numbers=[]
    for key in ['accuracy','precision','recall']:
        value=values[key]
        if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not 0<=value<=1:
            raise ValueError('Official metrics must be finite numbers in [0,1]')
        numbers.append(Decimal(str(value)))
    return float(sum(v*w for v,w in zip(numbers,[Decimal('.4'),Decimal('.3'),Decimal('.3')])))


def pipeline_timing(job):
    start=job.get('import_completed_at');end=job.get('finished_at');count=job.get('total',0)
    if not start or not end or not count:
        return {'elapsed_seconds':None,'seconds_per_announcement':None,'reason':'missing_import_or_completion_timestamp'}
    seconds=(datetime.fromisoformat(end.replace('Z','+00:00'))-datetime.fromisoformat(start.replace('Z','+00:00'))).total_seconds()
    if seconds<0:raise ValueError('Invalid processing clock')
    incomplete=job.get('processed',0)!=count
    return {'elapsed_seconds':round(seconds,6),'seconds_per_announcement':None if incomplete else round(seconds/count,6),
            **({'reason':'incomplete_input_batch','observed_seconds_per_processed_notice':round(seconds/job['processed'],6) if job.get('processed') else None} if incomplete else {}),
            'includes_archive_inspection_and_queue':True,'includes_attachments':True,
            'includes_file_transfer':False,'measurement_environment':'team_server_not_organizer_platform',
            'all_announcements_succeeded':job.get('failed')==0 and job.get('processed')==count}


def render_timing(traces):
    per={f'S{i}':[] for i in range(1,6)}
    for trace in traces:
        if trace.get('source')!='browser-performance':raise ValueError('Backend HTTP timing cannot substitute browser rendering')
        scenario=trace['scenario']
        elapsed=trace['render_completed_ms']-trace['request_started_ms']
        if scenario not in per or not math.isfinite(elapsed) or elapsed<0:raise ValueError('Invalid browser trace')
        per[scenario].append(elapsed)
    if not all(per.values()):return {'mean_seconds':None,'reason':'all_five_scenarios_required'}
    means={s:sum(v)/len(v)/1000 for s,v in per.items()}
    mean=sum(means.values())/5
    # Published thresholds; evidence correctness and official acceptance remain separate.
    points_school=5 if mean<1 else 3 if mean<3 else 1 if mean<5 else 0
    points_final=10 if mean<1 else 7 if mean<3 else 3 if mean<5 else 0
    return {'mean_seconds':mean,'per_scenario_mean_seconds':means,
            'published_threshold_points':{'school_reference':points_school,'final_group':points_final},
            'officially_awarded':False}


def workbook_format(raw):
    book=load_workbook(io.BytesIO(raw),data_only=False)
    problems=[]
    if book.sheetnames!=list(HEADERS):problems.append('sheet_names_or_order')
    rows={}
    for name,headers in HEADERS.items():
        if name not in book:continue
        sheet=book[name];rows[name]=sheet.max_row-1
        if [c.value for c in sheet[1]]!=headers:problems.append(name+':headers')
        for i in BLUE[name]:
            color=sheet.cell(1,i+1).fill.fgColor
            if color.type!='rgb' or color.rgb[-6:]!='1F4E79':problems.append(name+':blue_headers');break
        for row in sheet.iter_rows(min_row=2):
            if any(c.data_type=='f' for c in row):problems.append(name+':formula_cells');break
    return {'passed':not problems,'problems':problems,'rows':rows,'blue_fields':{
        name:[HEADERS[name][i] for i in indices] for name,indices in BLUE.items()},
        'official_accuracy_score':None}


def scalar(value):
    if value is None or value=='':return None
    if isinstance(value,(float,int,Decimal)) and not isinstance(value,bool):return str(Decimal(str(value)).normalize())
    return str(value)  # Preserve original punctuation, spaces and names.


def compare_workbooks(reference, predicted):
    """Order-insensitive exact blue-row diagnostic, NOT the unpublished grader."""
    refs=load_workbook(io.BytesIO(reference),data_only=True)
    preds=load_workbook(io.BytesIO(predicted),data_only=True)
    result={}
    for name,indices in BLUE.items():
        expected=Counter(tuple(scalar(row[i]) for i in indices) for row in refs[name].iter_rows(min_row=2,values_only=True)
                         if any(v is not None for v in row))
        actual=Counter(tuple(scalar(row[i]) for i in indices) for row in preds[name].iter_rows(min_row=2,values_only=True)
                       if any(v is not None for v in row))
        result[name]={'matched_blue_rows':sum((expected&actual).values()),'reference_rows':sum(expected.values()),
                      'predicted_rows':sum(actual.values()),'missing_blue_rows':sum((expected-actual).values()),
                      'extra_or_changed_blue_rows':sum((actual-expected).values())}
    return {'kind':'diagnostic_exact_blue_rows','official_matching_algorithm_known':False,
            'official_accuracy_score':None,'sheets':result}


def comparable(value):
    if isinstance(value,dict):return {k:comparable(v) for k,v in value.items() if k not in VOLATILE}
    if isinstance(value,list):return [comparable(v) for v in value]
    return value


def compare_scenarios(cases, actual):
    """All provided reference cases for a scenario must match its actual data."""
    status={f'S{i}':None for i in range(1,6)};details=[]
    for case in cases:
        scenario=case['scenario']
        if scenario not in status:raise ValueError('Unknown scenario')
        passed=case['case_id'] in actual and comparable(actual[case['case_id']])==comparable(case['expected_data'])
        status[scenario]=passed if status[scenario] is None else status[scenario] and passed
        details.append({'case_id':case['case_id'],'scenario':scenario,'matched':passed})
    complete=all(v is not None for v in status.values())
    return {'scenarios':status,'cases':details,'all_five_compared':complete,
            'reference_match_points':{stage:sum(v is True for v in status.values())*points['scenarios']/5
                                      for stage,points in POINTS.items()} if complete else None,
            'officially_awarded':False}


def protocol_report(job,quality,raw,official_metrics=None,browser_traces=None):
    return {'evaluation_kind':'published_official_protocol_rehearsal',
        'is_official_evaluation':False,'deepseek_performance_estimate':False,
        'source_pages':{'rubric':'original PDF pp.6-11','standard_output':'supplement pp.1-2 and FAQ'},
        'actual_models':quality.get('models',[]),'official_points':None,
        'official_source_sha256':'2a388fe1ddebf84c62dfd0e6cbdb77203a8d6ff2284c5aab9696a2877c4be069',
        'rubric_maximum':POINTS,'input':{'announcements':job.get('total'),'scoring_dataset_about_100':True,
                                     'hidden_official_data_used':False},
        'processing_speed':pipeline_timing(job),'output_contract':workbook_format(raw),
        'source_coverage':{'observed_source_counts':quality.get('sources',{}),'points':None,
                           'note':'Source presence does not prove reference extraction correctness.'},
        'field_capability':{'required_item_fields':FIELDS,'points':None,
                            'note':'Null frequency is not the published field-capability score.'},
        'extraction_accuracy':{'weighted_value':weighted_accuracy(official_metrics) if official_metrics else None,
            'metrics_origin':'supplied_external_official_metrics' if official_metrics else None,
            'ranking_points':None,'missing':['official reference answers and field matching specification','other teams ranking']},
        'business_scenarios':{'reference_match_points':None,'reason':'official baseline not supplied'},
        'query_efficiency':render_timing(browser_traces) if browser_traces else {
            'mean_seconds':None,'reason':'frontend request-to-render traces not supplied'},
        'processing_result':{'processed':job.get('processed'),'failed':job.get('failed'),
            'actual_items':quality.get('actual_items'),'parse_status':quality.get('parse_status'),
            'review_issues':quality.get('review_issues')},
        'not_claimed':['overall extraction accuracy','official ranking','DeepSeek equivalence','frontend rendering performance']}
