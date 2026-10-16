"""Apply project-local full-coverage settings, retaining the user-selected model."""
from pathlib import Path
import sqlite3,re,shutil
db=sqlite3.connect('file:data/app.db?mode=ro',uri=True)
assert db.execute("select count(*) from ingestion_job where status in ('queued','processing')").fetchone()[0]==0
path=Path('.env');backup=Path('.private/env-before-full-v5');backup.parent.mkdir(exist_ok=True);backup.parent.chmod(0o700)
if not backup.exists():shutil.copyfile(path,backup);backup.chmod(0o600)
text=path.read_text()
for key,value in {'MODEL_PROMPT_VERSION':'v5','PARSER_WORKERS':'8','STRUCTURED_FAST_PATH':'true','MAX_PDF_PAGES':'1000','MAX_OCR_PAGES':'1000','MODEL_MAX_CONCURRENCY':'8','MODEL_CANDIDATE_CHARS':'33000'}.items():
 text,n=re.subn(r'^'+key+r'=.*$',key+'='+value,text,flags=re.M)
 if not n:text+='\n'+key+'='+value
path.write_text(text+'\n');path.chmod(0o600)
print('Full coverage v5 configured: process parsers=8, model concurrency=8, page limits=1000, source-table fast path enabled; selected model unchanged')
