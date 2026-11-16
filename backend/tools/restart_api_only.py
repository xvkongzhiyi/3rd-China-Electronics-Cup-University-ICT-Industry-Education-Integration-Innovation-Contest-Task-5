"""Load review UI routes without interrupting the ingestion worker."""
import os,signal,time,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];os.chdir(root);file=root/'data/api.pid';pid=int(file.read_text());proc=Path('/proc')/str(pid)
if proc.exists():
 assert (proc/'cwd').resolve()==root and 'app.main:app' in (proc/'cmdline').read_bytes().decode()
 os.kill(pid,signal.SIGTERM)
 for _ in range(50):
  if not proc.exists():break
  time.sleep(.1)
 if proc.exists():raise RuntimeError('API still draining; no force kill')
file.unlink(missing_ok=True)
subprocess.run([sys.executable,'tools/start_services.py'],check=True)
