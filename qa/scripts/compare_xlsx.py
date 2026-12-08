"""只读校验导出工作簿与官方格式契约，不修改输入文件。"""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

EXPECTED_HEADERS = {
    "总表": ["序号", "URL", "UUID", "标段/合同包", "项目名称", "采购单位", "中标供应商", "中标金额"],
    "标的表": ["序号", "UUID", "标段/合同包", "产品服务名称", "品目", "品牌", "规格型号", "数量", "单价", "总价", "类别"],
    "投标人表": ["序号", "UUID", "标段/合同包", "名称", "类别", "通过审查", "报价（万元）", "得分", "未中标原因"],
}
REQUIRED_COLUMNS = {
    "总表": ["UUID", "标段/合同包", "项目名称", "采购单位"],
    "标的表": ["UUID", "标段/合同包", "产品服务名称"],
    "投标人表": ["UUID", "标段/合同包", "名称", "类别"],
}
INVALID_EMPTY_STRINGS = {"null", "none", "未知"}

def is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())

def decimal_places(value: Any) -> int | None:
    if is_blank(value):
        return None
    try:
        decimal = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return -1
    return max(0, -decimal.as_tuple().exponent)

def validate(actual: Path, reference: Path) -> list[str]:
    issues: list[str] = []
    reference_book = load_workbook(reference, read_only=True, data_only=False)
    actual_book = load_workbook(actual, read_only=True, data_only=False)
    try:
        if reference_book.sheetnames != list(EXPECTED_HEADERS):
            issues.append(f"官方样例工作表发生变化：{reference_book.sheetnames}")
        if actual_book.sheetnames != list(EXPECTED_HEADERS):
            issues.append(f"工作表必须严格为 {list(EXPECTED_HEADERS)}，实际为 {actual_book.sheetnames}")
            return issues
        for sheet_name, expected in EXPECTED_HEADERS.items():
            sheet = actual_book[sheet_name]
            headers = [sheet.cell(1, column).value for column in range(1, len(expected) + 1)]
            if headers != expected:
                issues.append(f"{sheet_name} 表头不一致：{headers}")
                continue
            positions = {name: index + 1 for index, name in enumerate(headers)}
            for row in range(2, sheet.max_row + 1):
                values = [sheet.cell(row, column).value for column in range(1, len(headers) + 1)]
                if all(is_blank(value) for value in values):
                    continue
                for column_name in REQUIRED_COLUMNS[sheet_name]:
                    if is_blank(sheet.cell(row, positions[column_name]).value):
                        issues.append(f"{sheet_name}!{sheet.cell(row, positions[column_name]).coordinate} 必填字段为空")
                for cell in sheet[row]:
                    if isinstance(cell.value, str) and cell.value.strip().lower() in INVALID_EMPTY_STRINGS:
                        issues.append(f"{sheet_name}!{cell.coordinate} 使用了非法空值字符串 {cell.value!r}")
                if sheet_name == "总表":
                    places = decimal_places(sheet.cell(row, positions["中标金额"]).value)
                    if places not in (None, 2):
                        issues.append(f"总表!{sheet.cell(row, positions['中标金额']).coordinate} 应为万元且保留两位小数")
                if sheet_name == "投标人表":
                    places = decimal_places(sheet.cell(row, positions["报价（万元）"]).value)
                    if places not in (None, 2):
                        issues.append(f"投标人表!{sheet.cell(row, positions['报价（万元）']).coordinate} 应保留两位小数")
                if sheet_name == "标的表":
                    quantity = sheet.cell(row, positions["数量"]).value
                    if quantity is not None and not isinstance(quantity, str):
                        issues.append(f"标的表!{sheet.cell(row, positions['数量']).coordinate} 数量应保留为文本及原始单位")
        return issues
    finally:
        actual_book.close()
        reference_book.close()

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--actual", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    args = parser.parse_args()
    issues = validate(args.actual, args.reference)
    if issues:
        print(f"FAIL: {len(issues)} issue(s)")
        for issue in issues[:100]:
            print(f"- {issue}")
        return 1
    print("PASS: workbook structure, headers, required values, units and empty-value rules verified")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
