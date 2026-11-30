import pymupdf as fitz
import hashlib
import json
import re,os,time
from uuid import uuid4

from .base import Fragment, ParseResult
from .image import parse_image


_pdf_ocr_slots = None


def configure_pdf_ocr_limiter(slots):
    """Install the worker-shared PDF OCR slot pool in a parser process."""
    global _pdf_ocr_slots
    _pdf_ocr_slots = slots


def _claim_pdf_ocr_slots(desired):
    if _pdf_ocr_slots is None:
        return desired
    claimed = 0
    while claimed < desired and _pdf_ocr_slots.acquire(False):
        claimed += 1
    if claimed == 0:
        _pdf_ocr_slots.acquire(True)
        claimed = 1
        while claimed < desired and _pdf_ocr_slots.acquire(False):
            claimed += 1
    return claimed


def _release_pdf_ocr_slots(count):
    if _pdf_ocr_slots is not None:
        for _ in range(count):
            _pdf_ocr_slots.release()


def _ocr_page(doc,page_index,visual_dir,digest,source_name,settings,slot_reserved=False):
    claimed = 0
    if not slot_reserved and _pdf_ocr_slots is not None:
        claimed = _claim_pdf_ocr_slots(1)
    started=time.perf_counter()
    try:
        page=doc[page_index];png=page.get_pixmap(matrix=fitz.Matrix(1.8,1.8)).tobytes('png')
        rendered=time.perf_counter()
        result=(parse_image(png,page_index+1) if settings.ocr_provider == 'local'
                else parse_image(png,page_index+1,settings=settings))
        result.metrics['pdf_render_ms']=round((rendered-started)*1000)
        if visual_dir is not None:
            from pathlib import Path
            visual_dir=Path(visual_dir);visual_dir.mkdir(parents=True,exist_ok=True)
            path=(visual_dir/(digest+f'-{page_index+1}.png')).resolve()
            if not path.exists():
                temporary=path.with_suffix('.'+uuid4().hex+'.tmp');temporary.write_bytes(png);os.replace(temporary,path)
            result.fragments.append(Fragment('VISUAL_PAGE: 扫描原页，可直接核对报价表及OCR遗漏字段',page_no=page_index+1,
                bbox_json=json.dumps({'visual':True,'image_path':str(path),'source_name':source_name})))
        result.metrics['ocr_page_ms']=round((time.perf_counter()-started)*1000)
        return result
    finally:
        _release_pdf_ocr_slots(claimed)


def _initialize_page_worker(data,visual_dir,digest,source_name,settings):
    global _page_worker_context
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
    _page_worker_context=(fitz.open(stream=data,filetype='pdf'),visual_dir,digest,source_name,settings)


def _parallel_page(page_index):
    doc,visual_dir,digest,source_name,settings=_page_worker_context
    return page_index,_ocr_page(doc,page_index,visual_dir,digest,source_name,settings)


def table_cells_without_watermarks(page,table):
    """Assign horizontal source characters to grid cells, excluding diagonals.

    Table.extract includes diagonal background characters in otherwise correct
    cells. Reconstruct only pages that contain such spans; retain actual text.
    """
    lines=[];filtered=0
    for block in page.get_text('rawdict')['blocks']:
        for line in block.get('lines',[]):
            direction=line.get('dir',(1,0))
            if abs(direction[1])>.03 and abs(direction[0])>.03:
                filtered+=sum(len(s.get('chars',[])) for s in line['spans']);continue
            chars=[c for span in line['spans'] for c in span.get('chars',[])]
            if chars:lines.append((line['bbox'][1],chars))
    if not filtered:return table.extract(),0
    output=[]
    for row in table.rows:
        values=[]
        for cell in row.cells:
            if cell is None:values.append(None);continue
            x0,y0,x1,y1=cell;parts=[]
            for _,chars in sorted(lines,key=lambda v:v[0]):
                inside=[c for c in chars if x0<=(c['bbox'][0]+c['bbox'][2])/2<=x1 and y0<=(c['bbox'][1]+c['bbox'][3])/2<=y1]
                if inside:parts.append(''.join(c['c'] for c in inside))
            values.append('\n'.join(parts))
        output.append(values)
    return output,filtered


def parse_pdf(data: bytes, settings, visual_dir=None, source_name="") -> ParseResult:
    if not data.lstrip().startswith(b"%PDF-"):
        raise ValueError("INVALID_PDF_MAGIC")
    result = ParseResult(metrics={"ocr_pages": 0, "ocr_provider": settings.ocr_provider,
                                  "ocr_api_calls": 0})
    carried_headers=[];table_index=0
    result_like=bool(re.search(r'报价|明细|分项|成交清单',source_name)) and not bool(re.search(r'文件集|招标文件|磋商文件|采购需求',source_name))
    with fitz.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass and not doc.authenticate(""):
            raise ValueError("ENCRYPTED_PDF")
        if len(doc) > settings.max_pdf_pages: result.warnings.append("PDF_PAGE_LIMIT")
        parallel={};digest=hashlib.sha256(data).hexdigest()
        min_parallel_pages=max(2,settings.pdf_ocr_parallel_min_pages)
        if settings.ocr_enabled and settings.pdf_ocr_workers>1 and min(len(doc),settings.max_pdf_pages)>=min_parallel_pages:
            scans=[pi for pi in range(min(len(doc),settings.max_pdf_pages)) if len(''.join(doc[pi].get_text('text',sort=True).split()))<20][:settings.max_ocr_pages]
            if len(scans)>=min_parallel_pages:
                from concurrent.futures import ProcessPoolExecutor
                from multiprocessing import get_context
                requested=min(settings.pdf_ocr_workers,len(scans))
                workers=_claim_pdf_ocr_slots(requested)
                try:
                    if workers > 1:
                        with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn'),initializer=_initialize_page_worker,
                            initargs=(data,str(visual_dir) if visual_dir is not None else None,digest,source_name,settings)) as pool:
                            parallel=dict(pool.map(_parallel_page,scans,chunksize=1))
                    else:
                        parallel={pi:_ocr_page(doc,pi,visual_dir,digest,source_name,settings,slot_reserved=True) for pi in scans}
                finally:
                    _release_pdf_ocr_slots(workers)
                result.metrics['parallel_ocr_workers_requested']=requested
                result.metrics['parallel_ocr_workers']=workers
                result.metrics['pdf_ocr_global_workers']=settings.pdf_ocr_global_workers
        for pi in range(min(len(doc), settings.max_pdf_pages)):
            page = doc[pi]
            text = page.get_text("text", sort=True).strip()
            if len("".join(text.split())) < 20 and settings.ocr_enabled:
                if result.metrics["ocr_pages"] >= settings.max_ocr_pages:
                    result.warnings.append("OCR_PAGE_LIMIT"); continue
                ocr = parallel[pi] if pi in parallel else _ocr_page(doc,pi,visual_dir,digest,source_name,settings)
                result.fragments.extend(ocr.fragments); result.warnings.extend(ocr.warnings)
                result.metrics["ocr_pages"] += 1
                result.metrics["ocr_api_calls"] += ocr.metrics.get("ocr_api_calls", 0)
                timing={'page':pi+1,
                    'render_ms':ocr.metrics.get('pdf_render_ms'),
                    'prepare_ms':ocr.metrics.get('ocr_prepare_ms'),
                    'inference_ms':ocr.metrics.get('ocr_inference_ms'),
                    'total_ms':ocr.metrics.get('ocr_page_ms')}
                if settings.ocr_provider != 'local':
                    timing['provider']=ocr.metrics.get('ocr_provider',settings.ocr_provider)
                result.metrics.setdefault('ocr_page_timings',[]).append(timing)
            elif text:
                if result_like or (len(doc)<=12 and re.search(r'分项报价表|投标.{0,6}报价明细表',text)):
                    try:
                        finder=page.find_tables()
                        for table in finder.tables:
                            cells,filtered=table_cells_without_watermarks(page,table)
                            source_cells=table.extract()
                            result.metrics['filtered_diagonal_characters']=result.metrics.get('filtered_diagonal_characters',0)+filtered
                            if not cells:continue
                            first=[re.sub(r'\s+','',c or '') for c in cells[0]]
                            known=any(x in ''.join(first) for x in ['货物名称','服务名称','工程名称']) and any(x in ''.join(first) for x in ['单价','总价','数量'])
                            if known:carried_headers=first
                            elif not carried_headers or len(cells[0])!=len(carried_headers):continue
                            compact=re.sub(r'\s+','',text)
                            cm=re.search(r'人民币[/／]?(亿元|万元|元)|合计[:：]?[￥¥]?[\d,，.]+(亿元|万元|元)',compact)
                            currency=next((g for g in cm.groups() if g),None) if cm else None
                            if currency is None:
                                hm=re.search(r'(?:单价|总价|金额)[（(](亿元|万元|元)[）)]',''.join(carried_headers))
                                currency=hm[1] if hm else None
                            for ri,row in enumerate(cells):
                                values=[re.sub(r'\s+',' ',c or '').strip() for c in row]
                                if not any(values):continue
                                result.fragments.append(Fragment(' | '.join(values),page_no=pi+1,table_no=table_index,row_no=ri,
                                    bbox_json=json.dumps({'native_table':True,'cells':values,'headers':carried_headers,
                                      'source_cells':[re.sub(r'\s+',' ',v or '').strip() for v in source_cells[ri]],
                                      'table_bbox':list(table.bbox),'source_filter':'horizontal-native-text',
                                      'header':known and ri==0,'source_name':source_name,'currency':currency,'package_number':
                                       (re.search(r'(?:合同包|采购包|包号[：:]?)\s*(\d+)',source_name+' '+text).group(1)
                                        if re.search(r'(?:合同包|采购包|包号[：:]?)\s*(\d+)',source_name+' '+text) else None)},ensure_ascii=False)))
                            table_index+=1
                    except Exception:result.warnings.append('PDF_TABLE_EXTRACTION_FAILED')
                # Text blocks preserve page coordinates and avoid enormous model fragments.
                for block in page.get_text("blocks", sort=True):
                    if block[4].strip():
                        result.fragments.append(Fragment(block[4].strip(), page_no=pi + 1,
                                                         bbox_json=json.dumps(block[:4])))
    result.warnings = sorted(set(result.warnings))
    return result
