"""Stop this project's worker at committed announcement checkpoints."""
import os,signal,time,json
from pathlib import Path
root=Path(__file__).resolve().parents[1];pid=int((root/'data/worker.pid').read_text());proc=Path('/proc')/str(pid)
assert (proc/'cwd').resolve()==root and 'app.worker' in (proc/'cmdline').read_bytes().decode()
os.kill(pid,signal.SIGTERM);started=time.monotonic()
while proc.exists() and time.monotonic()-started<600:
 print(json.dumps({'waiting_for_committed_checkpoint_seconds':round(time.monotonic()-started)}),flush=True);time.sleep(10)
if proc.exists():raise SystemExit('Worker still stopping; no force kill issued')
(root/'data/worker.pid').unlink(missing_ok=True)
print('Worker stopped at committed checkpoints',flush=True)
