#!/usr/bin/env python3
"""Estimate OCR need from every directly attached PDF without persistent extraction."""

from __future__ import annotations

import argparse
import json
import tempfile
import time
import zipfile
from pathlib import Path

from pypdf import PdfReader


CHUNK = 1024 * 1024
MAX_PDF_BYTES = 256 * 1024**2
SAMPLE_PAGES = 3


def spool(src, temp_dir: Path) -> Path:
    with tempfile.NamedTemporaryFile(dir=temp_dir, suffix=".pdf", delete=False) as tmp:
        while True:
            chunk = src.read(CHUNK)
            if not chunk:
                break
            tmp.write(chunk)
        return Path(tmp.name)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--attachment-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--temp-dir", type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.temp_dir.mkdir(parents=True, exist_ok=True)

    records = []
    start = time.time()
    with zipfile.ZipFile(args.attachment_zip) as outer:
        roots = [i for i in outer.infolist() if not i.is_dir()]
        for root_idx, root_info in enumerate(roots, 1):
            root_path = None
            try:
                with outer.open(root_info) as src, tempfile.NamedTemporaryFile(
                    dir=args.temp_dir, suffix=".zip", delete=False
                ) as tmp:
                    root_path = Path(tmp.name)
                    while True:
                        chunk = src.read(CHUNK)
                        if not chunk:
                            break
                        tmp.write(chunk)
                with zipfile.ZipFile(root_path) as inner:
                    for info in inner.infolist():
                        if info.is_dir() or Path(info.filename).suffix.lower() != ".pdf":
                            continue
                        record = {
                            "announcement_id": Path(root_info.filename).stem,
                            "name": info.filename,
                            "bytes": info.file_size,
                            "status": "ok",
                        }
                        pdf_path = None
                        try:
                            if info.file_size > MAX_PDF_BYTES:
                                record["status"] = "skipped_size_limit"
                            else:
                                with inner.open(info) as src:
                                    pdf_path = spool(src, args.temp_dir)
                                reader = PdfReader(pdf_path, strict=False)
                                record["pages"] = len(reader.pages)
                                record["encrypted"] = bool(reader.is_encrypted)
                                chars = []
                                for page in reader.pages[:SAMPLE_PAGES]:
                                    chars.append(len((page.extract_text() or "").strip()))
                                record["sampled_pages"] = len(chars)
                                record["text_chars_by_page"] = chars
                                record["sample_text_chars"] = sum(chars)
                                avg = sum(chars) / max(len(chars), 1)
                                record["ocr_likely"] = avg < 20
                                record["low_text"] = avg < 100
                        except Exception as exc:
                            record["status"] = "read_error"
                            record["error"] = f"{type(exc).__name__}: {exc}"
                        finally:
                            if pdf_path and pdf_path.exists():
                                pdf_path.unlink()
                        records.append(record)
            except Exception as exc:
                records.append({
                    "announcement_id": Path(root_info.filename).stem,
                    "name": None,
                    "status": "root_error",
                    "error": f"{type(exc).__name__}: {exc}",
                })
            finally:
                if root_path and root_path.exists():
                    root_path.unlink()
            if root_idx % 50 == 0 or root_idx == len(roots):
                print(f"PDF_AUDIT {root_idx}/{len(roots)} records={len(records)} elapsed={time.time()-start:.1f}s", flush=True)

    ok = [r for r in records if r["status"] == "ok"]
    summary = {
        "generated_at_local": time.strftime("%Y-%m-%d %H:%M:%S"),
        "scope": "direct PDF files inside the 970 per-announcement ZIPs; nested archives excluded",
        "sample_pages_per_pdf": SAMPLE_PAGES,
        "pdf_records": len(records),
        "readable_pdfs": len(ok),
        "read_errors": sum(r["status"] == "read_error" for r in records),
        "skipped_size_limit": sum(r["status"] == "skipped_size_limit" for r in records),
        "encrypted_pdfs": sum(bool(r.get("encrypted")) for r in ok),
        "ocr_likely_pdfs": sum(bool(r.get("ocr_likely")) for r in ok),
        "low_text_pdfs": sum(bool(r.get("low_text")) for r in ok),
        "ocr_likely_ratio": (sum(bool(r.get("ocr_likely")) for r in ok) / len(ok) if ok else None),
        "low_text_ratio": (sum(bool(r.get("low_text")) for r in ok) / len(ok) if ok else None),
        "elapsed_seconds": time.time() - start,
        "ocr_candidates": [r for r in ok if r.get("ocr_likely")][:100],
        "records": records,
    }
    with args.output.open("w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"WROTE {args.output}", flush=True)


if __name__ == "__main__":
    main()
