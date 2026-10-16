import hashlib,json
import pymupdf
from app.core.config import Settings
from app.parsers.registry import parse_document,atomic_json
from app.parsers.base import PARSER_VERSION,ParseResult,Fragment

def test_native_upgrade_reuses_previously_read_scan_without_new_ocr(tmp_path,monkeypatch):
 s=Settings(cache_dir=tmp_path,vision_enabled=False)
 with pymupdf.open() as doc:
  doc.new_page();data=doc.tobytes()
 name='scan.pdf';component=[PARSER_VERSION,s.ocr_enabled,s.max_pdf_pages,s.max_ocr_pages,s.vision_enabled,None]
 key=hashlib.sha256(data+json.dumps(component).encode()).hexdigest();path=tmp_path/'1/parse'/(key+'.json')
 atomic_json(path,ParseResult([Fragment('previous OCR source',page_no=1)],metrics={'ocr_pages':1,'duration_ms':900}).to_dict())
 from app.parsers import image
 def forbidden(*args,**kwargs):raise AssertionError('OCR must not run again for a native-grid upgrade')
 monkeypatch.setattr(image,'parse_image',forbidden)
 result=parse_document(data,name,s,1)
 assert result.metrics['ocr_reused'] and result.metrics['cache_migrated']
 assert any(f.text=='previous OCR source' for f in result.fragments)
