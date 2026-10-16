"""Stop only the premature candidate; retain its DB and all original checkpoints."""
import os,signal,json,argparse
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--tag',default='full-v7-all');p.add_argument('--reason',default='original pass ended before all inputs were attempted');args=p.parse_args()
assert args.tag.replace('-','').replace('_','').isalnum()
root=Path(__file__).resolve().parents[1];out=root/'artifacts'/args.tag;meta=json.loads((out/'launch.json').read_text());pid=meta['pid'];proc=Path('/proc')/str(pid)
record={'reason':args.reason,'retained_partial_candidate':str(out/'app.db')}
if proc.exists():
 assert (proc/'cwd').resolve()==root and 'refine_full_batch.py' in (proc/'cmdline').read_bytes().decode()
 os.kill(pid,signal.SIGTERM)
(out/'interruption-record.json').write_text(json.dumps(record,indent=2),encoding='utf-8');print(json.dumps(record))
