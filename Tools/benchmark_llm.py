"""Reproducible R11 benchmark aggregation and model-selection rules."""

from __future__ import annotations

import math
import statistics
from typing import Iterable


def nearest_rank(values: Iterable[float], percentile: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("at least one timing is required")
    return ordered[max(0, math.ceil(percentile * len(ordered)) - 1)]


def summarize_run(correct: int, total: int, latencies: list[float], ram: int, vram: int) -> dict:
    if total <= 0 or not 0 <= correct <= total:
        raise ValueError("invalid accuracy counts")
    return {
        "correct": correct,
        "total": total,
        "accuracy": correct / total,
        "p50_latency_s": nearest_rank(latencies, 0.50),
        "p95_latency_s": nearest_rank(latencies, 0.95),
        "peak_ram_bytes": int(ram),
        "peak_vram_bytes": int(vram),
    }


def aggregate_model(name: str, license_id: str, runs: list[dict]) -> dict:
    if len(runs) < 3:
        raise ValueError("S11.1 requires at least three runs per condition")
    metrics = {}
    for key in ("accuracy", "p50_latency_s", "p95_latency_s", "peak_ram_bytes", "peak_vram_bytes"):
        values = [float(run[key]) for run in runs]
        metrics[key] = {
            "mean": statistics.mean(values),
            "sample_sd": statistics.stdev(values),
        }
    return {"model": name, "license": license_id, "runs": runs, "metrics": metrics}


def select_model(candidates: list[dict], latency_limit: float, ram_limit: int, vram_limit: int) -> dict | None:
    eligible = [
        item for item in candidates
        if item.get("license") not in {"NOASSERTION", "UNKNOWN", None}
        and item["metrics"]["p95_latency_s"]["mean"] <= latency_limit
        and item["metrics"]["peak_ram_bytes"]["mean"] <= ram_limit
        and item["metrics"]["peak_vram_bytes"]["mean"] <= vram_limit
    ]
    if not eligible:
        return None
    return max(
        eligible,
        key=lambda item: (
            item["metrics"]["accuracy"]["mean"],
            -item["metrics"]["p95_latency_s"]["mean"],
            -item["metrics"]["peak_ram_bytes"]["mean"],
        ),
    )
