import io
import json,hashlib,zipfile,re

from docx import Document
from docx.oxml.ns import qn

from .base import Fragment, ParseResult


def parse_docx(data: bytes,settings=None,visual_dir=None,source_name='') -> ParseResult:
    doc = Document(io.BytesIO(data)); result = ParseResult()
    # Walk the XML body, retaining paragraph/table ordering.
    ti = 0
    for element in doc.element.body:
        if element.tag == qn("w:p"):
            text = "".join(element.itertext())
            # itertext duplicates w:t in some lxml versions; use explicit text nodes.
            text = "".join(element.xpath('.//w:t/text()'))
            if text.strip(): result.fragments.append(Fragment(text.strip()))
        elif element.tag == qn("w:tbl"):
            for ri, row in enumerate(element.xpath('./w:tr')):
                cells = ["".join(c.xpath('.//w:t/text()')).strip() for c in row.xpath('./w:tc')]
                if any(cells): result.fragments.append(Fragment(" | ".join(cells), table_no=ti, row_no=ri))
            ti += 1
    for section in doc.sections:
        for part in (section.header, section.footer):
            for p in part.paragraphs:
                if p.text.strip(): result.fragments.append(Fragment(p.text.strip()))
    # A scan pasted into Word has no w:t cells. Previously these quote pages
    # disappeared entirely, even though DOCX parsing reported success.
    if settings is not None and settings.ocr_enabled:
        from PIL import Image
        from .image import parse_image
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            images=[n for n in z.namelist() if n.startswith('word/media/') and not n.endswith('/')]
            pages=0
            result.metrics.update(ocr_api_calls=0,ocr_inference_ms=0,ocr_prepare_ms=0)
            for name in images:
                raw=z.read(name)
                try:
                    image=Image.open(io.BytesIO(raw))
                    if image.width*image.height<250000 or min(image.size)<300:continue
                    if pages>=settings.max_ocr_pages:result.warnings.append('DOCX_OCR_PAGE_LIMIT');break
                    pages+=1;ocr=(parse_image(raw,pages) if settings.ocr_provider=='local'
                                  else parse_image(raw,pages,settings=settings))
                    result.fragments.extend(ocr.fragments);result.warnings.extend(ocr.warnings)
                    for key in ('ocr_api_calls','ocr_inference_ms','ocr_prepare_ms'):
                        result.metrics[key]+=ocr.metrics.get(key,0)
                    if settings.vision_enabled and visual_dir is not None and re.search(r'报价|明细|分项|清单',source_name):
                        from .registry import atomic_json
                        import os
                        from uuid import uuid4
                        visual_dir.mkdir(parents=True,exist_ok=True);path=(visual_dir/(hashlib.sha256(raw).hexdigest()+'.png')).resolve()
                        if not path.exists():
                            temp=path.with_name(path.stem+'.'+uuid4().hex+'.tmp.png');image.convert('RGB').save(temp);os.replace(temp,path)
                        result.fragments.append(Fragment('VISUAL_PAGE: Word内嵌原始扫描页',page_no=pages,bbox_json=json.dumps({'visual':True,'image_path':str(path),'source_name':source_name})))
                except (OSError,ValueError):result.warnings.append('DOCX_IMAGE_UNREADABLE')
            result.metrics['ocr_pages']=pages
    return result
