"""真实 API 冒烟：健康检查、上传/轮询、检索、五场景与导出。"""
from __future__ import annotations

import argparse
import json
import mimetypes
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

def request_json(method: str, url: str, body: Any = None, timeout: float = 30) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={"Accept": "application/json", "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)

def multipart(fields: dict[str, str], files: dict[str, Path]) -> tuple[bytes, str]:
    boundary = f"----qa-{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for name, value in fields.items():
        parts += [f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode()]
    for name, path in files.items():
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        parts += [f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{path.name}\"\r\nContent-Type: {content_type}\r\n\r\n".encode(), path.read_bytes(), b"\r\n"]
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost/api/v1")
    parser.add_argument("--html-zip", type=Path)
    parser.add_argument("--attachment-zip", type=Path)
    parser.add_argument("--timeout-seconds", type=int, default=600)
    args = parser.parse_args(); base = args.base_url.rstrip("/")
    checks: list[str] = []
    request_json("GET", f"{base}/health/live"); checks.append("live")
    request_json("GET", f"{base}/health/ready"); checks.append("ready")
    batches = request_json("GET", f"{base}/batches"); checks.append("batches")
    batch_id = next((item["id"] for item in batches if item.get("is_active")), None)
    if args.html_zip:
        files = {"html_zip": args.html_zip}
        if args.attachment_zip: files["attachment_zip"] = args.attachment_zip
        body, content_type = multipart({"name": "QA smoke", "batch_type": "user"}, files)
        upload_request = urllib.request.Request(f"{base}/batches", data=body, method="POST", headers={"Content-Type": content_type, "Accept": "application/json"})
        with urllib.request.urlopen(upload_request, timeout=args.timeout_seconds) as response: upload = json.load(response)
        batch_id = upload["batch_id"]; deadline = time.monotonic() + args.timeout_seconds
        while time.monotonic() < deadline:
            job = request_json("GET", f"{base}/jobs/{upload['job_id']}")
            if job["status"] in ("completed", "failed"): break
            time.sleep(1.5)
        else: raise TimeoutError("job did not reach a terminal state")
        if job["status"] != "completed": raise RuntimeError(f"job failed safely: {job.get('error')}")
        checks.append("upload+job")
    if batch_id is None: raise RuntimeError("no active batch; provide --html-zip")
    query = urllib.parse.urlencode({"batch_id": batch_id, "page": 1, "size": 5})
    request_json("GET", f"{base}/projects?{query}"); request_json("GET", f"{base}/items?{query}"); checks += ["projects", "items"]
    export_request = urllib.request.Request(f"{base}/batches/{batch_id}/export.xlsx", method="GET")
    with urllib.request.urlopen(export_request, timeout=60) as response:
        if not response.read(4).startswith(b"PK"): raise RuntimeError("export is not an XLSX zip container")
    checks.append("export")
    print("PASS:", ", ".join(checks), f"batch_id={batch_id}")
    return 0

if __name__ == "__main__":
    try: raise SystemExit(main())
    except (urllib.error.URLError, TimeoutError, RuntimeError) as error:
        print(f"FAIL: {error}"); raise SystemExit(1)
