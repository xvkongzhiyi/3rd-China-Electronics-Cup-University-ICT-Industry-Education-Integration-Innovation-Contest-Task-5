"""Reconcile unrounded persisted source prices with real XLSX numeric cells.

This checks conversion/serialization fidelity, not extraction accuracy.
"""
import argparse,json,re,sqlite3
from decimal import Decimal
from pathlib import Path
from openpyxl import load_workbook

p=argparse.ArgumentParser();p.add_argument('--directory',default='full-classified-all');a=p.parse_args()
root=Path(__file__).resolve().parents[1];out=root/'artifacts'/a.directory
db=sqlite3.connect('file:'+str(out/'app.db')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
rows=db.execute("select i.* from line_item i join procurement_package k on k.id=i.package_id join project p on p.id=k.project_id where p.batch_id=10 and i.record_type='actual_award' and k.status='awarded' and p.notice_type='award' order by i.id").fetchall()
book=load_workbook(out/'results.xlsx',data_only=True,read_only=True);actual=list(book['标的表'].iter_rows(min_row=2,values_only=True));assert len(rows)==len(actual)
def source_yuan(raw,unit,fen):
 if not raw:return Decimal(fen)/100 if fen is not None else None
 numbers=re.findall(r'-?[\d,，]+(?:\.\d+)?',raw)
 if len(numbers)!=1 or re.search(r'[%％折]|下浮|费率|优惠率',raw):return Decimal(fen)/100 if fen is not None else None
 currency=next((s for s in ['亿元','万元','元'] if s in raw),unit)
 if currency not in {'元','万元','亿元'}:return Decimal(fen)/100 if fen is not None else None
 return Decimal(numbers[0].replace(',','').replace('，',''))*{'元':1,'万元':10000,'亿元':100000000}[currency]
errors=[];checked=0;precision_needed=0;tiny=0;max_digits=0
for row,exported in zip(rows,actual):
 for field,raw,fen,col in [('unit',row['unit_price_raw'],row['unit_price_fen'],8),('total',row['amount_raw'],row['total_price_fen'],9)]:
  expected=source_yuan(raw,row['price_amount_unit'],fen);observed=exported[col]
  if expected is None:
   if observed is not None:errors.append({'id':row['id'],'field':field,'reason':'unexpected_numeric_cell'})
   continue
  checked+=1;precision_needed+=int(fen is not None and expected!=Decimal(fen)/100);tiny+=int(0<expected<Decimal('.01'))
  expected/=10000
  max_digits=max(max_digits,len(expected.normalize().as_tuple().digits))
  if observed is None or abs(Decimal(str(observed))-expected)>max(abs(expected)*Decimal('1e-14'),Decimal('1e-28')):
   errors.append({'id':row['id'],'field':field,'expected_wan':str(expected),'observed':observed})
book.close();result={'kind':'independent Decimal source-value to XLSX fidelity check, not extraction accuracy','rows':len(rows),'numeric_prices_checked':checked,'prices_requiring_more_than_cent_precision':precision_needed,'nonzero_prices_below_one_cent':tiny,'maximum_source_significant_digits':max_digits,'relative_numeric_tolerance':'1e-14','absolute_numeric_tolerance_wan':'1e-28','passed':not errors,'errors':errors,'official_score':None}
(out/'precision-reconciliation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False));assert result['passed']
