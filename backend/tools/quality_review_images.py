"""Render original-only evidence for visual review."""
from pathlib import Path
import zipfile
import pymupdf
root=Path('artifacts/quality-eval-v1/sources')
out=root.parent/'review-images';out.mkdir(exist_ok=True)
uid='t20260706_26881757'
with zipfile.ZipFile(root/uid/'2.docx') as z:
 for name in z.namelist():
  if name.startswith('word/media/'):
   p=out/(uid+'-'+Path(name).name);p.write_bytes(z.read(name));print(p)
for uid,index in [('t20260702_26859651',1),('t20260603_26681728',2),('t20260710_26912558',0)]:
 doc=pymupdf.open(root/uid/f'{index}.pdf')
 for i,page in enumerate(doc):
  p=out/f'{uid}-{index}-p{i+1}.png';page.get_pixmap(matrix=pymupdf.Matrix(1.5,1.5)).save(p);print(p)
