import io
import json
import stat
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.database import Base
from app.extraction.contracts import Extraction, strict_schema
from app.extraction.normalizer import money_fen, quantity
from app.extraction.validator import EvidenceError, validate_extraction
from app.models import (Award, BidParticipation, DatasetBatch, DocumentFragment,
                        IngestionJob, LineItem, Organization, ProcurementPackage, Project)
from app.parsers.archive import detect_kind, walk_archive
from app.parsers.docx import parse_docx
from app.parsers.html import parse_html
from app.parsers.pdf import parse_pdf
from app.parsers.registry import parse_document
from app.parsers.spreadsheet import parse_spreadsheet
from app.services.analytics import common_purchasers, joint_bids, supplier_co_bidders
from app.services.archives import ArchiveValidationError, inspect_outer_archive
from app.services.export_xlsx import HEADERS, amount_wan, export_workbook
from app.worker import claim_job


@pytest.mark.parametrize('raw,unit,expected',[
    ('￥1,234.56元',None,123456),('1.234567万元',None,1234567),('0.000001万元',None,1),
    ('9.995','元',1000),('35%',None,None),('下浮10%',None,None),('5折',None,None),
    ('200',None,None),('1;2元',None,None),('-5元',None,None),('3亿元',None,30000000000),
])
def test_decimal_money(raw,unit,expected):
    assert money_fen(raw,unit)==expected


def test_quantity_preserves_decimal_units():
    assert quantity('2.50平方米')==('2.50','平方米')
    assert quantity('4套；5套')==(None,None)


def makezip(entries):
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for n,d in entries.items():z.writestr(n,d)
    return data.getvalue()


def test_magic_masquerade_and_nested_budget():
    settings=Settings()
    assert detect_kind(b'<!DOCTYPE html><html>error</html>','fake.zip')=='html'
    assert detect_kind(b'{"error":true}','fake.pdf')=='unsupported_format'
    data=makezip({'a.zip':makezip({'ok.html':b'<html>ok</html>'})})
    leaves=list(walk_archive(data,settings))
    assert [(l.name,l.kind) for l in leaves]==[('a.zip/ok.html','html')]
    unsafe=makezip({'../escape.pdf':b'%PDF-1.0'})
    assert list(walk_archive(unsafe,settings))[0].kind=='invalid_archive'


def test_archive_symlink_and_encryption_guard(tmp_path):
    path=tmp_path/'bad.zip'
    with zipfile.ZipFile(path,'w') as z:
        f=zipfile.ZipInfo('t20260101_1.html');f.create_system=3;f.external_attr=(stat.S_IFLNK|0o777)<<16
        z.writestr(f,'/etc/passwd')
    with pytest.raises(ArchiveValidationError):inspect_outer_archive(path,kind='html')


def test_html_rowspan_and_provenance():
    r=parse_html('<html><head><title>采购结果</title></head><body><script>坏</script><table><tr><td rowspan="2">第一包</td><td>品牌</td></tr><tr><td>华为</td></tr></table></body></html>'.encode())
    assert any(f.text=='第一包 | 华为' and f.row_no==1 and f.dom_path for f in r.fragments)
    assert not any('坏' in f.text for f in r.fragments)


def test_metadata_survives_large_attachment_cropping():
    from app.extraction.candidate_locator import locate_candidates
    from app.models import SourceDocument
    docs={1:SourceDocument(id=1,kind='html',filename='notice.html'),2:SourceDocument(id=2,kind='pdf',filename='附件.pdf')}
    fs=[DocumentFragment(id=1,document_id=1,text='采购单位 | 真实单位',table_no=0),
        DocumentFragment(id=2,document_id=2,text='中标成交供应商' * 500)]
    text,ids,cropped=locate_candidates(fs,docs,500)
    assert 1 in ids and '真实单位' in text and cropped


def test_actual_official_html_fixture():
    path=Path(__file__).parent/'fixtures/official-html.zip'
    with zipfile.ZipFile(path) as z:
        parsed=parse_html(z.read(z.namelist()[0]))
    assert any('采购单位' in f.text for f in parsed.fragments)
    assert any(f.table_no is not None and f.dom_path for f in parsed.fragments)


def test_actual_official_image_ocr():
    from app.parsers.image import parse_image
    with zipfile.ZipFile(Path(__file__).parent/'fixtures/official-image.zip') as z:
        r=parse_image(z.read(z.namelist()[0]))
    assert r.metrics['ocr_pages']==1
    assert any('企业' in f.text for f in r.fragments)
    assert all(isinstance(json.loads(f.bbox_json),list) for f in r.fragments)


def test_scanned_pdf_creates_traceable_visual_evidence(tmp_path):
    import pymupdf
    from app.extraction.validator import is_visual
    with zipfile.ZipFile(Path(__file__).parent/'fixtures/official-image.zip') as z:
        image=z.read(z.namelist()[0])
    doc=pymupdf.open();page=doc.new_page();page.insert_image(page.rect,stream=image)
    raw=doc.tobytes();doc.close()
    settings=Settings(cache_dir=tmp_path,vision_enabled=True)
    result=parse_document(raw,'成交报价明细.pdf',settings,1)
    visual=[f for f in result.fragments if is_visual(f)]
    assert len(visual)==1 and visual[0].page_no==1
    path=Path(json.loads(visual[0].bbox_json)['image_path'])
    assert tmp_path in path.parents and path.read_bytes().startswith(b'\x89PNG')


def test_visual_evidence_api_returns_image_without_server_path(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.database import get_db
    from app.api.routes import resources
    from app.models import SourceDocument
    factory=setup_db(tmp_path)
    path=tmp_path/'page.png'
    with zipfile.ZipFile(Path(__file__).parent/'fixtures/official-image.zip') as z:path.write_bytes(z.read(z.namelist()[0]))
    with factory() as db:
        batch=DatasetBatch(name='visual');db.add(batch);db.flush()
        document=SourceDocument(batch_id=batch.id,source_uuid='t20260101_1',kind='pdf',filename='scan.pdf',sha256='0'*64,size=1)
        db.add(document);db.flush()
        fragment=DocumentFragment(document_id=document.id,text='VISUAL_PAGE',page_no=1,
            bbox_json=json.dumps({'visual':True,'image_path':str(path),'source_name':'scan.pdf'}))
        db.add(fragment);db.commit();fid=fragment.id
    def override():
        with factory() as db:yield db
    app.dependency_overrides[get_db]=override
    monkeypatch.setattr(resources,'get_settings',lambda:Settings(cache_dir=tmp_path))
    try:
        client=TestClient(app);r=client.get(f'/api/v1/evidence/{fid}')
        assert r.status_code==200 and str(tmp_path) not in r.text
        image=client.get(r.json()['image_url'])
        assert image.status_code==200 and image.content==path.read_bytes()
    finally:app.dependency_overrides.clear()


def test_visual_cache_relocation_stays_inside_its_root(tmp_path):
    from app.parsers.registry import resolve_visual_path
    destination=tmp_path/'2/images/page.png';destination.parent.mkdir(parents=True);destination.write_bytes(b'PNG')
    assert resolve_visual_path({'image_path':'/old/volume/2/images/page.png'},tmp_path,2)==destination
    outside=tmp_path.parent/'outside.png';outside.write_bytes(b'private')
    assert resolve_visual_path({'image_path':str(outside)},tmp_path,2) is None


def test_docx_and_spreadsheet_read_only():
    from docx import Document
    doc=Document();doc.add_paragraph('中标结果');t=doc.add_table(rows=1,cols=2)
    t.cell(0,0).text='供应商';t.cell(0,1).text='测试公司'
    b=io.BytesIO();doc.save(b);r=parse_docx(b.getvalue())
    assert [f.text for f in r.fragments]==['中标结果','供应商 | 测试公司']
    w=Workbook();w.active.append(['名称',123,None]);b=io.BytesIO();w.save(b)
    r=parse_spreadsheet(b.getvalue())
    assert r.fragments[0].text=='名称 | 123 | '


def test_pdf_text_and_invalid_magic(tmp_path):
    import pymupdf
    d=pymupdf.open();p=d.new_page();p.insert_text((30,30),'Tender result: supplier A, 120 yuan')
    raw=d.tobytes();d.close()
    r=parse_pdf(raw,Settings(ocr_enabled=False))
    assert r.fragments[0].page_no==1 and '120' in r.fragments[0].text
    with pytest.raises(ValueError):parse_pdf(b'<html>not pdf</html>',Settings())


def test_parse_cache_is_scoped_and_versioned(tmp_path):
    s=Settings(cache_dir=tmp_path)
    data=b'<html><p>test</p></html>'
    assert not parse_document(data,'a.html',s,1).metrics['cache_hit']
    assert parse_document(data,'a.html',s,1).metrics['cache_hit']
    assert not parse_document(data,'a.html',s,2).metrics['cache_hit']


def extraction():
    return Extraction.model_validate({'project_name':'项目A','purchaser':'采购单位A','packages':[
        {'key':'未分包','evidence_ids':[1], 'awards':[{'supplier':'公司A','evidence_ids':[1]}],
         'items':[{'name':'服务器','quantity_raw':'2台','evidence_ids':[1]}]}]})


def test_grounding_nulls_and_framework_quarantine():
    f=DocumentFragment(id=1,document_id=1,text='项目A 采购单位A 公司A 服务器 2台')
    r=extraction();r.packages[0].items[0].brand='幻觉品牌'
    r,w=validate_extraction(r,[f]);assert r.packages[0].items[0].brand is None
    assert 'UNGROUNDED_BRAND' in w
    r=extraction();r.notice_type='framework';r,w=validate_extraction(r,[f])
    assert not r.packages[0].awards and r.packages[0].items[0].record_type=='framework'
    r=extraction();r.packages[0].items[0].evidence_ids=[999]
    with pytest.raises(EvidenceError):validate_extraction(r,[f])


def test_strict_schema():
    s=strict_schema()
    for v in [s]+list(s['$defs'].values()):
        if v.get('type')=='object':
            assert set(v['required'])==set(v['properties']) and v['additionalProperties'] is False


def test_unsupported_numeric_fields_are_quarantined():
    r=extraction();r.packages[0].items[0].unit_price_raw='999'
    r.packages[0].items[0].amount_unit='元'
    f=DocumentFragment(id=1,document_id=1,text='项目A 采购单位A 公司A 服务器 2台')
    r,w=validate_extraction(r,[f])
    assert r.packages[0].items[0].unit_price_raw is None and 'UNGROUNDED_UNIT_PRICE_RAW' in w


def test_ocr_wrapped_cells_support_a_name_without_crossing_columns():
    from app.extraction.validator import supporting_text
    from app.extraction.normalizer import normalized_text
    a=DocumentFragment(id=1,document_id=1,page_no=1,text='存储主机设备 | 厂家 | H520-G30',
        bbox_json=json.dumps([[[10,10],[90,10],[90,30],[10,30]],[[100,10],[180,10],[180,30],[100,30]],[[200,10],[270,10],[270,30],[200,30]]]))
    b=DocumentFragment(id=2,document_id=1,page_no=1,text='(国产) | 有限公司',
        bbox_json=json.dumps([[[20,35],[70,35],[70,55],[20,55]],[[110,35],[170,35],[170,55],[110,55]]]))
    text=normalized_text(supporting_text([a,b]))
    assert normalized_text('存储主机设备（国产）') in text
    assert '存储主机设备有限公司' not in text


def setup_db(tmp_path):
    engine=create_engine('sqlite:///'+str(tmp_path/'test.db'))
    Base.metadata.create_all(engine);return sessionmaker(engine,expire_on_commit=False)


def test_worker_claim_lease_and_single_writer(tmp_path):
    factory=setup_db(tmp_path)
    with factory() as db:
        b=DatasetBatch(name='batch');db.add(b);db.flush()
        db.add_all([IngestionJob(batch_id=b.id),IngestionJob(batch_id=b.id)]);db.commit()
    job=claim_job(factory,Settings());assert job
    assert claim_job(factory,Settings()) is None
    from datetime import datetime,timezone,timedelta
    with factory() as db:
        j=db.get(IngestionJob,job[0]);j.heartbeat_at=datetime.now(timezone.utc)-timedelta(hours=1);db.commit()
    recovered=claim_job(factory,Settings());assert recovered[0]==job[0] and recovered[1]!=job[1]


def test_source_checkpoints_resume_and_ocr_does_not_block_other_writers(tmp_path,monkeypatch):
    from app.models import SourceDocument
    from app.services import ingestion
    factory=setup_db(tmp_path);s=Settings(cache_dir=tmp_path/'cache')
    original=ingestion.parse_document
    def parse_with_concurrent_upload(*args,**kwargs):
        with factory() as other:
            other.add(DatasetBatch(name='concurrent upload'));other.commit()
        return original(*args,**kwargs)
    monkeypatch.setattr(ingestion,'parse_document',parse_with_concurrent_upload)
    with factory() as db:
        batch=DatasetBatch(name='resume');db.add(batch);db.commit()
        html='<html><table><tr><td>采购单位</td><td>测试单位</td></tr></table></html>'.encode()
        # Simulate a restart after the primary source committed but before attachments.
        ingestion.prepare_announcement(db,s,batch.id,'t20260101_1',html)
        initial_ids=list(db.scalars(select(DocumentFragment.id)))
        db.commit()
        attachments=makezip({'extra.html':'<html><p>中标供应商：公司A</p></html>'.encode()})
        ingestion.prepare_announcement(db,s,batch.id,'t20260101_1',html,attachments)
        assert db.scalar(select(func.count()).select_from(SourceDocument).where(SourceDocument.batch_id==batch.id))==2
        assert set(initial_ids).issubset(db.scalars(select(DocumentFragment.id)))


def test_export_official_headers_precision_nulls_and_literal_names(tmp_path):
    factory=setup_db(tmp_path)
    with factory() as db:
        b=DatasetBatch(name='b');db.add(b);db.flush()
        org=Organization(batch_id=b.id,canonical_name='=company',org_type='supplier');db.add(org);db.flush()
        p=Project(batch_id=b.id,source_uuid='t20260101_1',raw_name='项目',purchaser_org_id=org.id);db.add(p);db.flush()
        pack=ProcurementPackage(project_id=p.id,package_key='未分包');db.add(pack);db.flush()
        db.add(Award(package_id=pack.id,supplier_org_id=org.id,amount_fen=94535000))
        db.add(LineItem(package_id=pack.id,raw_name='产品（核心产品）',unit_price_fen=1,quantity_raw='0.5平方米'))
        db.commit();raw=export_workbook(db,b.id)
        w=load_workbook(io.BytesIO(raw),data_only=False)
        assert w.sheetnames==list(HEADERS)
        for sheet in w:assert [c.value for c in sheet[1]]==HEADERS[sheet.title]
        assert w['总表']['G2'].data_type=='s' and w['总表']['G2'].value=='=company'
        assert w['总表']['H2'].value==94.54
        assert w['标的表']['I2'].value==.000001 and w['标的表']['J2'].value is None
        assert w['标的表']['H2'].value=='0.5平方米'
        template=Path(__file__).resolve().parents[2]/'输出标准样例表.xlsx'
        if not template.exists():template=Path(__file__).parent/'fixtures/output-standard.xlsx'
        reference=load_workbook(template,data_only=True)
        for sheet in reference:assert [c.value for c in sheet[1]]==HEADERS[sheet.title]


def test_large_export_does_not_rescan_worksheet_dimensions_for_each_record(tmp_path,monkeypatch):
    from openpyxl.worksheet.worksheet import Worksheet
    factory=setup_db(tmp_path);reads={'max_row':0,'max_column':0}
    for key in reads:
        getter=getattr(Worksheet,key).fget
        def read(sheet,getter=getter,key=key):
            reads[key]+=1;return getter(sheet)
        monkeypatch.setattr(Worksheet,key,property(read))
    with factory() as db:
        b=DatasetBatch(name='full-size export');db.add(b);db.flush()
        project=Project(batch_id=b.id,source_uuid='t20260101_1',raw_name='项目');db.add(project);db.flush()
        package=ProcurementPackage(project_id=project.id,package_key='1');db.add(package);db.flush()
        db.add_all([LineItem(package_id=package.id,raw_name=f'产品{i}') for i in range(1000)]);db.commit()
        raw=export_workbook(db,b.id)
    assert sum(reads.values())<20,reads
    book=load_workbook(io.BytesIO(raw));assert book['标的表']['A1001'].value==1000
    assert book['标的表']['D1001'].value=='产品999'


def test_official_line_prices_keep_subcent_and_multi_decimal_precision(tmp_path):
    from decimal import Decimal
    from app.extraction.normalizer import money_yuan
    assert money_yuan('0.000000000001元')==Decimal('0.000000000001')
    factory=setup_db(tmp_path)
    with factory() as db:
        b=DatasetBatch(name='precision');db.add(b);db.flush()
        p=Project(batch_id=b.id,source_uuid='t20260101_1',raw_name='精度');db.add(p);db.flush()
        k=ProcurementPackage(project_id=p.id,package_key='1');db.add(k);db.flush()
        db.add(LineItem(package_id=k.id,raw_name='产品',unit_price_fen=0,unit_price_raw='0.000000000001元',price_amount_unit='元',total_price_fen=1339286,amount_raw='13392.857143元'))
        db.commit();raw=export_workbook(db,b.id)
    book=load_workbook(io.BytesIO(raw));sheet=book['标的表']
    assert sheet['I2'].value==1e-16
    assert abs(Decimal(str(sheet['J2'].value))-Decimal('1.3392857143'))<Decimal('1e-14')
    assert sheet['I2'].number_format.count('#')>=16


def test_consortium_amount_is_not_double_counted(tmp_path):
    factory=setup_db(tmp_path)
    with factory() as db:
        b=DatasetBatch(name='b');db.add(b);db.flush()
        orgs=[Organization(batch_id=b.id,canonical_name=n) for n in ['采购人','联合体A','联合体B']]
        db.add_all(orgs);db.flush()
        p=Project(batch_id=b.id,source_uuid='t20260101_1',raw_name='项目',purchaser_org_id=orgs[0].id);db.add(p);db.flush()
        pack=ProcurementPackage(project_id=p.id,package_key='1');db.add(pack);db.flush()
        for org in orgs[1:]:
            db.add(Award(package_id=pack.id,supplier_org_id=org.id,amount_fen=123400,is_joint=True,amount_scope='package'))
            db.add(BidParticipation(package_id=pack.id,bidder_org_id=org.id,result='winner'))
        db.commit();ids=[o.id for o in orgs[1:]]
        assert joint_bids(db,batch_id=b.id,supplier_ids=ids)['data']['award_amount_fen']==123400
        assert common_purchasers(db,batch_id=b.id,supplier_ids=ids)['data'][0]['selected_supplier_amount_fen']==123400
        assert supplier_co_bidders(db,batch_id=b.id,supplier_id=ids[0])['data']['top_co_bidders'][0]['related_award_amount_fen']==123400
        p.purchaser_org_id=None;db.commit()
        assert common_purchasers(db,batch_id=b.id,supplier_ids=ids)['data']==[]
        assert joint_bids(db,batch_id=b.id,supplier_ids=ids)['data']['items'][0]['purchaser_name'] is None


def test_model_repairs_invalid_evidence_before_caching(tmp_path,monkeypatch):
    from app.extraction.llm_client import LLMClient
    from app.extraction import llm_client
    monkeypatch.setattr(llm_client.time,'sleep',lambda _:None)
    s=Settings(cache_dir=tmp_path,model_provider='codex_cli',model_name='gpt-5.6-luna',
               model_version='alias',model_parameter_scale='undisclosed',model_base_url='codex://cli')
    client=LLMClient(s);calls=[]
    valid=extraction();bad=valid.model_copy(deep=True);bad.packages[0].evidence_ids=[999]
    def generate(prompt):
        calls.append(prompt)
        return (bad if len(calls)==1 else valid).model_dump_json(),{}
    monkeypatch.setattr(client,'_codex',generate)
    f=DocumentFragment(id=1,document_id=1,text='项目A 采购单位A 公司A 服务器 2台')
    result,metrics=client.extract('source',1,[f])
    assert metrics['attempts']==2 and 'INVALID_EVIDENCE_REFERENCE' in calls[1]
    result,metrics=client.extract('source',1,[f]);assert metrics['cache_hit'] and len(calls)==2
