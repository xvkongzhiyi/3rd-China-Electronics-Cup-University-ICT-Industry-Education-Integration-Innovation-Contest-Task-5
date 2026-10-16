"""Build reviewed references exclusively from original HTML/attachments, before predictions.

This is an assistant-reviewed self-test reference, not organizer-provided gold.
Run once. Corrections require a new version and an explicit correction log.
"""
from pathlib import Path
from decimal import Decimal,ROUND_HALF_UP
from datetime import datetime,timezone
import json,re,hashlib

ROOT=Path(__file__).resolve().parents[1]/'artifacts/quality-eval-v1'
tables=json.loads((ROOT/'original-html-tables.json').read_text(encoding='utf-8'))
manifest=json.loads((ROOT/'input-manifest.json').read_text(encoding='utf-8'))
inventory=json.loads((ROOT/'source-inventory.json').read_text(encoding='utf-8'))
def tab(uid,n):return next(t['rows'] for t in tables[uid] if t['table']==n)
def amount(s):return int((Decimal(str(s).replace(',',''))*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
def qty(s):
 m=re.match(r'([\d,，.]+)\s*(.*)',s);return str(Decimal(m[1].replace(',','').replace('，','')).normalize()),m[2].strip('()（）')
def item(uid,pkg,row,table,**values):
 return {'uuid':uid,'package':str(pkg),'source':f'{uid}.html table[{table}] row[{row}]',
         'name':None,'category':None,'brand':None,'model':None,'quantity':None,'unit':None,
         'unit_price_fen':None,'total_price_fen':None,'record_type':'actual_award',
         'excluded_fields':[],**values}
def goods(uid,n,pkg=1,name_col=2,brand_col=3,model_col=4,qty_col=5,price_col=6):
 out=[]
 for i,r in enumerate(tab(uid,n)[1:],1):
  q,u=qty(r[qty_col]);out.append(item(uid,pkg,i,n,name=r[name_col],category=r[1],brand=r[brand_col],
    model=None if r[model_col] in ('','/','无') else r[model_col],quantity=q,unit=u,
    unit_price_fen=amount(r[price_col]) if len(r)>price_col else None,
    total_price_fen=amount(r[price_col+1]) if len(r)>price_col+1 else None))
 return out

meta={
 't20260706_26881676':('青岛工程职业学院',[(1,'深圳市德立天科技有限公司','498000')],[(1,4)],'actual'),
 't20260710_26912558':('广州市越秀区卫生健康局',[(1,'宁波金唐软件有限公司','1359600')],[(1,4)],'actual'),
 't20260804_27071703':('济南工程职业技术学院',[(1,'南京超星数图信息技术有限公司','498000')],[(1,4)],'actual'),
 't20260804_27071783':('济南市槐荫区档案馆',[(1,'上海泰宇信息技术股份有限公司','399000')],[(1,4)],'actual'),
 't20260509_26538074':('北京市朝阳区教育数智化发展中心',[(1,'北京中电裕华工程科技有限公司','878000'),(2,'中通建设股份有限公司','623000'),(3,'北京联诚合创信息技术有限公司','453700')],[],'unnamed_items'),
 't20260609_26716825':('广东省生态环境监测中心（省中心本部）',[(1,'中通服建设有限公司','3210800')],[(1,5)],'actual'),
 't20260804_27068150':('湛江市公安局',[(1,'广东瑞普科技股份有限公司',None)],[(1,4)],'discount_only'),
 't20260603_26681728':('揭阳捷和职业技术学校',[(1,'揭阳市捷新科技有限公司','822000.68'),(2,'广州众智职业教育咨询有限公司','265000')],[(1,8),(2,9)],'actual'),
 't20260601_26667066':('山东省体育彩票管理中心机关',[(1,'北京英特达系统技术有限公司',None),(2,'青岛海石商用科技股份有限公司',None)],[(1,5),(2,6)],'unit_price_only'),
 't20260706_26881757':('空天信息大学(筹)',[(1,'山东瀚峰装饰工程有限公司','194440')],[(1,3)],'actual'),
 't20260806_27088818':('济南工程职业技术学院',[(1,'山东亿维信息技术有限公司','459900')],[(1,4)],'actual'),
 't20260702_26859651':('佛山市自然资源局',[(1,'广东佛山地质工程勘察院','2482000')],[(1,4)],'actual'),
}
projects=[];awards=[];bids=[];items=[];special=[]
for uid in manifest['uuids']:
 buyer,ws,bidtables,scope=meta[uid]
 projects.append({'uuid':uid,'name':tab(uid,0)[1][1],'purchaser':buyer,'scope':scope,'source':f'{uid}.html 公告及采购人信息'})
 for p,w,a in ws:
  awards.append({'uuid':uid,'package':str(p),'supplier':w,'amount_fen':amount(a) if a is not None else None,
    'amount_scorable':a is not None,'source':f'{uid}.html 三、采购结果；北京包号依据八、其他补充事宜'})
 for p,n in bidtables:
  for i,r in enumerate(tab(uid,n)[1:],1):
   # Qingdao table includes a sequence number; other review tables begin with supplier.
   name=r[1] if uid=='t20260706_26881676' else r[0]
   bids.append({'uuid':uid,'package':str(p),'bidder':name,'source':f'{uid}.html table[{n}] row[{i}]'})

uid='t20260706_26881676'
for i,r in enumerate(tab(uid,3)[1:],1):
 q,u=qty(r[5]);items.append(item(uid,1,i,3,name=r[1],brand=r[2],model=r[4],quantity=q,unit=u,
  unit_price_fen=amount(r[6]),total_price_fen=amount(r[6]),
  note='单台金额；数量为1，单价与明细报价同额。品目原文未填，不从分包名推断。'))

uid='t20260710_26912558'
prices={'居民健康档案首页改造':73200,'电子健康档案开放改造':139200,'多病共管功能改造':172800,
 '老年人分级分类功能新增':162000,'健康档案事中质控功能新增':180000,'房颤管理功能新增':146400,
 '越秀区社区通家庭医生签约服务对接改造':96000,'与广州市卫生健康大数据中台对接改造':160800,
 '居民健康档案数据协同功能新增':180000,'刷脸设备广州医保个账支付对接改造':49200}
for i,r in enumerate(tab(uid,2)[1:],1):
 items.append(item(uid,1,i,2,name=r[2],category=r[1],quantity='1',unit='项',
   unit_price_fen=amount(prices[r[2]]),total_price_fen=amount(prices[r[2]]),
   attachment_source='0.pdf p1-2 分项报价表（数量/单价/总价）'))

for uid,price in [('t20260804_27071703',498000),('t20260804_27071783',399000)]:
 r=tab(uid,2)[1];items.append(item(uid,1,1,2,name=r[3],category=r[1],quantity='1',unit='项',
  unit_price_fen=amount(price),total_price_fen=amount(price),
  attachment_source=('2.pdf' if price==498000 else '4.pdf')+' p1 最终报价；档案项目早期399987报价已被399000替代'))

uid='t20260609_26716825';items+=goods(uid,2)
r=tab(uid,3)[1];items.append(item(uid,1,1,3,name=r[2],category=r[1],quantity='1',unit='项',unit_price_fen=amount(410000),total_price_fen=amount(410000),attachment_source='1.pdf p2'))

uid='t20260603_26681728';items+=goods(uid,3)+goods(uid,6,2)
service_prices={'1-40':('1','项',9000,9000),'1-54':('60','套',60,3600),'1-56':('200','件',30,6000),
 '1-39':('1','项',12250,12250),'1-55':('120','平方米',40,4800),'1-57':('40','工',400,16000)}
for n in (4,5):
 for i,r in enumerate(tab(uid,n)[1:],1):
  q,u,p,t=service_prices[r[0]];items.append(item(uid,1,i,n,name=r[2],category=r[1],quantity=q,unit=u,unit_price_fen=amount(p),total_price_fen=amount(t),attachment_source='2.pdf p3-5'))

uid='t20260706_26881757';curtains=goods(uid,2)
# Source image quotes are annotated as subject to a proportional final-price reduction;
# no final per-line monetary amount is disclosed. HTML quantities are rounded relative to images.
qalt={'阳光面料卷帘1':'440.9','阳光面料卷帘2':'1959.53','玻纤卷帘':'283.25','柔纱帘':'596.2',
 '单层布帘1':'324.04','单层纱帘1':'63.26','单层纱帘2':'281.25','手动铝合金轨道':'1631.27','电动铝合金轨道':'17.66'}
for x in curtains:
 x['excluded_fields']=['unit_price_fen','total_price_fen'];x['quantity_alternatives']=[x['quantity']]+([qalt[x['name']]] if x['name'] in qalt else [])
 x['attachment_source']='2.docx word/media/image1-3.png；数量两种公布口径均接受；最后备注同比例下调至成交价，分项最终价格不评分'
items+=curtains

uid='t20260806_27088818'
for i,r in enumerate(tab(uid,2)[1:],1):
 items.append(item(uid,1,i,2,name=r[3],category=r[1],brand=r[4],model=r[5],quantity=str(Decimal(r[6]).normalize()),unit=r[7],unit_price_fen=amount(r[8]),total_price_fen=amount(r[9]),attachment_source='1.pdf p1-2；报价明细内容为具体条目名称'))

uid='t20260702_26859651'
service={
 '资料收集':(700,20,'人日',14000),'项目工作方案编制':(30000,1,'份',30000),
 '派驻固定技术人员':(180000,1,'人年',180000),'地质灾害监测':(700,540,'人天',378000),
 '地质灾害预警':(700,914,'人天',639800),'地质灾害隐患调查':(700,140,'人天',98000),
 '应急驻守':(700,144,'人天',100800),'应急驻守住宿费':(380,144,'人天',54720),
 '监测、隐患调查与应急驻守差旅费':(100,824,'人天',82400),'车辆使用':(700,322,'人天',225400),
 '地质灾害监测仪器布设':(25000,6,'套',150000),'宣传册':(6,5500,'份',33000),
 '宣传片':(80000,1,'个',80000),'培训讲座与宣传活动':(5000,10,'次',50000),
 '应急演练':(130000,2,'次',260000),'应急物资':(25880,1,'项',25880),
 '报告编制':(60000,1,'套',60000),'项目评审':(20000,1,'次',20000)}
assert sum(v[3] for v in service.values())==2482000
for i,r in enumerate(tab(uid,2)[1:],1):
 p,q,u,t=service[r[2]];items.append(item(uid,1,i,2,name=r[2],category=r[1],quantity=str(q),unit=u,unit_price_fen=amount(p),total_price_fen=amount(t),attachment_source='1.pdf p1-3；车辆使用数量单位按报价表人天保留，尽管文字说明为车次'))

special=[
 {'uuid':'t20260509_26538074','reason':'实际商品名称原文空缺，仅数量1和包金额；3行不做名称/逐项字段主评分。采购人、包号、获奖供应商、金额仍评分；不能从招标需求制造成交细目。','expected_packages':3,'source':'HTML table[2]及其他补充事宜；附件只有招标文件和声明函'},
 {'uuid':'t20260804_27068150','reason':'成交口径为95%折扣率；附件3660000为折扣前计价基数。没有真实结算总额，不按人民币366万元成交评价。无实际成交明细作为主评分；单列不应生成实际成交金额检查。','expected_amount_fen':None,'source':'HTML table[1]、1.pdf p1 价款形式折扣率'},
 {'uuid':'t20260601_26667066','reason':'仅披露中标单价和执行标准单价，未披露实际采购总量；单列计价口径检查，不把单价之和26000/25945元当实际项目总成交额。无完整实际明细进入主评分。','expected_amount_fen':None,'source':'HTML table[1-4]、7.pdf/8.pdf p1'},
]
rules={
 'version':'quality-v1','reference_author':'assistant source review, not official or third-party human gold',
 'population':'frozen 12 of first-pass 100; 2 failed notices naturally sampled; not representative population accuracy',
 'prediction_batch_id':4,'prediction_policy':'use existing first-pass persisted output, no regenerate or tuning on this sample',
 'primary_fields':['name','category','brand','model','quantity','unit_price_fen','total_price_fen'],
 'primary_scope':'all 124 unambiguous actual-award rows in 9 notices; 3 special notices retain project/award/bid evaluation and separate scope checks',
 'string_equality':'NFKC + remove physical whitespace only; retain punctuation, case and wording; no fuzzy matching',
 'row_identity':'uuid + source-grounded package number + exact normalized item name; duplicate groups matched one-to-one by maximal exact field agreement',
 'quantity_equality':'Decimal numeric equality; two published curtain quantities accepted; unit missing or disagreement is also reported separately',
 'money_equality':'integer fen using Decimal half-up; exact, no percentage tolerance; final quote supersedes earlier quote',
 'counting':'nonnull source facts only; correct nulls excluded; wrong values count FP and FN; unsupported nonempty predicted values count FP unless field explicitly excluded; failed notice has all facts FN',
 'bid_scope':'disclosed package-bidder participation only; no prediction of hidden losing bids; names from reviewed result tables',
 'unknown_bid_scope':'Beijing has no disclosed full bidder list; list unscorable, not treated as empty negative',
 'official_score':None,'limitations':['small sample','reference reviewed by assistant, no independent human adjudication','no official gold, tolerance, leaderboard or rank','this run assesses stored Luna xhigh output; no DeepSeek equivalence claim','analytics scenario accuracy not part of this field-extraction self-test'],
}
assert len(items)==124,(len(items),[(k,sum(x['uuid']==k for x in items)) for k in manifest['uuids']])
source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in ROOT.glob('*.html')}
source_hashes.update({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'source-texts').rglob('*.txt')})
result={'frozen_utc':datetime.now(timezone.utc).isoformat(),'rules':rules,'projects':projects,'awards':awards,'bids':bids,'items':items,'special_cases':special,'source_hashes':source_hashes,'attachment_inventory':inventory}
path=ROOT/'reference-v1.json'
if path.exists():raise SystemExit('Reference is frozen: refuse overwrite')
path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
digest=hashlib.sha256(path.read_bytes()).hexdigest()
(ROOT/'reference-v1.sha256').write_text(digest+'  reference-v1.json\n',encoding='ascii')
print(json.dumps({'reference_sha256':digest,'projects':len(projects),'awards':len(awards),'bids':len(bids),'actual_items':len(items),'frozen_utc':result['frozen_utc']},ensure_ascii=False))
