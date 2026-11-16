import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


def _money_exact_fen(raw: str | None, unit: str | None = None) -> Decimal | None:
    if not raw or re.search(r"%|％|折|费率|下浮|优惠率", raw): return None
    match = re.search(r"(?<![\d.])-?\d[\d,，]*(?:\.\d+)?", raw)
    if not match: return None
    actual_unit = "亿元" if "亿元" in raw else "万元" if "万元" in raw else "元" if "元" in raw else unit
    if actual_unit not in {"元", "万元", "亿元"}: return None
    # A range/multiple prices is not a single calculable amount.
    remainder = raw[match.end():]
    if re.search(r"\d", remainder): return None
    try:
        value = Decimal(match.group().replace(",", "").replace("，", ""))
        if value < 0: return None
        result = value * {"元": 100, "万元": 1000000, "亿元": 10000000000}[actual_unit]
        return result if result.quantize(Decimal('1'),rounding=ROUND_HALF_UP) < 2**63 else None
    except (InvalidOperation, ValueError): return None


def money_fen(raw: str | None, unit: str | None = None) -> int | None:
    value=_money_exact_fen(raw,unit)
    return int(value.quantize(Decimal('1'),rounding=ROUND_HALF_UP)) if value is not None else None


def money_yuan(raw: str | None, unit: str | None = None) -> Decimal | None:
    value=_money_exact_fen(raw,unit)
    return value/Decimal(100) if value is not None else None


def yuan_text(raw,unit=None):
    value=money_yuan(raw,unit)
    return format(value,'f') if value is not None else None


def quantity(raw):
    if not raw: return None, None
    match = re.fullmatch(r"\s*(\d{1,3}(?:[,，]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(.*?)\s*", raw)
    if not match: return None, None
    if re.search(r"\d|[;；]", match.group(2)): return None, None
    return str(Decimal(match.group(1).replace(',','').replace('，',''))), match.group(2).strip("（）() ") or None


def normalized_text(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value or ""))
