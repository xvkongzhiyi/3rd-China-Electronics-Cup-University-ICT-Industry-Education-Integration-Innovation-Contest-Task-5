import gzip
from app.parsers.archive import detect_kind
from app.parsers.text import parse_text_document

def test_html_fragment_disguised_as_word():
 assert detect_kind(b'<div class="WordSection1"><table></table></div>','rank.doc')=='html'

def test_missing_source_download_is_not_a_pdf():
 data=gzip.compress('{"success":false,"message":"下载失败"}'.encode())
 assert detect_kind(data,'quote.pdf')=='gzip'
 assert parse_text_document(data,'gzip').warnings==['SOURCE_DOWNLOAD_ERROR']

def test_word_xml_and_empty_file():
 data=b'<?xml version="1.0"?><word><p>actual text</p></word>'
 assert detect_kind(data,'source.doc')=='word_xml'
 assert parse_text_document(data,'word_xml').fragments[0].text=='actual text'
 assert detect_kind(b'','source.doc')=='empty_file'
