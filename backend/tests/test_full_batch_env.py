import pytest

from pathlib import Path


def _loader():
    path = Path(__file__).resolve().parents[2] / "deploy" / "prepare_full_batch_env.py"
    import importlib.util
    spec = importlib.util.spec_from_file_location("prepare_full_batch_env", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_profile_keeps_private_values_and_is_idempotent():
    tool = _loader()
    before = "MODEL_PROVIDER=openai_compatible\nMODEL_API_KEY=private-model\nALIYUN_OCR_ACCESS_KEY_ID=private-id\nALIYUN_OCR_ACCESS_KEY_SECRET=private-secret\nOCR_PROVIDER=tencent\nPARSER_WORKERS=1\n"
    after = tool.updated_environment(before)
    assert "OCR_PROVIDER=aliyun\n" in after
    assert "PDF_OCR_WORKERS=4\n" in after
    assert "BATCH_TELEMETRY_ENABLED=true\n" in after
    assert "MODEL_API_KEY=private-model\n" in after
    assert tool.updated_environment(after) == after


def test_profile_rejects_missing_aliyun_credentials():
    with pytest.raises(ValueError, match="MISSING_PRIVATE_SETTING"):
        _loader().updated_environment("MODEL_PROVIDER=openai_compatible\nMODEL_API_KEY=x\n")
