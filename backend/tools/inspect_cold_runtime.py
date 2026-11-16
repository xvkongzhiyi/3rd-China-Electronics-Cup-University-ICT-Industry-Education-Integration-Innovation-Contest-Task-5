"""Compact runtime/source states; never print model prompts or process arguments."""
import sqlite3,json,os,argparse
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--tag',default='final-parallel-100');a=p.parse_args()
root=Path(__file__).resolve().parents[1];folder=root/'artifacts'/(a.tag+'-runtime');state=json.loads((folder/'run-state.json').read_text())
db=sqlite3.connect('file:'+str(folder/'backend/data/app.db')+'?mode=ro',uri=True)
print(json.dumps({'processing_sources':db.execute("select source_uuid,kind,filename,size from source_document where batch_id=1 and parse_status='processing'").fetchall()},ensure_ascii=False))
processes={}
for proc in Path('/proc').iterdir():
 if not proc.name.isdigit():continue
 try:
  value=(proc/'stat').read_text();end=value.rindex(')');fields=value[end+2:].split()
  processes[int(proc.name)]={'pid':int(proc.name),'name':value[value.index('(')+1:end],'state':fields[0],'parent':int(fields[1]),'cpu_seconds':round((int(fields[11])+int(fields[12]))/os.sysconf('SC_CLK_TCK'),2)}
 except (OSError,ValueError,IndexError):pass
wanted={state['processes']['worker']}
while True:
 extra={pid for pid,p in processes.items() if p['parent'] in wanted}
 if extra<=wanted:break
 wanted|=extra
print(json.dumps({'own_processes':[processes[pid] for pid in sorted(wanted) if pid in processes]},ensure_ascii=False))
