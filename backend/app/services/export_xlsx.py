import io
from decimal import Decimal, ROUND_HALF_UP

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy import select

from app.models import (Award, BidParticipation, LineItem, Organization,
                        ProcurementPackage, Project)
from app.extraction.normalizer import money_yuan

HEADERS = {
    "总表": ["序号", "URL", "UUID", "标段/合同包", "项目名称", "采购单位", "中标供应商", "中标金额"],
    "标的表": ["序号", "UUID", "标段/合同包", "产品服务名称", "品目", "品牌", "规格型号", "数量", "单价", "总价", "类别"],
    "投标人表": ["序号", "UUID", "标段/合同包", "名称", "类别", "通过审查", "报价（万元）", "得分", "未中标原因"],
}


def amount_wan(fen, two=False):
    if fen is None: return None
    value = Decimal(fen) / Decimal(1000000)
    return float(value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP) if two else value)


def precise_wan(raw,unit,fallback_fen):
    value=money_yuan(raw,unit)
    return float(value/Decimal(10000)) if value is not None else amount_wan(fallback_fen)


def export_workbook(db, batch_id):
    workbook = Workbook(); workbook.remove(workbook.active)
    for name, headers in HEADERS.items():
        sheet = workbook.create_sheet(name); sheet.append(headers); sheet.freeze_panes = "A2"
        required = {"总表": range(3,9), "标的表": range(2,11), "投标人表": range(2,8)}[name]
        for cell in sheet[1]:
            cell.font = Font(name="微软雅黑", color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="1F4E79" if cell.column in required else "808080")
        for col in range(1, len(headers) + 1):
            from openpyxl.utils import get_column_letter
            sheet.column_dimensions[get_column_letter(col)].width = 24 if col < 4 else 36
    orgs = dict(db.execute(select(Organization.id, Organization.canonical_name).where(Organization.batch_id == batch_id)).all())
    projects = {p.id: p for p in db.scalars(select(Project).where(Project.batch_id == batch_id))}
    packages = {p.id: p for p in db.scalars(select(ProcurementPackage).where(ProcurementPackage.project_id.in_(projects)).order_by(ProcurementPackage.id))}
    next_row={name:2 for name in HEADERS}
    def append(sheet_name, values):
        sheet = workbook[sheet_name];row=next_row[sheet_name];record=[row-1]+values
        sheet.append(record);next_row[sheet_name]+=1
        # Force literal strings. Untrusted names must never become spreadsheet formulas.
        # Worksheet.max_row/max_column scan every allocated cell. Calling them
        # per appended row made full-data exports quadratic.
        for col,value in enumerate(record,1):
            if isinstance(value,str):sheet.cell(row,col).data_type='s'
    for award in db.scalars(select(Award).where(Award.package_id.in_(packages)).order_by(Award.id)):
        package = packages[award.package_id]; project = projects[package.project_id]
        if package.status != "awarded" or project.notice_type != "award": continue
        append("总表", [None, project.source_uuid, package.raw_name or package.package_key, project.raw_name,
                       orgs.get(project.purchaser_org_id), orgs.get(award.supplier_org_id), amount_wan(award.amount_fen, True)])
    for item in db.scalars(select(LineItem).where(LineItem.package_id.in_(packages), LineItem.record_type == "actual_award").order_by(LineItem.id)):
        package = packages[item.package_id]; project = projects[package.project_id]
        if package.status != "awarded" or project.notice_type != "award": continue
        append("标的表", [project.source_uuid, package.raw_name or package.package_key, item.raw_name,
            item.category, item.brand_raw, item.model_raw, item.quantity_raw,
            precise_wan(item.unit_price_raw,item.price_amount_unit,item.unit_price_fen),
            precise_wan(item.amount_raw,item.price_amount_unit,item.total_price_fen), "实际成交"])
    for bid in db.scalars(select(BidParticipation).where(BidParticipation.package_id.in_(packages)).order_by(BidParticipation.id)):
        package = packages[bid.package_id]; project = projects[package.project_id]
        append("投标人表", [project.source_uuid, package.raw_name or package.package_key, orgs.get(bid.bidder_org_id),
            {"winner": "中标人", "disqualified": "其他"}.get(bid.result, "参与人"),
            None if bid.review_status == "winner_inferred_participation" else bid.review_status,
            amount_wan(bid.bid_amount_fen, True), bid.score, None])
    for sheet in workbook:
        sheet.auto_filter.ref = sheet.dimensions
        monetary = [8] if sheet.title == "总表" else [9, 10] if sheet.title == "标的表" else [7]
        for row in sheet.iter_rows(min_row=2):
            for col in monetary:
                row[col-1].number_format = "0.00" if sheet.title != "标的表" else "0.############################"
    output = io.BytesIO(); workbook.save(output); return output.getvalue()
