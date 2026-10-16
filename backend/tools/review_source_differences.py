"""Explain strict source-string differences without changing predictions/scores."""
import json,re,sqlite3,unicodedata,zipfile,argparse
from pathlib import Path
from lxml import html
p=argparse.ArgumentParser();p.add_argument('--directory',default='full-exact-all');args=p.parse_args()
root=Path(__file__).resolve().parents[1];folder=root/'artifacts'/args.directory;report=json.loads((folder/'source-consistency.json').read_text())
db=sqlite3.connect('file:'+str(folder/'app.db')+'?mode=ro',uri=True);actual={}
for uid,name in db.execute('select p.source_uuid,o.canonical_name from award a join procurement_package k on k.id=a.package_id join project p on p.id=k.project_id join organization o on o.id=a.supplier_org_id where p.batch_id=10'):actual.setdefault(uid,set()).add(name)
def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s))
def strip_label(name):
 name=re.sub(r'^(?:第)?[一二三四五六七八九十百零〇两\dA-Za-z]+(?:标段|包)[:：]\s*','',name)
 return re.sub(r'[（(](?:第)?[一二三四五六七八九十百零〇两\dA-Za-z]+(?:标段|包)[）)]$','',name).strip()
winners=[]
for row in report['winner_errors']:
 name=row['expected_supplier'];joint=re.search(r'投标联合体[:：]\s*(.+)',name)
 members=[s.strip() for s in re.split(r'[、；;]',joint[1])] if joint else [strip_label(name)]
 names={norm(n) for n in actual.get(row['uuid'],set())};matched=all(norm(n) in names for n in members)
 winners.append({**row,'explicit_source_entity_names':members,'observed_supplier_names':sorted(actual.get(row['uuid'],set())),'all_entities_present':matched,'diagnostic':'joint-venture members split' if joint else 'package label removed'})
buyers=[]
with zipfile.ZipFile(root/'data/uploads/10/html.zip') as z:
 index={Path(n).stem:n for n in z.namelist() if n.endswith('.html')}
 for row in report['purchaser_errors']:
  data=z.read(index[row['uuid']]);text=html.fromstring(data.decode('utf-8-sig')).text_content();compact=norm(text)
  both=norm(row['expected']) in compact and norm(row['observed'] or '') in compact
  buyers.append({**row,'both_literal_names_disclosed_in_original_html':both,'official_preferred_form_known':False})
result={'kind':'source discrepancy explanation, original checklist and outputs unchanged','official_score':None,
 'winner_source_strings':winners,'winner_labels_or_joint_members_verified':sum(r['all_entities_present'] for r in winners),'winner_strict_string_differences':len(winners),
 'purchaser_source_forms':buyers,'purchaser_both_forms_disclosed':sum(r['both_literal_names_disclosed_in_original_html'] for r in buyers),
 'predictions_modified':False,'reference_answers_modified':False,'model_calls':0}
(folder/'source-difference-notes.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k not in {'winner_source_strings','purchaser_source_forms'}},ensure_ascii=False))
print(json.dumps({'remaining_entity_form_differences':[r for r in winners if not r['all_entities_present']]},ensure_ascii=False))
