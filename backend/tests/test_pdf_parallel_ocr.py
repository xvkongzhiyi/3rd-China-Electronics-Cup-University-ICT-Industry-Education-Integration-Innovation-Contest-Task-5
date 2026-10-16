from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import pymupdf
from app.core.config import Settings
from app.parsers.pdf import parse_pdf

def test_long_scan_page_pool_works_inside_document_pool_without_page_loss(tmp_path):
    with pymupdf.open() as doc:
        for _ in range(64):doc.new_page(width=32,height=32)
        data=doc.tobytes()
    settings=Settings(cache_dir=tmp_path,vision_enabled=False,pdf_ocr_workers=2)
    with ProcessPoolExecutor(max_workers=1,mp_context=get_context('spawn')) as outer:
        result=outer.submit(parse_pdf,data,settings).result(timeout=90)
    assert result.metrics['ocr_pages']==64 and result.metrics['parallel_ocr_workers']==2
    assert result.fragments==[] and result.warnings==['OCR_EMPTY']
