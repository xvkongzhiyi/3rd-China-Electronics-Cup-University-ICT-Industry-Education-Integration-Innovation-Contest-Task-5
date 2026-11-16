"""Optional cloud OCR backends. No network request is made unless selected explicitly."""

import base64
import io
import json
import re
import time
from collections import defaultdict

from PIL import Image

from .base import Fragment, ParseResult


class CloudOcrError(RuntimeError):
    """Safe error code; never includes credentials or provider response bodies."""


def _request_failure(provider: str, exc: Exception) -> CloudOcrError:
    """Keep only an SDK exception class and machine-readable code for diagnosis."""
    kind = type(exc).__name__
    code = _safe_code(getattr(exc, "code", None))
    return CloudOcrError(f"{provider}_OCR_REQUEST_FAILED:{kind}:{code}")


def _safe_code(value) -> str:
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", value) else "UNKNOWN"


def _image_bytes(image: Image.Image) -> bytes:
    # Both APIs accept JPEG. Tencent limits the base64 representation to 10 MB;
    # leave room for encoding and request metadata without discarding small text.
    prepared = image.convert("RGB")
    for max_edge, quality in ((4000, 90), (3200, 85), (2600, 80), (2100, 75)):
        candidate = prepared.copy()
        candidate.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        candidate.save(output, format="JPEG", quality=quality, optimize=True)
        data = output.getvalue()
        if len(data) <= 6 * 1024 * 1024:
            return data
    raise CloudOcrError("CLOUD_OCR_IMAGE_TOO_LARGE")


def _mapping(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError) as exc:
            raise CloudOcrError("CLOUD_OCR_INVALID_RESPONSE") from exc
    elif hasattr(value, "to_map"):
        value = value.to_map()
    if not isinstance(value, dict):
        raise CloudOcrError("CLOUD_OCR_INVALID_RESPONSE")
    return value


def _aliyun_request(data: bytes, settings):
    if not settings.aliyun_ocr_access_key_id or not settings.aliyun_ocr_access_key_secret.get_secret_value():
        raise CloudOcrError("ALIYUN_OCR_CREDENTIALS_MISSING")
    try:
        from alibabacloud_ocr_api20210707.client import Client
        from alibabacloud_ocr_api20210707 import models
        from alibabacloud_tea_openapi import models as open_api_models
        from alibabacloud_tea_util import models as util_models
    except ImportError as exc:
        raise CloudOcrError("ALIYUN_OCR_SDK_MISSING") from exc
    config = open_api_models.Config(
        access_key_id=settings.aliyun_ocr_access_key_id,
        access_key_secret=settings.aliyun_ocr_access_key_secret.get_secret_value(),
        endpoint="ocr-api.cn-hangzhou.aliyuncs.com",
    )
    request = models.RecognizeAllTextRequest(body=io.BytesIO(data), type="Table")
    runtime = util_models.RuntimeOptions(
        connect_timeout=min(5000, settings.ocr_timeout_seconds * 1000),
        read_timeout=settings.ocr_timeout_seconds * 1000,
        autoretry=False,
    )
    try:
        response = Client(config).recognize_all_text_with_options(request, runtime)
    except Exception as exc:
        raise _request_failure("ALIYUN", exc) from None
    # Aliyun omits Code on success; it is an error field, not a required 200.
    code = getattr(response.body, "code", None)
    if code not in (None, "", "200", 200):
        raise CloudOcrError(f"ALIYUN_OCR_REJECTED:{_safe_code(code)}")
    return _mapping(response.body.data)


def _tencent_request(data: bytes, settings):
    if not settings.tencent_ocr_secret_id or not settings.tencent_ocr_secret_key.get_secret_value():
        raise CloudOcrError("TENCENT_OCR_CREDENTIALS_MISSING")
    try:
        from tencentcloud.common import credential
        from tencentcloud.common.profile.client_profile import ClientProfile
        from tencentcloud.common.profile.http_profile import HttpProfile
        from tencentcloud.ocr.v20181119 import models, ocr_client
    except ImportError as exc:
        raise CloudOcrError("TENCENT_OCR_SDK_MISSING") from exc
    profile = HttpProfile()
    profile.endpoint = "ocr.tencentcloudapi.com"
    profile.reqTimeout = settings.ocr_timeout_seconds
    client_profile = ClientProfile()
    client_profile.httpProfile = profile
    credentials = credential.Credential(
        settings.tencent_ocr_secret_id,
        settings.tencent_ocr_secret_key.get_secret_value(),
    )
    client = ocr_client.OcrClient(credentials, settings.tencent_ocr_region, client_profile)
    request = models.RecognizeTableAccurateOCRRequest()
    request.ImageBase64 = base64.b64encode(data).decode("ascii")
    try:
        response = client.RecognizeTableAccurateOCR(request)
    except Exception as exc:
        raise _request_failure("TENCENT", exc) from None
    return _mapping(response.to_json_string())


def _table_rows(cells, row_key, col_key, text_key):
    rows = defaultdict(list)
    for cell in cells or []:
        if not isinstance(cell, dict):
            continue
        value = str(cell.get(text_key) or "").strip()
        if not value:
            continue
        try:
            row = int(cell.get(row_key, 0))
            col = int(cell.get(col_key, 0))
        except (TypeError, ValueError):
            continue
        rows[row].append((col, value))
    for row in sorted(rows):
        yield row, " | ".join(value for _, value in sorted(rows[row]))


def _aliyun_fragments(payload: dict, page_no: int | None):
    fragments = []
    content = str(payload.get("Content") or "").strip()
    if content:
        fragments.extend(Fragment(line.strip(), page_no=page_no) for line in content.splitlines() if line.strip())
    tables = []
    for sub_image in payload.get("SubImages") or []:
        if isinstance(sub_image, dict):
            tables.extend(((sub_image.get("TableInfo") or {}).get("TableDetails") or []))
    tables.extend(((payload.get("TableInfo") or {}).get("TableDetails") or []))
    for table_no, table in enumerate(tables):
        for row_no, text in _table_rows(table.get("CellDetails"), "RowStart", "ColumnStart", "CellContent"):
            fragments.append(Fragment(text, page_no=page_no, table_no=table_no, row_no=row_no,
                bbox_json=json.dumps({"ocr_provider": "aliyun", "table_row": True})))
    return fragments


def _tencent_fragments(payload: dict, page_no: int | None):
    fragments = []
    table_no = 0
    for detection in payload.get("TableDetections") or []:
        if not isinstance(detection, dict):
            continue
        rows = list(_table_rows(detection.get("Cells"), "RowTl", "ColTl", "Text"))
        is_table = detection.get("Type") in (1, 2, "1", "2")
        for row_no, text in rows:
            fragments.append(Fragment(text, page_no=page_no,
                table_no=table_no if is_table else None,
                row_no=row_no if is_table else None,
                bbox_json=json.dumps({"ocr_provider": "tencent", "table_row": is_table})))
        if is_table:
            table_no += 1
    return fragments


def parse_cloud_image(image: Image.Image, settings, page_no: int | None) -> ParseResult:
    started = time.perf_counter()
    data = _image_bytes(image)
    prepared = time.perf_counter()
    if settings.ocr_provider == "aliyun":
        payload = _aliyun_request(data, settings)
        fragments = _aliyun_fragments(payload, page_no)
        api = "RecognizeAllText(Type=Table)"
    elif settings.ocr_provider == "tencent":
        payload = _tencent_request(data, settings)
        fragments = _tencent_fragments(payload, page_no)
        api = "RecognizeTableAccurateOCR"
    else:
        raise ValueError("UNSUPPORTED_OCR_PROVIDER")
    finished = time.perf_counter()
    return ParseResult(fragments=fragments,
        warnings=[] if fragments else ["OCR_EMPTY"],
        metrics={"ocr_pages": 1, "ocr_provider": settings.ocr_provider, "ocr_api": api,
            "ocr_api_calls": 1,
            "ocr_payload_bytes": len(data), "ocr_prepare_ms": round((prepared-started)*1000),
            "ocr_inference_ms": round((finished-prepared)*1000)})
