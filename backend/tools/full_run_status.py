"""Compact progress; never reveal held-out predictions or private configuration."""
import sqlite3,json,zipfile
from pathlib import Path
from collections import Counter
root=Path(__file__).resolve().parents[1]
url=next((line.split('=',1)[1] for line in (root/'.env').read_text().splitlines() if line.startswith('DATABASE_URL=')),'sqlite:///./data/app.db')
active=(root/Path(url.removeprefix('sqlite:///'))).resolve()
for name,path in [('active',active)]:
 if not path.exists():continue
 db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True)
 print(json.dumps({'database':name,'jobs':db.execute('select id,status,total,processed,failed,current_stage from ingestion_job order by id desc limit 2').fetchall()},ensure_ascii=False))
 if name=='active':
  job=db.execute('select batch_id from ingestion_job order by id desc limit 1').fetchone()
  archive=root/'data/uploads'/str(job[0])/'html.zip'
  if archive.exists():
   with zipfile.ZipFile(archive) as z:expected={Path(f.filename).stem for f in z.infolist() if f.filename.endswith('.html')}
   done={r[0] for r in db.execute('select source_uuid from announcement_result where batch_id=?',job)}
   remaining=sorted(expected-done);print(json.dumps({'pending_notices':len(remaining),'pending_uuids':remaining if len(remaining)<10 else None}))
