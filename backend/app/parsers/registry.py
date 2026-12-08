import hashlib
import json
import os
import time
import re
from pathlib import Path
from uuid import uuid4

from .archive import detect_kind, validate_entries
from .base import PARSER_VERSION, Fragment, ParseResult


def resolve_visual_path(metadata, cache_dir: Path, batch_id: int):
    """Support moving a data volume without allowing reads outside its cache."""
    root=cache_dir.resolve();original=Path(metadata.get('image_path',''))
    for candidate in (original.resolve(),(root/str(batch_id)/'images'/original.name).resolve()):
        if root in candidate.parents and candidate.is_file():return candidate
    return None


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix("." + uuid4().hex + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def parse_document(data: bytes, name: str, settings, batch_id=0) -> ParseResult:
    from filelock import FileLock
    kind,digest=_parse_identity(data,name,settings)
    path=settings.cache_dir/str(batch_id)/'parse'/(digest+'.json')
    if path.exists():return read_cached(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with FileLock(str(path)+'.lock',timeout=max(120,settings.max_pdf_pages*15)):
        if path.exists():return read_cached(path)
        if kind=='pdf' and settings.ocr_provider == 'local':
            old_component=[PARSER_VERSION,settings.ocr_enabled,settings.max_pdf_pages,settings.max_ocr_pages,settings.vision_enabled,name if settings.vision_enabled else None]
            old_digest=hashlib.sha256(data+json.dumps(old_component).encode()).hexdigest()
            old_path=path.with_name(old_digest+'.json')
            if old_path.exists():return migrate_pdf_cache(data,name,settings,path,old_path)
        return parse_uncached(data,name,settings,batch_id,kind,path)


def migrate_pdf_cache(data,name,settings,path,old_path):
    """Retain already computed OCR; regenerate native grids from the original PDF."""
    from .pdf import parse_pdf
    began=time.perf_counter();old=read_cached(old_path)
    native=parse_pdf(data,settings.model_copy(update={'ocr_enabled':False,'vision_enabled':False}),source_name=name)
    def is_table(f):
        try:
            m=json.loads(f.bbox_json or '{}');return isinstance(m,dict) and m.get('native_table')
        except (ValueError,TypeError):return False
    retained=[f for f in old.fragments if not is_table(f)];tables=[f for f in native.fragments if is_table(f)]
    pages=sorted({f.page_no for f in retained+tables if f.page_no is not None})
    merged=[]
    for page in pages:
        merged.extend(f for f in tables if f.page_no==page);merged.extend(f for f in retained if f.page_no==page)
    merged.extend(f for f in retained if f.page_no is None)
    result=ParseResult(merged,sorted(set(old.warnings+native.warnings)),{**old.metrics,'parser_version':PARSER_VERSION,
        'native_table_version':'horizontal-native-v3','ocr_reused':True,'cache_migrated':True,'cache_hit':True,
        'duration_ms':round((time.perf_counter()-began)*1000)})
    atomic_json(path,result.to_dict());return result


def _parse_identity(data,name,settings):
    kind=detect_kind(data,name)
    component=[PARSER_VERSION,settings.ocr_enabled, settings.max_pdf_pages, settings.max_ocr_pages,
               settings.vision_enabled, name if settings.vision_enabled else None]
    if settings.ocr_enabled and settings.ocr_provider != 'local':
        component.extend(['cloud-ocr-v1',settings.ocr_provider,settings.tencent_ocr_region
                          if settings.ocr_provider == 'tencent' else None,settings.ocr_fallback_local])
    if kind=='html':component.append('layout-prose-v2')
    if kind=='pdf':component.append('horizontal-native-v3')
    if kind=='doc':
        from .legacy import sector_padding_length
        if sector_padding_length(data):component.append('ole-sector-padding-v1')
        component.append('legacy-fastsave-scan-v2')
    fingerprint=json.dumps(component)
    return kind,hashlib.sha256(data+fingerprint.encode()).hexdigest()


def read_cached(path):
    value=json.loads(path.read_text(encoding='utf-8'))
    result=ParseResult([Fragment(**f) for f in value['fragments']],value['warnings'],value['metrics'])
    result.metrics={**result.metrics,'original_parse_duration_ms':result.metrics.get('duration_ms',0),'cache_hit':True,'duration_ms':0}
    return result


def parse_uncached(data,name,settings,batch_id,kind,path):
    import io
    import zipfile
    started = time.perf_counter()
    if kind in {"docx", "xlsx"}:
        with zipfile.ZipFile(io.BytesIO(data)) as z: validate_entries(z, settings)
    if kind == "html":
        from .html import parse_html
        result = parse_html(data)
    elif kind == "pdf":
        from .pdf import parse_pdf
        visual_dir = settings.cache_dir / str(batch_id) / "images" if settings.vision_enabled and re.search(
            r"标的|分项|报价|明细|开标|评分|评审|清单", name) and not re.search(r"招标文件|磋商文件|采购需求", name) else None
        result = parse_pdf(data, settings, visual_dir, name)
    elif kind == "docx":
        from .docx import parse_docx
        result = parse_docx(data,settings=settings,visual_dir=settings.cache_dir/str(batch_id)/'images',source_name=name)
    elif kind == 'doc':
        from .legacy import parse_legacy_doc
        result=parse_legacy_doc(data,settings,settings.cache_dir/str(batch_id)/'images',name)
    elif kind in {'text','word_xml','gzip'}:
        from .text import parse_text_document
        result=parse_text_document(data,kind)
    elif kind in {"xlsx", "xls"}:
        from .spreadsheet import parse_spreadsheet
        result = parse_spreadsheet(data, kind)
    elif kind == "image" and settings.ocr_enabled:
        from .image import parse_image
        result = (parse_image(data) if settings.ocr_provider == 'local'
                  else parse_image(data,settings=settings))
    else:
        result = ParseResult(warnings=[kind.upper()])
    result.metrics.update({"parser": kind, "parser_version": PARSER_VERSION,
                           "duration_ms": round((time.perf_counter() - started) * 1000), "cache_hit": False})
    # A temporary cloud outage should not permanently pin local fallback text
    # under the cloud provider's cache key.
    if 'CLOUD_OCR_FALLBACK_LOCAL' not in result.warnings:
        atomic_json(path, result.to_dict())
    return result
