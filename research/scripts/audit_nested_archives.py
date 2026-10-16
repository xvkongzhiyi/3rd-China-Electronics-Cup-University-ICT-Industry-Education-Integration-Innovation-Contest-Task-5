#!/usr/bin/env python3
"""Safely inventory ZIP files nested inside per-announcement attachment ZIPs.

RAR and 7z files are recorded as unsupported opaque archives; no external
decompressor is invoked. ZIP recursion is bounded by depth, entry count,
expanded size, per-file size, and compression ratio.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath


CHUNK = 1024 * 1024
MAX_DEPTH = 2
MAX_ENTRIES_PER_ZIP = 10_000
MAX_UNCOMPRESSED_PER_ZIP = 2 * 1024**3
MAX_NESTED_ZIP_BYTES = 512 * 1024**2
MAX_RATIO = 200.0


def unsafe(name: str) -> bool:
    normalized = name.replace("\\", "/")
    p = PurePosixPath(normalized)
    return p.is_absolute() or ".." in p.parts or bool(re.match(r"^[A-Za-z]:", normalized))


def ext(name: str) -> str:
    return PurePosixPath(name.replace("\\", "/")).suffix.lower() or "[none]"


def spool(src, temp_dir: Path, suffix: str = ".zip") -> Path:
    with tempfile.NamedTemporaryFile(dir=temp_dir, suffix=suffix, delete=False) as tmp:
        while True:
            chunk = src.read(CHUNK)
            if not chunk:
                break
            tmp.write(chunk)
        return Path(tmp.name)


def scan_zip(path: Path, temp_dir: Path, depth: int, logical_name: str, counters, issues) -> dict:
    node = {"name": logical_name, "depth": depth, "status": "ok", "children": []}
    try:
        with zipfile.ZipFile(path) as zf:
            infos = [i for i in zf.infolist() if not i.is_dir()]
            total = sum(i.file_size for i in infos)
            node["file_count"] = len(infos)
            node["uncompressed_bytes"] = total
            if len(infos) > MAX_ENTRIES_PER_ZIP or total > MAX_UNCOMPRESSED_PER_ZIP:
                node["status"] = "limits_exceeded"
                issues.append({"name": logical_name, "depth": depth, "status": node["status"]})
                return node

            for info in infos:
                suffix = ext(info.filename)
                counters["all_recursive_extensions"][suffix] += 1
                counters["files_by_depth"][str(depth)] += 1
                if info.file_size == 0:
                    counters["empty_files"] += 1
                if unsafe(info.filename):
                    counters["unsafe_names"] += 1

                if suffix in {".rar", ".7z"}:
                    counters["unsupported_archives"][suffix] += 1
                    continue
                if suffix != ".zip":
                    continue

                counters["zip_archives_seen"] += 1
                child_name = f"{logical_name}!/{info.filename}"
                ratio = info.file_size / max(info.compress_size, 1)
                if depth >= MAX_DEPTH:
                    counters["zip_skipped_depth"] += 1
                    issues.append({"name": child_name, "depth": depth + 1, "status": "depth_limit"})
                    continue
                if info.file_size > MAX_NESTED_ZIP_BYTES or ratio > MAX_RATIO:
                    counters["zip_skipped_limits"] += 1
                    issues.append({"name": child_name, "depth": depth + 1, "status": "file_limit"})
                    continue

                child_path = None
                try:
                    with zf.open(info) as src:
                        child_path = spool(src, temp_dir)
                    child = scan_zip(child_path, temp_dir, depth + 1, child_name, counters, issues)
                    node["children"].append(child)
                except Exception as exc:
                    counters["zip_read_errors"] += 1
                    issues.append({
                        "name": child_name,
                        "depth": depth + 1,
                        "status": "read_error",
                        "error": f"{type(exc).__name__}: {exc}",
                    })
                finally:
                    if child_path and child_path.exists():
                        child_path.unlink()
    except Exception as exc:
        node["status"] = "bad_zip"
        try:
            node["signature_hex"] = path.read_bytes()[:32].hex()
        except Exception:
            node["signature_hex"] = None
        counters["bad_zip_archives"] += 1
        issues.append({
            "name": logical_name,
            "depth": depth,
            "status": "bad_zip",
            "error": f"{type(exc).__name__}: {exc}",
            "signature_hex": node["signature_hex"],
        })
    return node


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--attachment-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--temp-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.temp_dir.mkdir(parents=True, exist_ok=True)

    counters = {
        "all_recursive_extensions": collections.Counter(),
        "files_by_depth": collections.Counter(),
        "unsupported_archives": collections.Counter(),
        "empty_files": 0,
        "unsafe_names": 0,
        "zip_archives_seen": 0,
        "zip_skipped_depth": 0,
        "zip_skipped_limits": 0,
        "zip_read_errors": 0,
        "bad_zip_archives": 0,
    }
    issues = []
    records = {}
    start = time.time()

    with zipfile.ZipFile(args.attachment_zip) as outer:
        infos = [i for i in outer.infolist() if not i.is_dir()]
        for idx, info in enumerate(infos, 1):
            root_path = None
            try:
                with outer.open(info) as src:
                    root_path = spool(src, args.temp_dir)
                records[Path(info.filename).stem] = scan_zip(
                    root_path, args.temp_dir, 0, info.filename, counters, issues
                )
            finally:
                if root_path and root_path.exists():
                    root_path.unlink()
            if idx % 25 == 0 or idx == len(infos):
                print(f"NESTED {idx}/{len(infos)} elapsed={time.time()-start:.1f}s", flush=True)

    summary = {
        "generated_at_local": time.strftime("%Y-%m-%d %H:%M:%S"),
        "limits": {
            "max_depth": MAX_DEPTH,
            "max_entries_per_zip": MAX_ENTRIES_PER_ZIP,
            "max_uncompressed_per_zip": MAX_UNCOMPRESSED_PER_ZIP,
            "max_nested_zip_bytes": MAX_NESTED_ZIP_BYTES,
            "max_compression_ratio": MAX_RATIO,
        },
        "announcement_archives": len(records),
        "all_recursive_extensions": dict(counters["all_recursive_extensions"].most_common()),
        "files_by_depth": dict(counters["files_by_depth"]),
        "unsupported_archives": dict(counters["unsupported_archives"]),
        "empty_files": counters["empty_files"],
        "unsafe_names": counters["unsafe_names"],
        "zip_archives_seen": counters["zip_archives_seen"],
        "zip_skipped_depth": counters["zip_skipped_depth"],
        "zip_skipped_limits": counters["zip_skipped_limits"],
        "zip_read_errors": counters["zip_read_errors"],
        "bad_zip_archives": counters["bad_zip_archives"],
        "issues": issues,
        "elapsed_seconds": time.time() - start,
        "records": records,
    }
    with args.output.open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"WROTE {args.output}", flush=True)


if __name__ == "__main__":
    main()
