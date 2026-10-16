#!/usr/bin/env python3
"""Read-only audit for the competition HTML and attachment archives.

The script never extracts archive paths to the filesystem. Each nested attachment
ZIP is streamed to one temporary file, validated, inspected, and deleted.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import os
import re
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath

from lxml import html as lxml_html


CHUNK = 1024 * 1024
MAX_INNER_ENTRIES = 10_000
MAX_INNER_UNCOMPRESSED = 2 * 1024**3
MAX_FILE_TO_HASH = 512 * 1024**2
MAX_COMPRESSION_RATIO = 200.0

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".heic"}
WORD_EXTS = {".doc", ".docx", ".wps", ".rtf"}
SHEET_EXTS = {".xls", ".xlsx", ".xlsm", ".et", ".csv"}
PDF_EXTS = {".pdf"}
HTML_EXTS = {".html", ".htm"}
TEXT_EXTS = {".txt", ".md", ".xml", ".json"}
ARCHIVE_EXTS = {".zip", ".rar", ".7z", ".tar", ".gz"}

KEYWORDS = [
    "采购项目名称",
    "采购单位",
    "供应商名称",
    "中标（成交）金额",
    "主要标的信息",
    "品目",
    "品牌",
    "规格型号",
    "数量",
    "单价",
    "总价",
    "评审得分",
    "综合得分",
    "资格性审查",
    "符合性审查",
    "采购包",
    "废标",
    "流标",
]


def percentile(values: list[int], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    pos = (len(ordered) - 1) * p
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(ordered[lo])
    return ordered[lo] * (hi - pos) + ordered[hi] * (pos - lo)


def distribution(values: list[int]) -> dict[str, float | int | None]:
    return {
        "count": len(values),
        "min": min(values) if values else None,
        "p25": percentile(values, 0.25),
        "median": percentile(values, 0.50),
        "p75": percentile(values, 0.75),
        "p90": percentile(values, 0.90),
        "p95": percentile(values, 0.95),
        "p99": percentile(values, 0.99),
        "max": max(values) if values else None,
        "sum": sum(values),
    }


def is_unsafe_archive_name(name: str) -> bool:
    normalized = name.replace("\\", "/")
    p = PurePosixPath(normalized)
    return p.is_absolute() or ".." in p.parts or bool(re.match(r"^[A-Za-z]:", normalized))


def normalized_ext(name: str) -> str:
    suffix = PurePosixPath(name.replace("\\", "/")).suffix.lower()
    return suffix or "[none]"


def category_for_ext(ext: str) -> str:
    if ext in PDF_EXTS:
        return "pdf"
    if ext in WORD_EXTS:
        return "word"
    if ext in SHEET_EXTS:
        return "spreadsheet"
    if ext in IMAGE_EXTS:
        return "image"
    if ext in HTML_EXTS:
        return "html"
    if ext in TEXT_EXTS:
        return "text"
    if ext in ARCHIVE_EXTS:
        return "archive"
    return "other"


def hash_stream(stream) -> tuple[str, int]:
    h = hashlib.sha256()
    total = 0
    while True:
        chunk = stream.read(CHUNK)
        if not chunk:
            break
        h.update(chunk)
        total += len(chunk)
    return h.hexdigest(), total


def read_html_archive(path: Path) -> tuple[dict, dict[str, dict]]:
    records: dict[str, dict] = {}
    sizes: list[int] = []
    hashes: collections.Counter[str] = collections.Counter()
    bad_entries: list[dict] = []
    unsafe_names: list[str] = []
    keyword_counts = collections.Counter()
    parse_failures: list[dict] = []

    with zipfile.ZipFile(path) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        for idx, info in enumerate(infos, 1):
            if is_unsafe_archive_name(info.filename):
                unsafe_names.append(info.filename)
            try:
                with zf.open(info) as src:
                    raw = src.read()
                digest = hashlib.sha256(raw).hexdigest()
                hashes[digest] += 1
                sizes.append(len(raw))
                text = ""
                title = ""
                table_count = 0
                row_count = 0
                try:
                    doc = lxml_html.fromstring(raw)
                    text = " ".join(t.strip() for t in doc.itertext() if t.strip())
                    title_nodes = doc.xpath("//title/text()")
                    title = title_nodes[0].strip() if title_nodes else ""
                    table_count = len(doc.xpath("//table"))
                    row_count = len(doc.xpath("//tr"))
                except Exception as exc:  # malformed HTML is part of the audit
                    parse_failures.append({"name": info.filename, "error": type(exc).__name__})
                    text = raw.decode("utf-8", errors="replace")

                stem = Path(info.filename).stem
                hits = {kw: text.count(kw) for kw in KEYWORDS}
                keyword_counts.update({kw: int(count > 0) for kw, count in hits.items()})
                records[stem] = {
                    "name": info.filename,
                    "bytes": len(raw),
                    "sha256": digest,
                    "title": title,
                    "text_length": len(text),
                    "table_count": table_count,
                    "row_count": row_count,
                    "keyword_hits": hits,
                }
            except Exception as exc:
                bad_entries.append({"name": info.filename, "error": f"{type(exc).__name__}: {exc}"})
            if idx % 250 == 0:
                print(f"HTML {idx}/{len(infos)}", flush=True)

    duplicates = sum(count - 1 for count in hashes.values() if count > 1)
    summary = {
        "archive": path.name,
        "file_count": len(records),
        "size_bytes": distribution(sizes),
        "empty_files": sum(size == 0 for size in sizes),
        "bad_entries": bad_entries,
        "unsafe_names": unsafe_names,
        "parse_failures": parse_failures,
        "exact_duplicate_files": duplicates,
        "keyword_announcement_counts": dict(keyword_counts),
    }
    return summary, records


def audit_nested_zip(temp_path: Path, outer_name: str, content_hashes: collections.Counter[str]) -> dict:
    result = {
        "outer_name": outer_name,
        "status": "ok",
        "entries": [],
        "unsafe_names": [],
        "errors": [],
        "skipped_hashes": 0,
    }
    try:
        with zipfile.ZipFile(temp_path) as inner:
            infos = [i for i in inner.infolist() if not i.is_dir()]
            total_uncompressed = sum(i.file_size for i in infos)
            total_compressed = sum(i.compress_size for i in infos)
            result["file_count"] = len(infos)
            result["total_uncompressed_bytes"] = total_uncompressed
            result["total_compressed_bytes"] = total_compressed
            if len(infos) > MAX_INNER_ENTRIES or total_uncompressed > MAX_INNER_UNCOMPRESSED:
                result["status"] = "limits_exceeded"
                result["errors"].append("archive entry or uncompressed-size limit exceeded")
                return result

            for info in infos:
                unsafe = is_unsafe_archive_name(info.filename)
                if unsafe:
                    result["unsafe_names"].append(info.filename)
                ratio = info.file_size / max(info.compress_size, 1)
                ext = normalized_ext(info.filename)
                entry = {
                    "name": info.filename,
                    "ext": ext,
                    "category": category_for_ext(ext),
                    "bytes": info.file_size,
                    "compressed_bytes": info.compress_size,
                    "crc32": f"{info.CRC:08x}",
                    "unsafe_name": unsafe,
                    "compression_ratio": ratio,
                }
                if info.file_size > MAX_FILE_TO_HASH or ratio > MAX_COMPRESSION_RATIO:
                    entry["hash_status"] = "skipped_limit"
                    result["skipped_hashes"] += 1
                else:
                    try:
                        with inner.open(info) as src:
                            digest, read_bytes = hash_stream(src)
                        entry["sha256"] = digest
                        entry["hash_status"] = "ok"
                        entry["read_bytes"] = read_bytes
                        content_hashes[digest] += 1
                    except Exception as exc:
                        entry["hash_status"] = "error"
                        result["errors"].append(
                            f"{info.filename}: {type(exc).__name__}: {exc}"
                        )
                result["entries"].append(entry)
    except Exception as exc:
        result["status"] = "bad_zip"
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    return result


def read_attachment_archive(path: Path, temp_dir: Path) -> tuple[dict, dict[str, dict]]:
    records: dict[str, dict] = {}
    outer_sizes: list[int] = []
    outer_hashes: collections.Counter[str] = collections.Counter()
    content_hashes: collections.Counter[str] = collections.Counter()
    ext_counts = collections.Counter()
    category_counts = collections.Counter()
    inner_sizes: list[int] = []
    per_announcement_counts: list[int] = []
    empty_files = 0
    unsafe_outer_names: list[str] = []
    start = time.time()

    with zipfile.ZipFile(path) as outer:
        infos = [i for i in outer.infolist() if not i.is_dir()]
        for idx, info in enumerate(infos, 1):
            if is_unsafe_archive_name(info.filename):
                unsafe_outer_names.append(info.filename)
            outer_sizes.append(info.file_size)
            suffix = Path(info.filename).suffix or ".zip"
            temp_path: Path | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    dir=temp_dir, suffix=suffix, delete=False
                ) as tmp, outer.open(info) as src:
                    temp_path = Path(tmp.name)
                    h = hashlib.sha256()
                    while True:
                        chunk = src.read(CHUNK)
                        if not chunk:
                            break
                        tmp.write(chunk)
                        h.update(chunk)
                outer_digest = h.hexdigest()
                outer_hashes[outer_digest] += 1
                record = audit_nested_zip(temp_path, info.filename, content_hashes)
                record["outer_bytes"] = info.file_size
                record["outer_sha256"] = outer_digest
            except Exception as exc:
                record = {
                    "outer_name": info.filename,
                    "outer_bytes": info.file_size,
                    "status": "outer_read_error",
                    "errors": [f"{type(exc).__name__}: {exc}"],
                    "entries": [],
                    "unsafe_names": [],
                    "skipped_hashes": 0,
                }
            finally:
                if temp_path and temp_path.exists():
                    temp_path.unlink()

            for entry in record.get("entries", []):
                ext_counts[entry["ext"]] += 1
                category_counts[entry["category"]] += 1
                inner_sizes.append(entry["bytes"])
                if entry["bytes"] == 0:
                    empty_files += 1
            per_announcement_counts.append(record.get("file_count", 0))
            records[Path(info.filename).stem] = record
            if idx % 25 == 0 or idx == len(infos):
                elapsed = time.time() - start
                print(f"ATTACHMENT {idx}/{len(infos)} elapsed={elapsed:.1f}s", flush=True)

    summary = {
        "archive": path.name,
        "announcement_zip_count": len(records),
        "outer_zip_size_bytes": distribution(outer_sizes),
        "files_per_announcement": distribution(per_announcement_counts),
        "inner_file_size_bytes": distribution(inner_sizes),
        "inner_file_count": len(inner_sizes),
        "extension_counts": dict(ext_counts.most_common()),
        "category_counts": dict(category_counts.most_common()),
        "empty_inner_files": empty_files,
        "bad_inner_archives": sum(r["status"] == "bad_zip" for r in records.values()),
        "limit_exceeded_archives": sum(r["status"] == "limits_exceeded" for r in records.values()),
        "inner_files_with_read_errors": sum(bool(r.get("errors")) for r in records.values()),
        "unsafe_outer_names": unsafe_outer_names,
        "unsafe_inner_names": sum(len(r.get("unsafe_names", [])) for r in records.values()),
        "skipped_inner_hashes": sum(r.get("skipped_hashes", 0) for r in records.values()),
        "exact_duplicate_outer_zips": sum(c - 1 for c in outer_hashes.values() if c > 1),
        "exact_duplicate_inner_files": sum(c - 1 for c in content_hashes.values() if c > 1),
        "elapsed_seconds": time.time() - start,
    }
    return summary, records


def choose_samples(html_records: dict[str, dict], attachment_records: dict[str, dict]) -> dict[str, list[str]]:
    all_ids = sorted(html_records)
    no_attachment = [stem for stem in all_ids if stem not in attachment_records]

    by_category: dict[str, list[str]] = collections.defaultdict(list)
    for stem, record in attachment_records.items():
        cats = {entry["category"] for entry in record.get("entries", [])}
        for cat in cats:
            by_category[cat].append(stem)

    def keyword_rank(keyword: str, reverse: bool = True) -> list[str]:
        return sorted(
            all_ids,
            key=lambda stem: (
                html_records[stem]["keyword_hits"].get(keyword, 0),
                html_records[stem]["table_count"],
                html_records[stem]["text_length"],
            ),
            reverse=reverse,
        )

    missing_field_candidates = sorted(
        all_ids,
        key=lambda stem: sum(
            int(html_records[stem]["keyword_hits"].get(k, 0) > 0)
            for k in ["品目", "品牌", "规格型号", "数量", "单价", "总价"]
        ),
    )
    complex_tables = sorted(
        all_ids,
        key=lambda stem: (
            html_records[stem]["row_count"],
            html_records[stem]["table_count"],
            html_records[stem]["text_length"],
        ),
        reverse=True,
    )
    return {
        "no_attachment": no_attachment[:8],
        "pdf_attachment": sorted(by_category.get("pdf", []))[:8],
        "word_attachment": sorted(by_category.get("word", []))[:8],
        "spreadsheet_attachment": sorted(by_category.get("spreadsheet", []))[:8],
        "image_attachment": sorted(by_category.get("image", []))[:8],
        "nested_archive_attachment": sorted(by_category.get("archive", []))[:8],
        "multi_package_html": keyword_rank("采购包")[:10],
        "bidder_score_html": keyword_rank("综合得分")[:10],
        "complex_table_html": complex_tables[:10],
        "missing_field_html": missing_field_candidates[:10],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html-zip", type=Path, required=True)
    parser.add_argument("--attachment-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--temp-dir", type=Path, required=True)
    args = parser.parse_args()

    args.temp_dir.mkdir(parents=True, exist_ok=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)

    html_summary, html_records = read_html_archive(args.html_zip)
    attachment_summary, attachment_records = read_attachment_archive(
        args.attachment_zip, args.temp_dir
    )

    html_ids = set(html_records)
    attachment_ids = set(attachment_records)
    matching = {
        "html_count": len(html_ids),
        "attachment_zip_count": len(attachment_ids),
        "matched_count": len(html_ids & attachment_ids),
        "html_without_attachment_count": len(html_ids - attachment_ids),
        "html_without_attachment_ids": sorted(html_ids - attachment_ids),
        "attachment_without_html_count": len(attachment_ids - html_ids),
        "attachment_without_html_ids": sorted(attachment_ids - html_ids),
        "html_without_attachment_ratio": (
            len(html_ids - attachment_ids) / len(html_ids) if html_ids else None
        ),
    }

    payload = {
        "generated_at_local": time.strftime("%Y-%m-%d %H:%M:%S"),
        "limits": {
            "max_inner_entries": MAX_INNER_ENTRIES,
            "max_inner_uncompressed_bytes": MAX_INNER_UNCOMPRESSED,
            "max_file_to_hash_bytes": MAX_FILE_TO_HASH,
            "max_compression_ratio": MAX_COMPRESSION_RATIO,
        },
        "html": html_summary,
        "attachments": attachment_summary,
        "matching": matching,
        "samples": choose_samples(html_records, attachment_records),
        "records": {
            "html": html_records,
            "attachments": attachment_records,
        },
    }
    with args.output.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"WROTE {args.output}", flush=True)


if __name__ == "__main__":
    main()
