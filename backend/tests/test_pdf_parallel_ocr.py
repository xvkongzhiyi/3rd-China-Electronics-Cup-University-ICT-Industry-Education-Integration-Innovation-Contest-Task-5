from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
import pymupdf
from app.core.config import Settings
from app.parsers.pdf import configure_pdf_ocr_limiter,parse_pdf

def test_long_scan_page_pool_works_inside_document_pool_without_page_loss(tmp_path):
    with pymupdf.open() as doc:
        for _ in range(64):doc.new_page(width=32,height=32)
        data=doc.tobytes()
    settings=Settings(cache_dir=tmp_path,vision_enabled=False,pdf_ocr_workers=2)
    with ProcessPoolExecutor(max_workers=1,mp_context=get_context('spawn')) as outer:
        result=outer.submit(parse_pdf,data,settings).result(timeout=90)
    assert result.metrics['ocr_pages']==64 and result.metrics['parallel_ocr_workers']==2
    assert result.fragments==[] and result.warnings==['OCR_EMPTY']


def test_short_scan_can_opt_in_to_parallel_pages_without_changing_output(tmp_path):
    with pymupdf.open() as doc:
        for _ in range(4):doc.new_page(width=32,height=32)
        data=doc.tobytes()
    sequential=parse_pdf(data,Settings(cache_dir=tmp_path,vision_enabled=False,pdf_ocr_workers=1))
    parallel=parse_pdf(data,Settings(cache_dir=tmp_path,vision_enabled=False,
        pdf_ocr_workers=2,pdf_ocr_parallel_min_pages=4))
    assert sequential.fragments==parallel.fragments
    assert sequential.warnings==parallel.warnings
    assert parallel.metrics['ocr_pages']==4
    assert parallel.metrics['parallel_ocr_workers']==2


def test_document_pool_obeys_shared_pdf_ocr_worker_limit(tmp_path):
    with pymupdf.open() as doc:
        for _ in range(4):doc.new_page(width=32,height=32)
        data=doc.tobytes()
    context=get_context('spawn')
    slots=context.BoundedSemaphore(2)
    settings=Settings(cache_dir=tmp_path,vision_enabled=False,pdf_ocr_workers=4,
        pdf_ocr_global_workers=2,pdf_ocr_parallel_min_pages=4)
    with ProcessPoolExecutor(max_workers=1,mp_context=context,initializer=configure_pdf_ocr_limiter,
        initargs=(slots,)) as outer:
        result=outer.submit(parse_pdf,data,settings).result(timeout=90)
    assert result.metrics['ocr_pages']==4
    assert result.metrics['parallel_ocr_workers_requested']==4
    assert result.metrics['parallel_ocr_workers']==2
    assert result.metrics['pdf_ocr_global_workers']==2
