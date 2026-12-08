"""Batch-scoped, parameterized database queries for the ask workspace."""
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import String, and_, case, cast, distinct, exists, func, not_, or_, select
from sqlalchemy.orm import Session

from app.models import Award, BidParticipation, DocumentFragment, LineItem, Organization, ProcurementPackage, ProductSupplier, Project, SourceDocument
from app.services import analytics
from app.services.ask_intent import QueryPlan

Role = Literal["purchaser", "supplier"]
Cell = str | int | None


class Column(BaseModel):
    key: str
    label: str
    kind: Literal["text", "count", "money"] = "text"


class Chart(BaseModel):
    label_key: str
    value_key: str


class Table(BaseModel):
    title: str
    columns: list[Column]
    rows: list[dict[str, Cell]]
    total: int
    chart: Chart | None = None


class Source(BaseModel):
    project_name: str
    source_uuid: str
    filename: str
    evidence_id: int


class AnswerData(BaseModel):
    summary: str
    metric_definition: str
    tables: list[Table] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


def table(title, columns, rows, *, chart=None, total=None) -> Table:
    fields = [Column(key=key, label=label, kind=kind) for key, label, kind in columns]
    values = [dict(zip((column.key for column in fields), row, strict=True)) for row in rows]
    return Table(title=title, columns=fields, rows=values, total=len(values) if total is None else total,
                 chart=Chart(label_key=chart[0], value_key=chart[1]) if chart and values else None)


def _published_day():
    uid = Project.source_uuid
    from_filename = func.substr(uid, 2, 4) + "-" + func.substr(uid, 6, 2) + "-" + func.substr(uid, 8, 2)
    supported = uid.regexp_match(r"^t[0-9]{4}(0[1-9]|1[0-2])(0[1-9]|[12][0-9]|3[01])_")
    return func.coalesce(func.substr(cast(Project.published_at, String), 1, 10), case((supported, from_filename)))


def date_filters(plan: QueryPlan) -> tuple:
    day = _published_day()
    filters = []
    if plan.start:
        filters.append(day >= plan.start.isoformat())
    if plan.end:
        filters.append(day < plan.end.isoformat())
    return tuple(filters)


def subject_activity(batch_id: int, role: Role, *, bidders: bool = True):
    if role == "purchaser":
        return exists(select(Project.id).where(Project.batch_id == batch_id, Project.purchaser_org_id == Organization.id))
    awards = exists(
        select(Award.id).join(ProcurementPackage, Award.package_id == ProcurementPackage.id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(Project.batch_id == batch_id, Award.supplier_org_id == Organization.id)
    )
    if not bidders:
        return awards
    bids = exists(
        select(BidParticipation.id).join(ProcurementPackage, BidParticipation.package_id == ProcurementPackage.id)
        .join(Project, Project.id == ProcurementPackage.project_id)
        .where(Project.batch_id == batch_id, BidParticipation.bidder_org_id == Organization.id)
    )
    return or_(awards, bids)


def _supplier_projects(supplier_id: int, relation=Award):
    org = Award.supplier_org_id if relation is Award else BidParticipation.bidder_org_id
    return exists(select(relation.id).join(ProcurementPackage, relation.package_id == ProcurementPackage.id)
                  .where(ProcurementPackage.project_id == Project.id, org == supplier_id))


def _scope(batch_id: int, plan: QueryPlan, subjects: list[tuple[Organization, Role]]):
    filters = [Project.batch_id == batch_id, *date_filters(plan)]
    for subject, role in subjects:
        filters.append(Project.purchaser_org_id == subject.id if role == "purchaser"
                       else _supplier_projects(subject.id))
    return filters


def _money_text(fen: int | None) -> str:
    if fen is None:
        return "暂无可计算金额"
    sign = "-" if fen < 0 else ""
    whole, remainder = divmod(abs(fen), 100)
    return f"{sign}{whole:,}.{remainder:02d} 元"


def _sources(db: Session, batch_id: int, ids: list[int]) -> list[Source]:
    if not ids:
        return []
    fragments = (select(Project.id, Project.raw_name, Project.source_uuid, func.min(DocumentFragment.id).label("evidence_id"))
                 .join(SourceDocument, and_(SourceDocument.batch_id == Project.batch_id,
                                           SourceDocument.source_uuid == Project.source_uuid))
                 .join(DocumentFragment, DocumentFragment.document_id == SourceDocument.id)
                 .where(Project.batch_id == batch_id, Project.id.in_(ids), SourceDocument.kind == "html",
                        DocumentFragment.text != "")
                 .group_by(Project.id, Project.raw_name, Project.source_uuid).order_by(Project.id).limit(5).subquery())
    rows = db.execute(select(fragments.c.raw_name, fragments.c.source_uuid, SourceDocument.filename, fragments.c.evidence_id)
                      .join(DocumentFragment, DocumentFragment.id == fragments.c.evidence_id)
                      .join(SourceDocument, SourceDocument.id == DocumentFragment.document_id)
                      .order_by(fragments.c.evidence_id))
    return [Source(project_name=name, source_uuid=uid, filename=filename.rsplit("/",1)[-1], evidence_id=evidence)
            for name, uid, filename, evidence in rows]


def _project_examples(db: Session, batch_id: int, filters) -> list[Source]:
    ids = list(db.scalars(select(Project.id).where(*filters).order_by(Project.id).limit(18)))
    return _sources(db, batch_id, ids)


def _linked_sources(db: Session, batch_id: int, ids: list[int]) -> list[Source]:
    if not ids:
        return []
    data = db.execute(
        select(Project.raw_name, Project.source_uuid, SourceDocument.filename, DocumentFragment.id)
        .join(SourceDocument, and_(SourceDocument.batch_id == Project.batch_id,
                                   SourceDocument.source_uuid == Project.source_uuid))
        .join(DocumentFragment, DocumentFragment.document_id == SourceDocument.id)
        .where(Project.batch_id == batch_id, DocumentFragment.id.in_(ids))
        .order_by(DocumentFragment.id).limit(5)
    )
    return [Source(project_name=name, source_uuid=uid, filename=filename.rsplit("/",1)[-1], evidence_id=evidence)
            for name, uid, filename, evidence in data]


def _share():
    return and_(Award.is_joint.is_(True), Award.amount_scope == "package")


def _amount_rows(db: Session, filters, supplier_id: int | None = None):
    statement = (select(ProcurementPackage.id, Project.id, Project.purchaser_org_id, func.substr(_published_day(), 1, 7),
                        ProcurementPackage.award_amount_fen)
                 .join(Project, Project.id == ProcurementPackage.project_id)
                 .where(ProcurementPackage.status == "awarded", *filters))
    rows = db.execute(statement).all()
    values = {}
    for offset in range(0, len(rows), 800):
        chunk = rows[offset:offset+800]
        ids = [row[0] for row in chunk]
        awards = select(Award.package_id, Award.amount_fen).where(Award.package_id.in_(ids), Award.amount_fen.is_not(None))
        if supplier_id:
            for package_id, amount in db.execute(awards.where(Award.supplier_org_id == supplier_id, not_(_share()))):
                values[package_id] = amount
        else:
            values.update({row[0]: row[4] for row in chunk if row[4] is not None})
            observed_ids = set(db.scalars(awards.with_only_columns(Award.package_id).distinct()))
            values.update(analytics._package_totals(db, list(observed_ids - values.keys())))
    return [(project_id, purchaser_id, month, values.get(package_id)) for package_id, project_id, purchaser_id, month, _ in rows]


def _sum_known(values):
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def _aggregation(db, batch_id, plan, subjects, filters):
    intent = plan.intent
    supplier_id = next((subject.id for subject, role in subjects if role == "supplier"), None)
    amount_scope = ("仅计该供应商披露的独立金额，不分摊联合体共享总额" if supplier_id
                    else "仅累计有可计算金额的成交包，联合体共享总额按包计一次")
    date_note = "。日期优先使用公告发布时间，其次为规范公告编号中的日期"
    if intent == "monthly_projects":
        month = func.substr(_published_day(), 1, 7)
        rows = db.execute(select(month, func.count(Project.id)).where(*filters, month.is_not(None))
                          .group_by(month).order_by(month.desc()).limit(plan.limit)).all()
        grid = table("月度项目数", [("month","月份","text"),("count","项目数","count")],
                     reversed(rows), chart=("month","count"))
        return AnswerData(summary=f"查到 {len(rows)} 个有项目记录的月份。" if rows else "当前条件下没有可用于按月统计的项目。",
                          metric_definition="以结构化项目记录逐条计数，缺少可识别公告日期的记录不参与按月统计" + date_note,
                          tables=[grid], sources=_project_examples(db, batch_id, [*filters, month.is_not(None)]))
    project_count = db.scalar(select(func.count(Project.id)).where(*filters)) or 0
    if intent == "project_count":
        return AnswerData(summary=f"符合条件的项目共 {project_count:,} 个。",
                          metric_definition="以当前批次符合范围的结构化项目记录计数" + (date_note if plan.start or plan.end else ""),
                          sources=_project_examples(db, batch_id, filters))
    amounts = _amount_rows(db, filters, supplier_id)
    if intent == "monthly_awards":
        by_month = defaultdict(list)
        for _, _, month, value in amounts:
            if month:
                by_month[month].append(value)
        months = sorted(by_month)[-plan.limit:]
        values = [(month, _sum_known(by_month[month]), sum(v is not None for v in by_month[month])) for month in months]
        grid = table("月度成交金额", [("month","月份","text"),("amount","金额（元）","money"),("count","有金额的成交包","count")],
                     values, chart=("month","amount"))
        return AnswerData(summary=f"查到 {len(months)} 个有成交包记录的月份。" if months else "当前条件下没有可用于按月统计的成交包。",
                          metric_definition=amount_scope + "，缺少可识别公告日期的记录不参与按月统计" + date_note,
                          tables=[grid], sources=_sources(db, batch_id, [r[0] for r in amounts if r[2] in months][:18]))
    total = _sum_known(row[3] for row in amounts)
    visible = sum(row[3] is not None for row in amounts)
    if intent == "award_total":
        return AnswerData(summary=f"已披露成交金额合计为 {_money_text(total)}，共 {visible:,} 个包有可计算金额。"
                                  if total is not None else "当前条件下没有可计算的已披露成交金额。",
                          metric_definition=amount_scope + (date_note if plan.start or plan.end else ""),
                          sources=_sources(db, batch_id, [r[0] for r in amounts if r[3] is not None][:18]))
    grid = table("批次概况", [("projects","项目数","count"),("packages","成交包","count"),
                 ("priced","可计算金额的包","count"),("amount","成交金额（元）","money")],
                 [(project_count,len(amounts),visible,total)])
    return AnswerData(summary=f"当前范围有 {project_count:,} 个项目、{len(amounts):,} 个成交包。",
                      metric_definition=amount_scope, tables=[grid], sources=_project_examples(db, batch_id, filters))


def _lookup(db, batch_id, plan, filters):
    if plan.intent in {"projects", "project_awards"}:
        if plan.term:
            filters.append(Project.raw_name.icontains(plan.term, autoescape=True))
        if plan.intent == "project_awards":
            base = (select(Project.raw_name, ProcurementPackage.package_key, Organization.canonical_name,
                           Award.amount_fen, Award.is_joint, Award.amount_scope, Award.evidence_id, Project.id)
                    .select_from(Award).join(Organization, Organization.id == Award.supplier_org_id)
                    .join(ProcurementPackage, ProcurementPackage.id == Award.package_id)
                    .join(Project, Project.id == ProcurementPackage.project_id)
                    .where(*filters, Organization.batch_id == batch_id, ProcurementPackage.status == "awarded"))
            count = db.scalar(select(func.count()).select_from(base.subquery())) or 0
            rows = db.execute(base.order_by(Project.id, ProcurementPackage.id, Award.id).limit(plan.limit)).all()
            grid = table("项目中标结果", [("name","项目","text"),("package","采购包","text"),
                         ("supplier","中标供应商","text"),("amount","披露金额（元）","money"),("scope","金额口径","text")],
                         [(name, key, supplier, amount, "联合体包共享" if joint and scope == "package" else "披露金额")
                          for name,key,supplier,amount,joint,scope,_,_ in rows], total=count)
            sources = _linked_sources(db, batch_id, [r[6] for r in rows if r[6] is not None])
            found = {s.source_uuid for s in sources}
            sources.extend(s for s in _sources(db,batch_id,[r[7] for r in rows]) if s.source_uuid not in found)
            return AnswerData(summary=f"查到 {count:,} 条符合条件的中标记录。",
                              metric_definition="按项目、采购包与中标供应商列示披露结果，联合体共享包金额会明确标注。",
                              tables=[grid], sources=sources[:5])
        base = (select(Project.raw_name, Organization.canonical_name, Project.source_uuid, Project.id)
                .outerjoin(Organization, Organization.id == Project.purchaser_org_id).where(*filters))
        count = db.scalar(select(func.count()).select_from(base.subquery())) or 0
        data = db.execute(base.order_by(Project.id.desc()).limit(plan.limit)).all()
        grid = table("项目明细", [("name","项目","text"),("purchaser","采购单位","text"),("uid","公告编号","text")],
                     [row[:3] for row in data], total=count)
        return AnswerData(summary=f"共找到 {count:,} 个项目。", metric_definition="限定当前批次及解释后的条件，按项目记录展示。",
                          tables=[grid], sources=_sources(db, batch_id, [row[3] for row in data]))
    if plan.term:
        filters.append(or_(*(column.icontains(plan.term, autoescape=True) for column in
                             (LineItem.raw_name,LineItem.category,LineItem.brand_raw,LineItem.model_raw))))
    base = (select(LineItem.raw_name, LineItem.category, LineItem.brand_raw, LineItem.model_raw,
                   LineItem.quantity_raw, LineItem.unit_price_fen, LineItem.total_price_fen, Project.id, LineItem.evidence_id)
            .join(ProcurementPackage, ProcurementPackage.id == LineItem.package_id)
            .join(Project, Project.id == ProcurementPackage.project_id)
            .where(*filters, LineItem.record_type == "actual_award"))
    count = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    data = db.execute(base.order_by(Project.id.desc(), LineItem.id).limit(plan.limit)).all()
    grid = table("成交标的明细", [("name","产品或服务","text"),("category","品目","text"),("brand","品牌","text"),
                 ("model","规格型号","text"),("quantity","数量","text"),("unit","单价（元）","money"),
                 ("total","总价（元）","money")], [row[:7] for row in data], total=count)
    sources = _linked_sources(db, batch_id, [row[8] for row in data if row[8] is not None])
    seen = {source.source_uuid for source in sources}
    sources.extend(source for source in _sources(db,batch_id,[row[7] for row in data]) if source.source_uuid not in seen)
    return AnswerData(summary=f"共找到 {count:,} 条实际成交标的。",
                      metric_definition="只查实际成交标的。在名称、品目、品牌和规格型号中匹配检索词。",
                      tables=[grid], sources=sources[:5])


def _rank(db, batch_id, plan, filters):
    intent = plan.intent
    label = "供应商"
    metric = "按中标包去重计次，金额只汇总可归属单个供应商的部分，联合体共享金额不分摊。"
    if intent == "top_purchasers":
        label = "采购单位"
        project_counts = dict(db.execute(select(Project.purchaser_org_id, func.count(Project.id))
                              .where(*filters, Project.purchaser_org_id.is_not(None)).group_by(Project.purchaser_org_id)).all())
        amounts = defaultdict(list)
        for _, purchaser_id, _, value in _amount_rows(db, filters):
            if purchaser_id:
                amounts[purchaser_id].append(value)
        names = analytics._names(db, set(project_counts))
        values = [(name, project_counts[key], _sum_known(amounts[key])) for key,name in names.items()]
        quantity = "项目数"
        metric = "按采购单位统计项目数及已披露的成交包金额，联合体共享金额按包去重。"
    else:
        quantity = "成交包数"
        data = (select(Organization.canonical_name, func.count(distinct(Award.package_id)),
                       func.sum(case((not_(_share()), Award.amount_fen)))).select_from(Organization)
                .join(Award, Award.supplier_org_id == Organization.id)
                .join(ProcurementPackage, ProcurementPackage.id == Award.package_id)
                .join(Project, Project.id == ProcurementPackage.project_id)
                .where(*filters, Organization.batch_id == batch_id, ProcurementPackage.status == "awarded")
                .group_by(Organization.id, Organization.canonical_name))
        if intent == "categories" or plan.supplier_kind == "product":
            item_query = (select(LineItem.category, func.count(LineItem.id), func.sum(LineItem.total_price_fen)).select_from(LineItem)
                          .join(ProcurementPackage, ProcurementPackage.id == LineItem.package_id)
                          .join(Project, Project.id == ProcurementPackage.project_id)
                          .where(*filters, LineItem.record_type == "actual_award"))
            if intent == "categories":
                label, quantity = "品目", "标的数"
                metric = "按实际成交标的的已披露品目分组，金额汇总这些标的的已披露总价。"
                data = item_query.where(LineItem.category.is_not(None), LineItem.category != "").group_by(LineItem.category)
            else:
                label = "产品供应商"
                metric = "产品供应商按实际成交标的关联的包计数，金额取这些标的的已披露总价。"
                links = select(ProductSupplier.organization_id, ProductSupplier.line_item_id).distinct().subquery()
                data = (item_query.join(links, links.c.line_item_id == LineItem.id)
                        .join(Organization, Organization.id == links.c.organization_id)
                        .where(Organization.batch_id == batch_id)
                        .with_only_columns(Organization.canonical_name, func.count(distinct(LineItem.package_id)),
                                           func.sum(LineItem.total_price_fen))
                        .group_by(Organization.id, Organization.canonical_name))
        values = list(db.execute(data))
    ordered = sorted(values, key=lambda r: (-r[1], r[0])) if plan.order == "count" else sorted(
        (r for r in values if r[2] is not None), key=lambda r: (-r[2], -r[1], r[0]))
    grid = table(f"{label}排名", [("name",label,"text"),("count",quantity,"count"),("amount","金额（元）","money")],
                 ordered[:plan.limit], chart=("name",plan.order), total=len(ordered))
    chosen_metric = quantity if plan.order == "count" else "金额"
    summary = f"按{chosen_metric}列出前 {len(grid.rows)} 个{label}。" if grid.rows else f"当前条件下没有可按{chosen_metric}排序的{label}。"
    return AnswerData(summary=summary, metric_definition=metric, tables=[grid], sources=_project_examples(db,batch_id,filters))


def _relations(db, batch_id, plan, subjects):
    ids = [subject.id for subject, _ in subjects]
    common = {"batch_id":batch_id,"project_scope":date_filters(plan)}
    filters = [Project.batch_id == batch_id,*common["project_scope"]]
    if plan.intent == "frequent_bidders":
        result = analytics.purchaser_frequent_bidders(db, purchaser_id=ids[0], limit=plan.limit, combo_limit=plan.limit, **common)
        data = result["data"]
        filters.append(Project.purchaser_org_id == ids[0])
        grids = [
            table("常投主体", [("name","供应商","text"),("count","包数","count")],
                  [(r["organization_name"],r["package_count"]) for r in data["bidders"]], chart=("name","count")),
            table("高频同包组合", [("name","组合","text"),("count","共同包数","count")],
                  [("、".join(r["organization_names"]),r["common_package_count"]) for r in data["pairs"]], chart=("name","count")),
        ]
    elif plan.intent == "co_bidders":
        result = analytics.supplier_co_bidders(db, supplier_id=ids[0], limit=plan.limit, **common)
        filters.append(_supplier_projects(ids[0], BidParticipation))
        grids = [table("同场投标主体", [("name","供应商","text"),("count","共同包数","count"),("amount","关联成交金额（元）","money")],
                       [(r["organization_name"],r["common_package_count"],r["related_award_amount_fen"])
                        for r in result["data"]["top_co_bidders"]], chart=("name","count"),
                       total=len(result["data"]["all_participants"]))]
    elif plan.intent == "common_purchasers":
        result = analytics.common_purchasers(db, supplier_ids=ids, **common)
        data = result["data"]
        filters.append(Project.purchaser_org_id.in_([r["purchaser_id"] for r in data]))
        grids = [table("共同采购单位", [("name","采购单位","text"),("amount","关联成交金额（元）","money")],
                       [(r["purchaser_name"],r["selected_supplier_amount_fen"]) for r in data[:plan.limit]],
                       chart=("name","amount"), total=len(data))]
    else:
        result = analytics.joint_bids(db, supplier_ids=ids, size=plan.limit, **common)
        data = result["data"]
        filters.append(Project.id.in_([r["project_id"] for r in data["items"]]))
        grids = [table("共同投标项目", [("name","项目","text"),("package","采购包","text"),("purchaser","采购单位","text"),
                       ("amount","包成交金额（元）","money")],
                       [(r["project_name"],r["package_key"],r["purchaser_name"],r["award_amount_fen"]) for r in data["items"]],
                       total=data["total"])]
    g = grids[0]
    summary = f"查询得到 {g.total:,} 条{g.title}记录。" if g.total else "当前范围内没有符合条件的关系记录。"
    return AnswerData(summary=summary, metric_definition=result["metric_definition"], tables=grids,
                      sources=_project_examples(db,batch_id,filters) if g.total else [])


def execute_plan(db: Session, batch_id: int, plan: QueryPlan, subjects: list[tuple[Organization, Role]]) -> AnswerData:
    intent = plan.intent
    if intent in {"frequent_bidders", "co_bidders", "common_purchasers", "joint_bids"}:
        return _relations(db, batch_id, plan, subjects)
    filters = _scope(batch_id, plan, subjects)
    if intent in {"projects", "project_awards", "items"}:
        return _lookup(db, batch_id, plan, filters)
    if intent in {"top_purchasers", "top_suppliers", "categories"}:
        return _rank(db, batch_id, plan, filters)
    return _aggregation(db, batch_id, plan, subjects, filters)
