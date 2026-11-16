"""Advance only prompt revision after checks; retain selected model and credentials."""
from pathlib import Path
import re,sqlite3
db=sqlite3.connect('file:data/app.db?mode=ro',uri=True)
assert db.execute("select count(*) from ingestion_job where status in ('queued','processing')").fetchone()[0]==0,'Active project jobs must finish before restart'
path=Path('.env');text=path.read_text()
text,n=re.subn(r'^MODEL_PROMPT_VERSION=.*$', 'MODEL_PROMPT_VERSION=v4',text,flags=re.M)
if not n:text+='\nMODEL_PROMPT_VERSION=v4\n'
path.write_text(text);path.chmod(0o600)
print('Prompt revision v4; selected model, reasoning effort and gateway configuration preserved')
