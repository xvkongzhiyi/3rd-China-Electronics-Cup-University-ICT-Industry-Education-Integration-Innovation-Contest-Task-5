"""Read-only OCR benchmark for one PDF inside an official attachment ZIP.

Run in separate processes for each setting so ONNX sessions cannot be reused.
The output fingerprint lets operators detect changed OCR text before tuning.
"""
import argparse
import hashlib
import json
import os
import time
import zipfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('--member-index', type=int, required=True)
    parser.add_argument('--ocr-workers', type=int, default=1)
    parser.add_argument('--min-parallel-pages', type=int, default=64)
    parser.add_argument('--intra-threads', type=int, choices=range(1, 9), default=2)
    parser.add_argument('--max-pages', type=int, default=1000)
    args = parser.parse_args()
    os.environ['ICT_OCR_INTRA_THREADS'] = str(args.intra_threads)

    from app.core.config import Settings
    from app.parsers.pdf import parse_pdf

    with zipfile.ZipFile(args.archive) as archive:
        member = archive.infolist()[args.member_index]
        source = archive.read(member)
    settings = Settings(ocr_enabled=True, vision_enabled=False,
        pdf_ocr_workers=args.ocr_workers,
        pdf_ocr_parallel_min_pages=args.min_parallel_pages,
        max_pdf_pages=args.max_pages)
    began = time.perf_counter()
    result = parse_pdf(source, settings, source_name=member.filename)
    output = {
        'archive_bytes': args.archive.stat().st_size,
        'member_index': args.member_index,
        'member_sha256': hashlib.sha256(source).hexdigest(),
        'elapsed_seconds': round(time.perf_counter() - began, 3),
        'ocr_pages': result.metrics['ocr_pages'],
        'ocr_workers': args.ocr_workers,
        'intra_threads': args.intra_threads,
        'parallel_ocr_workers_used': result.metrics.get('parallel_ocr_workers', 1),
        'text_sha256': hashlib.sha256('\n'.join(f.text for f in result.fragments).encode()).hexdigest(),
        'fragment_count': len(result.fragments),
        'warnings': result.warnings,
        'page_timings': result.metrics.get('ocr_page_timings', []),
    }
    print(json.dumps(output, ensure_ascii=True))


if __name__ == '__main__':
    main()
