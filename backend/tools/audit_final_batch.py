"""Read-only full-batch completeness, evidence and source-failure audit."""
import argparse,sqlite3,json,zipfile,hashlib
from pathlib import Path
from collections import Counter
from collections import defaultdict
from datetime import datetime,timezone

p=argparse.ArgumentParser();p.add_argument('--database',required=True,type=Path);p.add_argument('--batch-id',required=True,type=int);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
root=Path(__file__).resolve().parents[1];b=a.batch_id
db=sqlite3.connect('file:'+str(a.database.resolve())+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
def rows(sql,args=(b,)):return [dict(r) for r in db.execute(sql,args)]
archive=root/'data/uploads'/str(b)/'html.zip'
with zipfile.ZipFile(archive) as z:
 expected={Path(f.filename).stem for f in z.infolist() if f.filename.lower().endswith('.html')}
 primary_bytes={Path(f.filename).stem:z.read(f) for f in z.infolist() if f.filename.lower().endswith('.html')}
results=rows('select source_uuid,status,error_code from announcement_result where batch_id=?')
projects=rows('select source_uuid from project where batch_id=?')
sources=rows('select id,source_uuid,kind,filename,sha256,size,parse_status from source_document where batch_id=?')
issues=rows('select code,severity,detail from review_issue where batch_id=?')
items=rows('select i.id,i.record_type,i.evidence_id,p.source_uuid from line_item i join procurement_package k on k.id=i.package_id join project p on p.id=k.project_id where p.batch_id=?')
bad_evidence=rows('''select i.id,p.source_uuid,d.source_uuid evidence_uuid from line_item i join procurement_package k on k.id=i.package_id join project p on p.id=k.project_id left join document_fragment f on f.id=i.evidence_id left join source_document d on d.id=f.document_id where p.batch_id=? and (d.id is null or d.batch_id<>p.batch_id or d.source_uuid<>p.source_uuid)''')
bad_award=rows('''select a.id,p.source_uuid,o.batch_id supplier_batch from award a join procurement_package k on k.id=a.package_id join project p on p.id=k.project_id left join organization o on o.id=a.supplier_org_id where p.batch_id=? and (o.id is null or o.batch_id<>p.batch_id)''')
checks={'all_input_notices_checkpointed':expected=={r['source_uuid'] for r in results},'all_input_notices_have_project':expected=={r['source_uuid'] for r in projects},'all_checkpoints_completed':len(results)==len(expected) and all(r['status']=='completed' for r in results),'all_item_evidence_in_same_notice':not bad_evidence,'all_award_suppliers_in_same_batch':not bad_award,'database_quick_check':db.execute('pragma quick_check').fetchone()[0]=='ok'}
leaf_audit=root/'artifacts/full-input-audit/archive-release-audit.json';leaf_mismatches=[]
if leaf_audit.exists():
 by_uid=defaultdict(Counter)
 for d in sources:by_uid[d['source_uuid']][(d['kind'],d['sha256'],d['size'])]+=1
 wanted={r['uuid']:Counter((l['kind'],l['sha256'],l['bytes']) for l in r['leaves']) for r in json.loads(leaf_audit.read_text())['by_notice']}
 for uid in expected:
  counts=wanted.get(uid,Counter()).copy();data=primary_bytes[uid];counts[('html',hashlib.sha256(data).hexdigest(),len(data))]+=1
  if counts!=by_uid[uid]:leaf_mismatches.append({'uuid':uid,'missing':[(list(k),v) for k,v in (counts-by_uid[uid]).items()],'unexpected':[(list(k),v) for k,v in (by_uid[uid]-counts).items()]})
 checks['all_input_leaf_documents_registered']=not leaf_mismatches
else:checks['all_input_leaf_documents_registered']=False
report={'created_utc':datetime.now(timezone.utc).isoformat(),'kind':'full-batch-engineering-audit-not-accuracy-score','batch_id':b,'database':str(a.database),'expected_notices':len(expected),'checks':checks,'passed':all(checks.values()),'checkpoint_status':dict(Counter(r['status'] for r in results)),'source_kinds':dict(Counter(r['kind'] for r in sources)),'source_parse_status':dict(Counter(r['parse_status'] for r in sources)),'source_document_count':len(sources),'unique_source_hashes':len({r['sha256'] for r in sources}),'item_record_types':dict(Counter(r['record_type'] for r in items)),'source_documents_needing_review':[r for r in sources if r['parse_status'] not in {'parsed','empty'}],'review_issue_counts':dict(Counter(r['code'] for r in issues)),'review_issue_severities':dict(Counter(r['severity'] for r in issues)),'bad_item_evidence':bad_evidence,'bad_award_suppliers':bad_award,'failed_notices':[r for r in results if r['status']!='completed'],'official_score':None,'all_attachment_accuracy_certified':False}
report['leaf_registration_mismatches']=leaf_mismatches
report['leaf_registration_basis']='Per-notice content SHA256, byte size, magic-based kind and duplicate multiplicity from independently re-read original archives.'
report['outer_archive_containers']=sum(d['kind'] in {'html_archive','attachment_archive'} for d in sources)
report['leaf_document_count']=len(sources)-report['outer_archive_containers']
report['leaf_parse_status']=dict(Counter(d['parse_status'] for d in sources if d['kind'] not in {'html_archive','attachment_archive'}))
report['source_documents_needing_review']=[d for d in report['source_documents_needing_review'] if d['kind'] not in {'html_archive','attachment_archive'}]
report['review_issue_scope']='Preserved history across original extraction and source revalidation; duplicate recovery diagnostics are not unique unresolved defects.'
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in {'source_documents_needing_review','review_issue_counts'}},ensure_ascii=False))
