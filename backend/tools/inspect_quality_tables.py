"""Source-only parser coverage diagnostic; never loads evaluation answers."""
import json,zipfile
from pathlib import Path
from app.parsers.html import parse_html
from app.extraction.table_reconciler import item_row,table_metadata
root=Path(__file__).resolve().parents[2]
ids=json.loads(Path('artifacts/quality-eval-v1/input-manifest.json').read_text())['uuids']
with zipfile.ZipFile(next(root.glob('*html*.zip'))) as z:
 index={Path(x.filename).stem:x.filename for x in z.infolist()}
 for uid in ids:
  fs=parse_html(z.read(index[uid])).fragments
  ms=[table_metadata(f) for f in fs];ms=[m for m in ms if m]
  items=[m for m in ms if m['cells']!=m['headers'] and item_row(m)]
  print(json.dumps({'uuid':uid,'html_chars':sum(len(f.text) for f in fs),'item_rows':len(items),
   'sections':sorted({m['section'] for m in items})},ensure_ascii=False))
