"""Small, opt-in timeline for benchmarking a single ingestion job."""

from __future__ import annotations

import time
from collections import defaultdict
from pathlib import Path

from app.parsers.registry import atomic_json


class PipelineProfile:
    def __init__(self, cache_dir: Path, batch_id: int, model_limit: int) -> None:
        self.path = cache_dir / str(batch_id) / "pipeline-profile.json"
        self.model_limit = model_limit
        self.started_ns = time.perf_counter_ns()
        self.last_ns = self.started_ns
        self.active_model = 0
        self.max_active_model = 0
        self.active_time_ms: dict[int, float] = defaultdict(float)
        self.events: list[dict[str, object]] = []

    def record(self, kind: str) -> None:
        now = time.perf_counter_ns()
        self.active_time_ms[self.active_model] += (now - self.last_ns) / 1_000_000
        self.last_ns = now
        if kind == "model_submit":
            self.active_model += 1
            self.max_active_model = max(self.max_active_model, self.active_model)
        elif kind == "model_done":
            self.active_model = max(0, self.active_model - 1)
        self.events.append({
            "at_ms": round((now - self.started_ns) / 1_000_000, 3),
            "kind": kind,
            "active_model": self.active_model,
        })

    def close(self) -> None:
        self.record("job_end")
        elapsed_ms = (self.last_ns - self.started_ns) / 1_000_000
        weighted = sum(level * duration for level, duration in self.active_time_ms.items())
        atomic_json(self.path, {
            "elapsed_ms": round(elapsed_ms, 3),
            "model_limit": self.model_limit,
            "max_active_model": self.max_active_model,
            "mean_active_model": round(weighted / elapsed_ms, 3) if elapsed_ms else 0,
            "fraction_at_model_limit": round(
                self.active_time_ms[self.model_limit] / elapsed_ms, 4
            ) if elapsed_ms else 0,
            "active_time_ms": {str(level): round(duration, 3) for level, duration in self.active_time_ms.items()},
            "events": self.events,
        })
