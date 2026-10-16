from types import SimpleNamespace
import pymupdf as fitz
from app.parsers.pdf import table_cells_without_watermarks

def test_rotated_watermark_is_not_a_product_name():
 with fitz.open() as doc:
  page=doc.new_page(width=400,height=250)
  page.insert_text((40,85),'DeviceAlpha',fontsize=12)
  page.insert_text((40,100),'STAMP',fontsize=22,morph=(fitz.Point(40,100),fitz.Matrix(45)),color=(.7,.7,.7))
  table=SimpleNamespace(rows=[SimpleNamespace(cells=[(20,30,220,160)])])
  cells,count=table_cells_without_watermarks(page,table)
  assert 'DeviceAlpha' in cells[0][0] and 'STAMP' not in cells[0][0] and count>0
