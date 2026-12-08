import io
import sys
from types import ModuleType, SimpleNamespace

import pytest
from PIL import Image

from app.core.config import Settings
from app.parsers import cloud_ocr
from app.parsers.image import parse_image
from app.parsers.registry import _parse_identity, parse_document


def image_bytes():
    output = io.BytesIO()
    Image.new("RGB", (800, 900), "white").save(output, format="PNG")
    return output.getvalue()


def test_aliyun_table_and_prose_are_traceable(monkeypatch):
    monkeypatch.setattr(cloud_ocr, "_aliyun_request", lambda data, settings: {
        "Content": "采购单位：测试医院\n报价明细",
        "SubImages": [{"TableInfo": {"TableDetails": [{"CellDetails": [
            {"RowStart": 0, "ColumnStart": 1, "CellContent": "单价"},
            {"RowStart": 0, "ColumnStart": 0, "CellContent": "产品"},
            {"RowStart": 1, "ColumnStart": 0, "CellContent": "设备A"},
            {"RowStart": 1, "ColumnStart": 1, "CellContent": "100元"},
        ]}]}}],
    })
    result = parse_image(image_bytes(), page_no=3, settings=Settings(ocr_provider="aliyun"))
    assert result.metrics["ocr_provider"] == "aliyun"
    assert result.metrics["ocr_payload_bytes"] < 6 * 1024 * 1024
    assert any(f.text == "采购单位：测试医院" and f.page_no == 3 for f in result.fragments)
    assert [(f.row_no, f.text) for f in result.fragments if f.table_no == 0] == [
        (0, "产品 | 单价"), (1, "设备A | 100元")]


def test_tencent_v3_table_and_non_table_text(monkeypatch):
    monkeypatch.setattr(cloud_ocr, "_tencent_request", lambda data, settings: {
        "TableDetections": [
            {"Type": 0, "Cells": [{"RowTl": 0, "ColTl": 0, "Text": "采购公告"}]},
            {"Type": 1, "Cells": [
                {"RowTl": 0, "ColTl": 1, "Text": "价格"},
                {"RowTl": 0, "ColTl": 0, "Text": "名称"},
                {"RowTl": 1, "ColTl": 0, "Text": "仪器"},
                {"RowTl": 1, "ColTl": 1, "Text": "200元"},
            ]},
        ]
    })
    result = parse_image(image_bytes(), page_no=2, settings=Settings(ocr_provider="tencent"))
    assert result.metrics["ocr_api"] == "RecognizeTableAccurateOCR"
    assert result.fragments[0].text == "采购公告" and result.fragments[0].table_no is None
    assert [(f.row_no, f.text) for f in result.fragments if f.table_no == 0] == [
        (0, "名称 | 价格"), (1, "仪器 | 200元")]
    assert all(f.page_no == 2 for f in result.fragments)


def test_cloud_failure_is_not_silently_mixed_with_local(monkeypatch):
    def failed(*args):
        raise cloud_ocr.CloudOcrError("TENCENT_OCR_REQUEST_FAILED")
    monkeypatch.setattr(cloud_ocr, "_tencent_request", failed)
    with pytest.raises(cloud_ocr.CloudOcrError, match="TENCENT_OCR_REQUEST_FAILED"):
        parse_image(image_bytes(), settings=Settings(ocr_provider="tencent"))


def test_explicit_local_fallback_is_labeled(monkeypatch):
    def failed(*args):
        raise cloud_ocr.CloudOcrError("ALIYUN_OCR_REQUEST_FAILED")
    monkeypatch.setattr(cloud_ocr, "_aliyun_request", failed)
    monkeypatch.setattr("app.parsers.image.ocr_engine", lambda: lambda array: ([], None))
    result = parse_image(image_bytes(), settings=Settings(ocr_provider="aliyun", ocr_fallback_local=True))
    assert result.metrics["ocr_provider"] == "local_fallback"
    assert "CLOUD_OCR_FALLBACK_LOCAL" in result.warnings
    assert "ALIYUN_OCR_REQUEST_FAILED" in result.warnings


def test_missing_keys_do_not_trigger_network_or_fallback():
    settings = Settings(ocr_provider="aliyun", ocr_fallback_local=True,
                        aliyun_ocr_access_key_id="", aliyun_ocr_access_key_secret="")
    with pytest.raises(cloud_ocr.CloudOcrError, match="ALIYUN_OCR_CREDENTIALS_MISSING"):
        parse_image(image_bytes(), settings=settings)


def test_empty_cloud_result_can_explicitly_fall_back(monkeypatch):
    monkeypatch.setattr(cloud_ocr, "_tencent_request", lambda data, settings: {"TableDetections": []})
    monkeypatch.setattr("app.parsers.image.ocr_engine", lambda: lambda array: ([], None))
    result = parse_image(image_bytes(), settings=Settings(ocr_provider="tencent", ocr_fallback_local=True))
    assert "CLOUD_OCR_EMPTY" in result.warnings
    assert result.metrics["ocr_provider"] == "local_fallback"


def test_parser_cache_separates_local_and_cloud():
    data = image_bytes()
    names = [Settings(ocr_provider=name) for name in ("local", "aliyun", "tencent")]
    digests = [_parse_identity(data, "sample.png", settings)[1] for settings in names]
    assert len(set(digests)) == 3
    assert _parse_identity(data, "sample.png", Settings(ocr_provider="tencent",
        tencent_ocr_region="ap-shanghai"))[1] != digests[2]


def test_cloud_fallback_does_not_poison_parse_cache(monkeypatch, tmp_path):
    def failed(*args):
        raise cloud_ocr.CloudOcrError("ALIYUN_OCR_REQUEST_FAILED")
    monkeypatch.setattr(cloud_ocr, "_aliyun_request", failed)
    monkeypatch.setattr("app.parsers.image.ocr_engine", lambda: lambda array: ([], None))
    settings = Settings(cache_dir=tmp_path, ocr_provider="aliyun", ocr_fallback_local=True)
    data = image_bytes()
    digest = _parse_identity(data, "sample.png", settings)[1]
    result = parse_document(data, "sample.png", settings, batch_id=7)
    assert "CLOUD_OCR_FALLBACK_LOCAL" in result.warnings
    assert not (tmp_path / "7" / "parse" / f"{digest}.json").exists()


def test_payload_size_bound():
    data = cloud_ocr._image_bytes(Image.new("RGB", (800, 900), "white"))
    assert data.startswith(b"\xff\xd8") and len(data) < 6 * 1024 * 1024


def test_request_failure_only_exposes_safe_class_and_code():
    class ProviderError(Exception):
        code = "InvalidAccessKeyId.NotFound"

    failure = cloud_ocr._request_failure("ALIYUN", ProviderError("secret=never-print"))
    assert str(failure) == "ALIYUN_OCR_REQUEST_FAILED:ProviderError:InvalidAccessKeyId.NotFound"
    assert "secret" not in str(failure)


def test_aliyun_sdk_request_uses_table_type_and_binary_body(monkeypatch):
    captured = {}
    package = ModuleType("alibabacloud_ocr_api20210707")
    client_module = ModuleType(package.__name__ + ".client")
    models_module = ModuleType(package.__name__ + ".models")
    openapi_package = ModuleType("alibabacloud_tea_openapi")
    openapi_models = ModuleType(openapi_package.__name__ + ".models")
    util_package = ModuleType("alibabacloud_tea_util")
    util_models = ModuleType(util_package.__name__ + ".models")

    class Client:
        def __init__(self, config):
            captured["config"] = config

        def recognize_all_text_with_options(self, request, runtime):
            captured["request"] = request
            captured["runtime"] = runtime
            return SimpleNamespace(body=SimpleNamespace(data='{"Content":"测试"}'))

    client_module.Client = Client
    models_module.RecognizeAllTextRequest = lambda **kw: SimpleNamespace(**kw)
    openapi_models.Config = lambda **kw: SimpleNamespace(**kw)
    util_models.RuntimeOptions = lambda **kw: SimpleNamespace(**kw)
    package.models = models_module
    openapi_package.models = openapi_models
    util_package.models = util_models
    for module in (package, client_module, models_module, openapi_package,
                   openapi_models, util_package, util_models):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    settings = Settings(ocr_provider="aliyun", aliyun_ocr_access_key_id="test-id",
                        aliyun_ocr_access_key_secret="test-secret")
    assert cloud_ocr._aliyun_request(b"image", settings)["Content"] == "测试"
    assert captured["request"].type == "Table"
    assert captured["request"].body.read() == b"image"
    assert captured["config"].endpoint == "ocr-api.cn-hangzhou.aliyuncs.com"

    Client.recognize_all_text_with_options = lambda self, request, runtime: SimpleNamespace(
        body=SimpleNamespace(code="noPermission", data=None))
    with pytest.raises(cloud_ocr.CloudOcrError, match="ALIYUN_OCR_REJECTED:noPermission"):
        cloud_ocr._aliyun_request(b"image", settings)


def test_tencent_sdk_request_uses_v3_and_mainland_region(monkeypatch):
    captured = {}
    root = ModuleType("tencentcloud")
    common = ModuleType("tencentcloud.common")
    credential = ModuleType("tencentcloud.common.credential")
    profile = ModuleType("tencentcloud.common.profile")
    client_profile = ModuleType("tencentcloud.common.profile.client_profile")
    http_profile = ModuleType("tencentcloud.common.profile.http_profile")
    ocr = ModuleType("tencentcloud.ocr")
    version = ModuleType("tencentcloud.ocr.v20181119")
    models = ModuleType("tencentcloud.ocr.v20181119.models")
    ocr_client = ModuleType("tencentcloud.ocr.v20181119.ocr_client")

    class OcrClient:
        def __init__(self, credentials, region, client_profile_value):
            captured["region"] = region
            captured["profile"] = client_profile_value

        def RecognizeTableAccurateOCR(self, request):
            captured["request"] = request
            return SimpleNamespace(to_json_string=lambda: '{"TableDetections":[]}')

    credential.Credential = lambda *args: args
    client_profile.ClientProfile = lambda: SimpleNamespace()
    http_profile.HttpProfile = lambda: SimpleNamespace()
    models.RecognizeTableAccurateOCRRequest = lambda: SimpleNamespace()
    ocr_client.OcrClient = OcrClient
    common.credential = credential
    version.models = models
    version.ocr_client = ocr_client
    for module in (root, common, credential, profile, client_profile, http_profile,
                   ocr, version, models, ocr_client):
        monkeypatch.setitem(sys.modules, module.__name__, module)
    settings = Settings(ocr_provider="tencent", tencent_ocr_secret_id="test-id",
                        tencent_ocr_secret_key="test-secret")
    assert cloud_ocr._tencent_request(b"image", settings) == {"TableDetections": []}
    assert captured["region"] == "ap-guangzhou"
    assert captured["profile"].httpProfile.endpoint == "ocr.tencentcloudapi.com"
    import base64
    assert base64.b64decode(captured["request"].ImageBase64) == b"image"
