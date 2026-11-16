from pathlib import Path
from types import SimpleNamespace
from app.parsers.legacy import sector_padding_length,parse_legacy_doc
from app.parsers.registry import _parse_identity
from app.core.config import Settings


def source(size=609):
    data=bytearray(size);data[:8]=bytes.fromhex('d0cf11e0a1b11ae1')
    data[26:28]=(3).to_bytes(2,'little');data[28:30]=b'\xfe\xff';data[30:32]=(9).to_bytes(2,'little')
    return bytes(data)


def test_only_valid_cfb_headers_get_bounded_temporary_padding():
    assert sector_padding_length(source())==415
    assert sector_padding_length(source(1024))==0
    assert sector_padding_length(b'not a Word document')==0
    broken=bytearray(source());broken[30:32]=(30).to_bytes(2,'little')
    assert sector_padding_length(bytes(broken))==0


def test_converter_sees_padding_but_original_data_and_text_are_preserved(monkeypatch,tmp_path):
    data=source();original=data;binary=tmp_path/'antiword';binary.touch()
    monkeypatch.setattr('app.parsers.legacy.shutil.which',lambda _:str(binary))
    def run(command,**kwargs):
        temporary=Path(command[-1]).read_bytes()
        assert len(temporary)==1024 and temporary[:len(data)]==data and not any(temporary[len(data):])
        return SimpleNamespace(returncode=0,stdout='公告原文\n\n设备甲'.encode(),stderr=b'')
    monkeypatch.setattr('app.parsers.legacy.subprocess.run',run)
    result=parse_legacy_doc(data)
    assert data==original and [f.text for f in result.fragments]==['公告原文','设备甲']
    assert result.metrics['temporary_zero_padding_bytes']==415
    assert 'LEGACY_DOC_TRAILING_SECTOR_PADDING' in result.warnings


def test_padding_never_makes_a_failed_converter_report_parsed_text(monkeypatch,tmp_path):
    binary=tmp_path/'antiword';binary.touch();monkeypatch.setattr('app.parsers.legacy.shutil.which',lambda _:str(binary))
    monkeypatch.setattr('app.parsers.legacy.subprocess.run',lambda *args,**kwargs:SimpleNamespace(returncode=1,stdout=b'',stderr=b'invalid'))
    result=parse_legacy_doc(source())
    assert not result.fragments and 'LEGACY_DOC_CONVERSION_FAILED' in result.warnings


def test_legacy_cache_versions_cover_fastsave_and_padding():
    import hashlib,json
    settings=Settings();data=source(1024)
    from app.parsers.base import PARSER_VERSION
    components=[PARSER_VERSION,settings.ocr_enabled,settings.max_pdf_pages,settings.max_ocr_pages,settings.vision_enabled,'a.doc' if settings.vision_enabled else None]
    components.append('legacy-fastsave-scan-v2')
    assert _parse_identity(data,'a.doc',settings)[1]==hashlib.sha256(data+json.dumps(components).encode()).hexdigest()
    assert _parse_identity(source(),'a.doc',settings)[1]!=hashlib.sha256(source()+json.dumps(components).encode()).hexdigest()


def test_catdoc_fastsave_fallback_keeps_warning(monkeypatch,tmp_path):
    binary=tmp_path/'converter';binary.touch();monkeypatch.setattr('app.parsers.legacy.shutil.which',lambda _:str(binary))
    calls=[]
    def run(command,**kwargs):
        calls.append(command)
        if len(calls)==1:return SimpleNamespace(returncode=1,stdout=b'',stderr=b'not a Word Document')
        return SimpleNamespace(returncode=0,stdout='采购附件原文'.encode(),stderr=b'fast-saved: some information lost')
    monkeypatch.setattr('app.parsers.legacy.subprocess.run',run)
    result=parse_legacy_doc(source(1024))
    assert [f.text for f in result.fragments]==['采购附件原文']
    assert result.metrics['converter']=='catdoc' and 'LEGACY_DOC_FAST_SAVE_REVIEW' in result.warnings


def test_embedded_scan_ocr_never_invents_a_physical_word_page(monkeypatch,tmp_path):
    import io,json
    from PIL import Image
    from app.parsers.base import Fragment,ParseResult
    raw=io.BytesIO();Image.new('RGB',(800,1100),'white').save(raw,format='PNG')
    data=source(1024)+raw.getvalue();binary=tmp_path/'converter';binary.touch()
    monkeypatch.setattr('app.parsers.legacy.shutil.which',lambda _:str(binary))
    monkeypatch.setattr('app.parsers.legacy.subprocess.run',lambda *args,**kwargs:SimpleNamespace(returncode=0,stdout=b'',stderr=b''))
    monkeypatch.setattr('app.parsers.image.parse_image',lambda raw,page:ParseResult([Fragment('原图中的设备甲',page_no=page)],metrics={'ocr_api_calls':1,'ocr_inference_ms':12,'ocr_prepare_ms':3}))
    settings=SimpleNamespace(ocr_enabled=True,vision_enabled=True,max_ocr_pages=1000)
    result=parse_legacy_doc(data,settings,tmp_path/'images','报价.doc')
    assert result.metrics['ocr_pages']==1 and all(f.page_no is None for f in result.fragments)
    assert result.metrics['ocr_api_calls']==1
    assert result.metrics['ocr_inference_ms']==12
    assert result.metrics['ocr_prepare_ms']==3
    visual=json.loads(result.fragments[-1].bbox_json)
    assert visual['source_byte_offset']==1024 and not visual['physical_page_number_known']
    assert Path(visual['image_path']).is_file() and data[1024:]==raw.getvalue()
