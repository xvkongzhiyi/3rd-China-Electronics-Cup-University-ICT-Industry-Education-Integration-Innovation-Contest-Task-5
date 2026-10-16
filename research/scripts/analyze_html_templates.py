#!/usr/bin/env python3
"""Analyze HTML layout and table-template variation in the official dataset."""

from __future__ import annotations

import argparse
import collections
import json
import re
import time
import zipfile
from pathlib import Path

from lxml import html as lxml_html


FIELD_SYNONYMS = {
    "产品服务名称": ["产品服务名称", "采购标的", "标的名称", "服务名称", "品目名称"],
    "品目": ["品目", "品目号"],
    "品牌": ["品牌", "产品供应商"],
    "规格型号": ["规格型号", "规格/型号", "型号"],
    "单价": ["单价", "单价(元)", "单价（元）"],
    "数量": ["数量", "数量（单位）", "数量(单位)"],
    "总价": ["总价", "总价(元)", "总价（元）"],
}

BUSINESS_SYNONYMS = {
    "项目名称": ["采购项目名称", "项目名称"],
    "采购单位": ["采购单位", "采购人信息", "采购人"],
    "中标供应商": ["供应商名称", "中标供应商", "成交供应商"],
    "项目金额": ["中标（成交）金额", "中标金额", "成交金额", "总中标金额"],
    "投标主体": ["供应商", "投标人", "响应供应商"],
    "得分": ["综合得分", "评审得分", "得分"],
}


def norm(text: str) -> str:
    return re.sub(r"\s+", "", text or "").strip()


def contains_any(text: str, terms: list[str]) -> bool:
    compact = norm(text)
    return any(norm(term) in compact for term in terms)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)

    header_schemas = collections.Counter()
    field_location = {key: collections.Counter() for key in BUSINESS_SYNONYMS}
    seven_field_counts = collections.Counter()
    template_signatures = collections.Counter()
    per_record = {}

    with zipfile.ZipFile(args.html_zip) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        for info in infos:
            raw = zf.read(info)
            doc = lxml_html.fromstring(raw)
            full_text = " ".join(t.strip() for t in doc.itertext() if t.strip())
            title = " ".join(doc.xpath("//title/text()"))
            tables = doc.xpath("//table")
            paragraphs = " ".join(
                " ".join(t.strip() for t in node.itertext() if t.strip())
                for node in doc.xpath("//p|//div")
            )

            for key, terms in BUSINESS_SYNONYMS.items():
                if contains_any(title, terms):
                    field_location[key]["title"] += 1
                if any(contains_any(" ".join(cell.itertext()), terms) for cell in doc.xpath("//td|//th")):
                    field_location[key]["table"] += 1
                if contains_any(paragraphs, terms):
                    field_location[key]["paragraph_or_div"] += 1
                if contains_any(full_text, terms):
                    field_location[key]["anywhere"] += 1

            max_fields = 0
            matched_tables = 0
            record_schemas = []
            for table in tables:
                rows = table.xpath(".//tr")
                cell_rows = []
                for row in rows:
                    vals = [norm(" ".join(c.itertext())) for c in row.xpath("./th|./td")]
                    vals = [v for v in vals if v]
                    if vals:
                        cell_rows.append(vals)
                if not cell_rows:
                    continue
                candidate = max(cell_rows[:3], key=lambda x: sum(len(v) < 30 for v in x))
                joined = "|".join(candidate)
                matched = [
                    field for field, terms in FIELD_SYNONYMS.items() if contains_any(joined, terms)
                ]
                if len(matched) >= 2:
                    schema = " | ".join(candidate[:20])
                    header_schemas[schema] += 1
                    record_schemas.append(schema)
                    matched_tables += 1
                    max_fields = max(max_fields, len(matched))

            seven_field_counts[str(max_fields)] += 1
            classes = sorted(
                set(
                    c
                    for node in doc.xpath("//*[@class]")
                    for c in (node.get("class") or "").split()
                    if c
                )
            )
            signature = f"tables={len(tables)};classes={','.join(classes[:12])}"
            template_signatures[signature] += 1
            stem = Path(info.filename).stem
            per_record[stem] = {
                "title": norm(title),
                "tables": len(tables),
                "product_table_candidates": matched_tables,
                "max_seven_fields_in_one_table": max_fields,
                "schemas": record_schemas[:5],
                "package_mentions": len(set(re.findall(r"(?:采购包|合同包)\s*[（(]?\d+", full_text))),
                "bidder_score_mentions": sum(full_text.count(term) for term in ["综合得分", "评审得分"]),
            }

    output = {
        "generated_at_local": time.strftime("%Y-%m-%d %H:%M:%S"),
        "announcement_count": len(per_record),
        "business_field_location_counts": {
            key: dict(counter) for key, counter in field_location.items()
        },
        "max_required_fields_found_in_single_html_table_distribution": dict(seven_field_counts),
        "top_product_table_header_schemas": [
            {"schema": schema, "count": count}
            for schema, count in header_schemas.most_common(30)
        ],
        "top_template_signatures": [
            {"signature": sig, "count": count}
            for sig, count in template_signatures.most_common(20)
        ],
        "records": per_record,
    }
    with args.output.open("w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"WROTE {args.output}")


if __name__ == "__main__":
    main()
