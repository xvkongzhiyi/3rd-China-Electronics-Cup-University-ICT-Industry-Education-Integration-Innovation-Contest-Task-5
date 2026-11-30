"""Select the audited Aliyun full-batch profile without printing private values.

Run only against a private deployment copy, never against the repository example.
"""

from __future__ import annotations

import argparse
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path


PROFILE = {
    "OCR_PROVIDER": "aliyun",
    "MODEL_NAME": "deepseek-flash",
    "MODEL_MAX_CONCURRENCY": "8",
    "PARSER_WORKERS": "2",
    "PDF_OCR_WORKERS": "4",
    "PDF_OCR_GLOBAL_WORKERS": "4",
    "PARSER_PREFETCH_WORKERS": "1",
    "ICT_OCR_INTRA_THREADS": "1",
    "PIPELINE_PROFILE_ENABLED": "true",
    "BATCH_TELEMETRY_ENABLED": "true",
    "BATCH_TELEMETRY_INTERVAL_SECONDS": "15",
    "OCR_FALLBACK_LOCAL": "false",
}


def updated_environment(source: str) -> str:
    lines = source.splitlines(keepends=True)
    existing = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        existing[key.strip()] = value.strip().strip('"\'')
    for key in ("ALIYUN_OCR_ACCESS_KEY_ID", "ALIYUN_OCR_ACCESS_KEY_SECRET", "MODEL_API_KEY"):
        if not existing.get(key):
            raise ValueError(f"MISSING_PRIVATE_SETTING:{key}")
    if existing.get("MODEL_PROVIDER") != "openai_compatible":
        raise ValueError("MODEL_PROVIDER_MUST_BE_OPENAI_COMPATIBLE")
    out = []
    seen = set()
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in PROFILE and not line.lstrip().startswith("#"):
            if key in seen:
                raise ValueError(f"DUPLICATE_SETTING:{key}")
            out.append(f"{key}={PROFILE[key]}\n")
            seen.add(key)
        else:
            out.append(line)
    if out and not out[-1].endswith("\n"):
        out[-1] += "\n"
    out.extend(f"{key}={value}\n" for key, value in PROFILE.items() if key not in seen)
    return "".join(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("env_file", type=Path)
    args = parser.parse_args()
    path = args.env_file.resolve(strict=True)
    if path.name != ".env" or not path.is_file():
        raise SystemExit("Expected an existing private deployment .env")
    original = path.read_text(encoding="utf-8")
    updated = updated_environment(original)
    if updated == original:
        print("Aliyun full-batch profile already selected")
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = path.with_name(f".env.before-aliyun-full-{stamp}")
    with backup.open("x", encoding="utf-8") as stream:
        stream.write(original)
    os.chmod(backup, 0o600)
    descriptor, temporary = tempfile.mkstemp(prefix=".env.pending-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(updated)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print("Selected Aliyun full-batch profile; private backup created; no secret values printed")


if __name__ == "__main__":
    main()
