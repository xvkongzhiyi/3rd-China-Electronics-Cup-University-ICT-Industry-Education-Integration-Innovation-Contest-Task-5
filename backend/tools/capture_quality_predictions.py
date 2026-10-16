"""Capture persisted first-pass outputs read-only, only after references are frozen."""
import sqlite3,json,hashlib,argparse
from pathlib import Path
from datetime import datetime,timezone
root=Path('artifacts/quality-eval-v1')
parser=argparse.ArgumentParser();parser.add_argument('--batch-id',type=int,default=4);parser.add_argument('--output')
parser.add_argument('--reference',type=Path,default=root/'reference-v1.json')
parser.add_argument('--database',type=Path,default=Path('data/app.db'))
args=parser.parse_args();batch=args.batch_id
output=Path(args.output) if args.output else root/'predictions-v1.json'
if output.exists():raise SystemExit('Refuse to overwrite saved predictions; choose a new output path')
reference=args.reference;digest=hashlib.sha256(reference.read_bytes()).hexdigest()
assert digest==reference.with_suffix('.sha256').read_text().split()[0]
ids=json.loads(reference.read_text())['projects'];ids=[p['uuid'] for p in ids]
db=sqlite3.connect('file:'+str(args.database)+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
def select(sql,args=()):return [dict(x) for x in db.execute(sql,args)]
query=','.join('?' for _ in ids)
projects=select(f'''select p.*,o.canonical_name purchaser from project p left join organization o on o.id=p.purchaser_org_id where p.batch_id={batch} and p.source_uuid in ({query})''',ids)
base=f' p.batch_id={batch} and p.source_uuid in ({query})'
packages=select(f'''select k.*,p.source_uuid uuid from procurement_package k join project p on p.id=k.project_id where {base}''',ids)
awards=select(f'''select a.*,p.source_uuid uuid,k.package_key package,k.raw_name package_name,o.canonical_name supplier from award a join procurement_package k on k.id=a.package_id join project p on p.id=k.project_id join organization o on o.id=a.supplier_org_id where {base}''',ids)
bids=select(f'''select b.*,p.source_uuid uuid,k.package_key package,k.raw_name package_name,o.canonical_name bidder from bid_participation b join procurement_package k on k.id=b.package_id join project p on p.id=k.project_id join organization o on o.id=b.bidder_org_id where {base}''',ids)
items=select(f'''select i.*,p.source_uuid uuid,k.package_key package,k.raw_name package_name from line_item i join procurement_package k on k.id=i.package_id join project p on p.id=k.project_id where {base}''',ids)
checkpoints=select(f'select * from announcement_result where batch_id={batch} and source_uuid in ({query})',ids)
result={'captured_utc':datetime.now(timezone.utc).isoformat(),'reference_sha256':digest,'batch_id':batch,
 'source':f'read-only persisted batch {batch}; '+('original first-pass output' if batch==4 else 'development regression after source-based code improvement, not independent validation'),
 'projects':projects,'packages':packages,'awards':awards,'bids':bids,'items':items,'checkpoints':checkpoints}
output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'projects':len(projects),'packages':len(packages),'awards':len(awards),'bids':len(bids),'items':len(items),'checkpoints':checkpoints},ensure_ascii=False))
