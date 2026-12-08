import json

from app.services.pipeline_profile import PipelineProfile


def test_pipeline_profile_records_model_occupancy(monkeypatch, tmp_path):
    import app.services.pipeline_profile as module

    ticks = iter((0, 10_000_000, 20_000_000, 30_000_000, 40_000_000, 50_000_000))
    monkeypatch.setattr(module.time, "perf_counter_ns", lambda: next(ticks))
    profile = PipelineProfile(tmp_path, 7, 2)
    profile.record("model_submit")
    profile.record("model_submit")
    profile.record("model_done")
    profile.record("model_done")
    profile.close()

    saved = json.loads((tmp_path / "7" / "pipeline-profile.json").read_text())
    assert saved["max_active_model"] == 2
    assert saved["mean_active_model"] == 0.8
    assert saved["fraction_at_model_limit"] == 0.2
    assert saved["active_time_ms"] == {"0": 20.0, "1": 20.0, "2": 10.0}
