"""Read plain text / Word XML / bounded gzip; no external entities or programs."""
import gzip,io,json
from lxml import etree
from .base import Fragment,ParseResult

def parse_text_document(data,kind):
    if kind=='gzip':
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:data=stream.read(16*1024**2+1)
        if len(data)>16*1024**2:raise ValueError('GZIP_BYTES_LIMIT')
    text=None
    for encoding in ['utf-8-sig','gb18030']:
        try:text=data.decode(encoding);break
        except UnicodeDecodeError:pass
    if text is None:return ParseResult(warnings=['TEXT_ENCODING_UNSUPPORTED'])
    if kind=='word_xml':
        root=etree.fromstring(data,etree.XMLParser(resolve_entities=False,no_network=True,recover=False))
        text='\n'.join(''.join(p.itertext()) for p in root.xpath('//*[local-name()="p"]'))
    if kind=='gzip':
        try:
            value=json.loads(text)
            if isinstance(value,dict) and (value.get('success') is False or value.get('successFul') is False):
                return ParseResult(warnings=['SOURCE_DOWNLOAD_ERROR'])
        except ValueError:pass
    return ParseResult([Fragment(text[n:n+6000]) for n in range(0,len(text),6000)])
