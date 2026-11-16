"""Read legacy Word text with a bounded, non-interactive project-local converter."""
import os,re,shutil,subprocess,tempfile,io,json,hashlib
from pathlib import Path
from .base import Fragment,ParseResult

def sector_padding_length(data):
    """CFB storage sectors may lack unused trailing padding after a download.

    Only append zeroes to a temporary converter input. Original bytes, content
    hashes and archives stay unchanged; never reconstruct missing Word text.
    """
    if len(data)<512 or data[:8]!=bytes.fromhex('d0cf11e0a1b11ae1') or data[28:30]!=b'\xfe\xff':return 0
    major=int.from_bytes(data[26:28],'little');shift=int.from_bytes(data[30:32],'little')
    if (major,shift) not in {(3,9),(4,12)}:return 0
    return (-len(data))%(1<<shift)

def embedded_rasters(data):
    from PIL import Image
    import olefile
    seen=set()
    streams=[(None,data)]
    try:
        with olefile.OleFileIO(io.BytesIO(data)) as ole:
            for path in ole.listdir(streams=True,storages=False):
                if ole.get_size(path)>min(len(data)*2,512*1024**2):continue
                streams.append(('/'.join(path),ole.openstream(path).read()))
    except (OSError,ValueError,IndexError):pass
    for stream_name,content in streams:
        for match in re.finditer(b'\xff\xd8\xff|\x89PNG\r\n\x1a\n',content):
            offset=match.start();raw=content[offset:]
            try:
                image=Image.open(io.BytesIO(raw))
                if min(image.size)<300 or image.width*image.height<250000 or image.width*image.height>100_000_000:continue
                image.load()
                # Reassemble scattered OLE sectors before decoding; the DOC and
                # embedded pixels remain unchanged. No physical page is guessed.
                out=io.BytesIO();image.convert('RGB').save(out,format='PNG');raw=out.getvalue()
                digest=hashlib.sha256(raw).hexdigest()
                if digest in seen:continue
                seen.add(digest)
                yield {'source_byte_offset':offset if stream_name is None else None,'ole_stream':stream_name,'stream_byte_offset':offset},raw
            except (OSError,ValueError):continue


def parse_legacy_doc(data,settings=None,visual_dir=None,source_name=''):
    local=Path(__file__).resolve().parents[2]/'.tools/antiword'
    binary=shutil.which('antiword') or str(local/'usr/bin/antiword')
    converters=[]
    if Path(binary).is_file():converters.append(('antiword',[binary,'-m','UTF-8.txt','-w','0']))
    catdoc=shutil.which('catdoc')
    if catdoc:converters.append(('catdoc',[catdoc,'-d','utf-8','-w']))
    warnings=[];text='';converted_bytes=0;converter=None;successful=False
    with tempfile.TemporaryDirectory(prefix='ict-word-') as directory:
        padding=sector_padding_length(data)
        source=Path(directory)/'source.doc';source.write_bytes(data+b'\0'*padding)
        env=os.environ.copy()
        if (local/'usr/share/antiword').is_dir():env['ANTIWORDHOME']=str(local/'usr/share/antiword')
        for label,command in converters:
            try:output=subprocess.run(command+[str(source)],capture_output=True,timeout=45,env=env)
            except subprocess.TimeoutExpired:warnings.append('LEGACY_DOC_TIMEOUT');continue
            if output.returncode:continue
            if len(output.stdout)>16*1024**2:return ParseResult(warnings=['LEGACY_DOC_TEXT_LIMIT'])
            successful=True;converter=label;text=output.stdout.decode('utf-8','replace');converted_bytes=len(output.stdout)
            if b'fast-saved' in output.stderr:warnings.append('LEGACY_DOC_FAST_SAVE_REVIEW')
            if text.strip():break
    parts=[p.strip() for p in re.split(r'\n\s*\n',text) if p.strip()]
    fragments=[]
    for part in parts:
        for offset in range(0,len(part),6000):fragments.append(Fragment(part[offset:offset+6000]))
    images=0;ocr_metrics={'ocr_api_calls':0,'ocr_inference_ms':0,'ocr_prepare_ms':0}
    if not fragments and settings is not None and settings.ocr_enabled:
        from .image import parse_image
        for location,raw in embedded_rasters(data):
            if images>=settings.max_ocr_pages:warnings.append('LEGACY_DOC_OCR_LIMIT');break
            images+=1;ocr=(parse_image(raw,images) if getattr(settings,'ocr_provider','local')=='local'
                           else parse_image(raw,images,settings=settings))
            for key in ocr_metrics:ocr_metrics[key]+=ocr.metrics.get(key,0)
            # Embedded picture sequence is not a verified physical Word page.
            for f in ocr.fragments:f.page_no=None
            fragments.extend(ocr.fragments);warnings.extend(ocr.warnings)
            if settings.vision_enabled and visual_dir is not None:
                from uuid import uuid4
                visual_dir.mkdir(parents=True,exist_ok=True);path=(visual_dir/(hashlib.sha256(raw).hexdigest()+'.png')).resolve()
                if not path.exists():
                    temp=path.with_name(path.stem+'.'+uuid4().hex+'.tmp');temp.write_bytes(raw);os.replace(temp,path)
                fragments.append(Fragment('VISUAL_PAGE: 旧Word内嵌原始扫描图（物理页码未知）',bbox_json=json.dumps({'visual':True,'image_path':str(path),'source_name':source_name,'embedded_image_index':images,**location,'physical_page_number_known':False})))
    if not fragments:warnings.append('LEGACY_DOC_EMPTY' if successful else 'LEGACY_DOC_CONVERSION_FAILED' if converters else 'LEGACY_DOC_CONVERTER_UNAVAILABLE')
    if padding:warnings.append('LEGACY_DOC_TRAILING_SECTOR_PADDING')
    return ParseResult(fragments,warnings=warnings,metrics={'converter':converter,'converted_bytes':converted_bytes,
        'temporary_zero_padding_bytes':padding,'original_source_bytes_preserved':True,'ocr_pages':images,**ocr_metrics})
