"""Package reviewed original result attachments without runtime data or credentials."""
from pathlib import Path
import json,zipfile
root=Path('artifacts/quality-eval-v1')
chosen={'t20260710_26912558':[0],'t20260804_27071703':[2],
 't20260804_27071783':[2,4],'t20260609_26716825':[1],
 't20260804_27068150':[1],'t20260603_26681728':[2,3],
 't20260601_26667066':[7,8],'t20260706_26881757':[0,1,2],
 't20260806_27088818':[1],'t20260702_26859651':[1]}
inventory=json.loads((root/'sources/inventory.json').read_text(encoding='utf-8'))
count=0
with zipfile.ZipFile(root/'reviewed-original-attachments.zip','w',zipfile.ZIP_DEFLATED) as z:
 z.write(root/'sources/inventory.json','inventory.json')
 for uid,indices in chosen.items():
  for i in indices:
   x=next(x for x in inventory[uid] if x['index']==i)
   z.write(root/'sources'/uid/x['raw_file'],f'{uid}/{x["raw_file"]}');count+=1
print(json.dumps({'reviewed_original_files':count,'bytes':(root/'reviewed-original-attachments.zip').stat().st_size}))
