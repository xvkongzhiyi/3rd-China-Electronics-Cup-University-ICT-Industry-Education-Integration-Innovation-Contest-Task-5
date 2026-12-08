from time import perf_counter
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, StringConstraints, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models import DatasetBatch, Organization, OrganizationAlias
from app.services.ask_data import AnswerData, Role, execute_plan, subject_activity
from app.services.ask_intent import QueryPlan, ask_model_configured, model_plan, rule_plan

router = APIRouter(prefix="/ask", tags=["ask"])

INTENT_LABEL = {
    "overview":"批次概况", "project_count":"项目计数", "award_total":"已披露成交金额",
    "monthly_projects":"项目数按月统计", "monthly_awards":"成交金额按月统计",
    "top_purchasers":"采购单位排名", "top_suppliers":"供应商排名",
    "frequent_bidders":"高频投标主体", "co_bidders":"同场投标主体",
    "common_purchasers":"共同采购单位", "joint_bids":"共同投标项目",
    "projects":"采购项目明细", "project_awards":"项目中标结果", "items":"成交标的明细", "categories":"成交品目统计",
}
EXAMPLES = [
    "当前批次有多少个项目？",
    "按月统计成交金额",
    "中标金额前5的供应商有哪些？",
    "按采购单位统计项目数",
    "按品目统计实际成交标的",
]
RELATION_ROLES: dict[str, Role] = {
    "frequent_bidders":"purchaser", "co_bidders":"supplier",
    "common_purchasers":"supplier", "joint_bids":"supplier",
}
PAIR_INTENTS = {"common_purchasers", "joint_bids"}
ROLE_NAMES = {"purchaser":"采购单位", "supplier":"供应商"}


class AskContext(BaseModel):
    batch_id: PositiveInt
    plan: QueryPlan


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    batch_id: PositiveInt
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    context: AskContext | None = None
    pending: AskContext | None = None
    selections: list[PositiveInt | None] = Field(default_factory=list, max_length=4)


class Option(BaseModel):
    id: int
    name: str
    kind: Role


class AskResponse(BaseModel):
    batch_id: int
    status: Literal["answered","clarify"]
    message: str
    interpretation: str | None = None
    context: AskContext | None = None
    answer: AnswerData | None = None
    option_slot: int | None = None
    options: list[Option] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    planner: Literal["model", "rules", "rules_fallback", "confirmed"]
    model_name: str | None = None
    elapsed_ms: float


def _candidates(db: Session, batch: int, term: str, role: Role | None, *, awards_only: bool = False):
    base = select(Organization).where(Organization.batch_id == batch)
    if role:
        base = base.where(subject_activity(batch, role, bidders=not awards_only))
    elif awards_only:
        base = base.where(or_(subject_activity(batch, "purchaser"), subject_activity(batch, "supplier", bidders=False)))

    def alias_filter(match, canonical):
        aliases = select(OrganizationAlias.organization_id).where(OrganizationAlias.approved.is_(True), match)
        return or_(canonical, Organization.id.in_(aliases))

    exact = alias_filter(func.lower(OrganizationAlias.normalized_name) == term.lower(),
                         func.lower(Organization.canonical_name) == term.lower())
    rows = list(db.scalars(base.where(exact).order_by(Organization.canonical_name).limit(10)))
    if rows:
        return rows
    match = alias_filter(OrganizationAlias.normalized_name.icontains(term, autoescape=True),
                         Organization.canonical_name.icontains(term, autoescape=True))
    return list(db.scalars(base.where(match).order_by(Organization.canonical_name).limit(10)))


def _role(db: Session, batch: int, org: Organization, required: Role | None) -> Role:
    if required:
        return required
    if org.org_type in ROLE_NAMES:
        return org.org_type
    purchaser = db.scalar(select(subject_activity(batch, "purchaser")).where(Organization.id == org.id))
    return "purchaser" if purchaser else "supplier"


def _describe(plan: QueryPlan, subjects: list[tuple[Organization, Role]]) -> str:
    fields = [INTENT_LABEL[plan.intent]]
    fields.extend(f"{ROLE_NAMES[role]} {org.canonical_name}" for org, role in subjects)
    if plan.term:
        fields.append(f"关键词 {plan.term}")
    if plan.start:
        fields.append(f"自 {plan.start} 起")
    if plan.end:
        fields.append(f"截至 {plan.end} 前")
    if not plan.start and not plan.end:
        fields.append("当前批次全部日期")
    return " · ".join(fields)


@router.post("", response_model=AskResponse)
def ask_question(request: AskRequest, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    started = perf_counter()
    batch = db.get(DatasetBatch, request.batch_id)
    if batch is None:
        raise HTTPException(404, "数据批次不存在")
    if batch.status != "completed":
        raise HTTPException(409, "当前批次还未完成处理，请选择已完成的批次")

    planner: Literal["model", "rules", "rules_fallback", "confirmed"] = "rules"

    def reply(status, message, **fields):
        return AskResponse(batch_id=batch.id, status=status, message=message, planner=planner,
                           model_name=settings.model_name if planner == "model" else None,
                           elapsed_ms=round((perf_counter()-started)*1000, 2), **fields)

    previous = request.context.plan if request.context and request.context.batch_id == batch.id else None
    if request.pending and request.pending.batch_id == batch.id and request.selections:
        plan = request.pending.plan
        planner = "confirmed"
    else:
        plan = None
        if ask_model_configured(settings):
            decision = model_plan(settings, request.question, previous)
            if decision is not None:
                planner = "model"
                if decision.clarification is not None:
                    return reply("clarify", decision.clarification, suggestions=EXAMPLES)
                plan = decision.plan
            else:
                planner = "rules_fallback"
        if plan is None:
            canonical = select(Organization.canonical_name).where(Organization.batch_id == batch.id)
            aliases = (select(OrganizationAlias.normalized_name).join(Organization)
                       .where(Organization.batch_id == batch.id, OrganizationAlias.approved.is_(True)))
            known = db.scalars(canonical.union(aliases)).all()
            try:
                plan = rule_plan(request.question, list(known), previous)
            except (ValueError, KeyError, ValidationError):
                return reply("clarify", "请确认时间范围或排名数量。日期可以写成 2026年6月 或 2026-06-01 至 2026-06-30。")
    if plan is None:
        return reply("clarify", "你想查哪个指标或主体？可以先选一个问法，再补充机构名称、时间或排名条件。",
                     suggestions=EXAMPLES)

    intent = plan.intent
    if intent == "project_awards" and not plan.term:
        return reply("clarify", "请补充项目名称或用引号标出项目关键词。")
    required = RELATION_ROLES.get(intent, "purchaser" if intent in {"top_suppliers","top_purchasers"} else None)
    minimum = 2 if intent in PAIR_INTENTS else 1 if intent in RELATION_ROLES else 0
    maximum = 4 if intent in PAIR_INTENTS else 1
    if not minimum <= len(plan.subjects) <= maximum:
        if intent in PAIR_INTENTS:
            hint = "请在问题中写出至少两个不同的供应商名称，可以用引号标明全称。"
        elif minimum:
            hint = f"请补充要查询的{ROLE_NAMES[required]}名称，简称也可以。"
        else:
            hint = "请明确要查询的一个主体，或直接提问当前批次的总体数据。"
        return reply("clarify", hint, suggestions=EXAMPLES if not minimum else [])
    context = AskContext(batch_id=batch.id, plan=plan)
    subjects = []
    for slot, term in enumerate(plan.subjects):
        candidates = _candidates(db, batch.id, term, required, awards_only=intent not in {"joint_bids","co_bidders"})
        chosen = request.selections[slot] if request.pending == context and slot < len(request.selections) else None
        if chosen is not None:
            org = next((org for org in candidates if org.id == chosen), None)
            if org is None:
                return reply("clarify", "该候选在当前批次不可用，请修改机构称呼后重试。")
        elif len(candidates) == 1:
            org = candidates[0]
        elif candidates:
            return reply("clarify", f"“{term}”对应多家机构，请选择要查询的主体。",
                         context=context, option_slot=slot,
                         options=[Option(id=org.id, name=org.canonical_name, kind=_role(db,batch.id,org,required))
                                  for org in candidates])
        else:
            scope_name = ROLE_NAMES[required] if required else "机构"
            return reply("clarify", f"当前批次找不到与“{term}”匹配的{scope_name}。请试试更短的简称、全称或选择其他批次。")
        subjects.append((org, _role(db, batch.id, org, required)))
    if len({org.id for org, _ in subjects}) != len(subjects):
        return reply("clarify", "这些称呼指向同一家机构，请输入不同的供应商。")
    answer = execute_plan(db, batch.id, plan, subjects)
    concrete = plan.model_copy(update={"subjects":[org.canonical_name for org, _ in subjects]})
    return reply("answered", answer.summary, interpretation=_describe(concrete, subjects),
                 context=AskContext(batch_id=batch.id, plan=concrete), answer=answer)
