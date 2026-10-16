"""Prepare ORIGINAL inputs for source-first quality review; never reads predictions."""
import argparse,hashlib,json,zipfile
from pathlib import Path
import pymupdf
from docx import Document
import io
from app.core.config import get_settings
from app.parsers.archive import walk_archive

def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest',required=True);p.add_argument('--out',required=True);args=p.parse_args()
    root=Path(__file__).resolve().parents[2];out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    ids=json.loads(Path(args.manifest).read_text(encoding='utf-8'))['uuids'];settings=get_settings();inventory={}
    with zipfile.ZipFile(root/'datasets/attachments.zip') as z:
        index={Path(i.filename).stem:i for i in z.infolist() if not i.is_dir()}
        for uid in ids:
            folder=out/uid;folder.mkdir(exist_ok=True);records=[]
            if uid in index:
                for n,leaf in enumerate(walk_archive(z.read(index[uid]),settings)):
                    path=folder/(str(n)+'.'+leaf.kind)
                    record={'index':n,'original_name':leaf.name,'kind':leaf.kind,'bytes':len(leaf.data),
                            'sha256':hashlib.sha256(leaf.data).hexdigest(),'raw_file':path.name}
                    path.write_bytes(leaf.data)
                    try:
                        if leaf.kind=='pdf':
                            pdf=pymupdf.open(stream=leaf.data,filetype='pdf');record['pages']=len(pdf)
                            text='\n'.join(f'PAGE {i+1}\n'+page.get_text(sort=True) for i,page in enumerate(pdf))
                            record['native_text_chars']=len(text)
                            (folder/(str(n)+'.txt')).write_text(text,encoding='utf-8')
                        elif leaf.kind=='docx':
                            doc=Document(io.BytesIO(leaf.data));lines=[p.text for p in doc.paragraphs]
                            lines += [' | '.join(c.text for c in r.cells) for t in doc.tables for r in t.rows]
                            (folder/(str(n)+'.txt')).write_text('\n'.join(lines),encoding='utf-8')
                    except Exception as exc:record['read_error']=type(exc).__name__
                    records.append(record)
            inventory[uid]=records
            print(uid,json.dumps(records,ensure_ascii=False),flush=True)
    (out/'inventory.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')

if __name__=='__main__':main()
