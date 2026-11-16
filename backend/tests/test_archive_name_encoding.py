from types import SimpleNamespace
from app.parsers.archive import decoded_zip_name

def test_gbk_quote_filename_keeps_its_semantic_role():
 name='合同包1：报价明细附件.pdf'
 info=SimpleNamespace(flag_bits=0,filename=name.encode('gb18030').decode('cp437'))
 assert decoded_zip_name(info)==name

def test_utf8_names_are_preserved():
 info=SimpleNamespace(flag_bits=0x800,filename='原始明细.pdf')
 assert decoded_zip_name(info)=='原始明细.pdf'
