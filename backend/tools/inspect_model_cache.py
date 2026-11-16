import argparse,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--batch-id',required=True);p.add_argument('--project',required=True);a=p.parse_args()
for path in (Path('data/cache')/a.batch_id/'llm').glob('*.json'):
 try:
  v=json.loads(path.read_text());r=v.get('result')
  if r and a.project in r['project_name'] and v['metrics'].get('prompt_version')=='v7':
   print(path.name);print(json.dumps(r,ensure_ascii=False));print(v['metrics'].get('validation_issues'))
 except (ValueError,KeyError):pass
