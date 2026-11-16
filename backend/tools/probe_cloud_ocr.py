"""One-page OCR probe; never prints or stores credentials."""

import argparse
import json
import time
from pathlib import Path

from app.core.config import Settings
from app.parsers.cloud_ocr import CloudOcrError
from app.parsers.image import parse_image


def main():
    parser = argparse.ArgumentParser(description="Probe one image or one PDF page with a selected OCR provider")
    parser.add_argument("source", type=Path)
    parser.add_argument("--provider", choices=("local", "aliyun", "tencent"), required=True)
    parser.add_argument("--page", type=int, default=1, help="PDF page number, starting at 1")
    parser.add_argument("--confirm-billable", action="store_true",
                        help="Required for cloud providers; one request may incur a fee")
    parser.add_argument("--output", type=Path, help="Optional private JSON result path")
    args = parser.parse_args()
    if args.provider != "local" and not args.confirm_billable:
        parser.error("Cloud OCR may be billable; pass --confirm-billable to make one request")
    if args.page < 1:
        parser.error("--page must be at least 1")
    data = args.source.read_bytes()
    page_no = None
    if args.source.suffix.lower() == ".pdf":
        import pymupdf
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if args.page > len(document):
                parser.error("--page exceeds PDF page count")
            data = document[args.page - 1].get_pixmap(matrix=pymupdf.Matrix(1.8, 1.8)).tobytes("png")
        page_no = args.page
    settings = Settings(ocr_provider=args.provider, ocr_fallback_local=False)
    started = time.perf_counter()
    try:
        result = parse_image(data, page_no=page_no, settings=settings)
    except CloudOcrError as exc:
        parser.exit(2, f"{exc}\n")
    summary = {"provider": args.provider, "source": args.source.name, "page": page_no,
               "elapsed_ms": round((time.perf_counter() - started) * 1000),
               "fragments": len(result.fragments), "warnings": result.warnings,
               "metrics": result.metrics}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
