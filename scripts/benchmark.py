"""Benchmark for Tollgate.

Two numbers matter for a flag service: how fast one evaluation is (it sits on the hot
path of every request your application makes) and how many evaluations per second the
HTTP endpoint sustains. Both are measured here, against a flag set that exercises every
gate (kill switch, override, rule, rollout), and the machine spec is printed so the
numbers are reproducible rather than marketing.
"""

from __future__ import annotations

import json
import platform
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tollgate.db import Database
from tollgate.evaluator import evaluate
from tollgate.models import Flag
from tollgate.seed import demo_flags
from tollgate.store import Store


def machine_spec() -> dict:
    import os

    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        "cpu_count": os.cpu_count(),
        "memory_gb": None,
    }


def memory_gb() -> float | None:
    try:
        import psutil

        return round(psutil.virtual_memory().total / (1024 ** 3), 2)
    except Exception:
        return None


def pure_benchmark(iterations: int = 200_000) -> dict:
    import tempfile

    with tempfile.TemporaryDirectory() as directory:
        database = Database(Path(directory) / "bench.db")
        store = Store(database)
        for flag in demo_flags():
            store.create(flag, actor="bench")
        flags = {flag.key: flag for flag in store.list_flags()}
        contexts = [
            {"key": "user-1", "role": "staff"},
            {"key": "user-2", "country": "NL"},
            {"key": "user-3", "plan": "pro"},
            {"key": "user-4"},
            {"key": "user-5", "role": "viewer"},
        ]
        flag_keys = list(flags)
        # warm up
        for _ in range(1000):
            evaluate(flags[flag_keys[0]], "production", contexts[0])
        samples: list[float] = []
        started = time.perf_counter()
        for index in range(iterations):
            flag = flags[flag_keys[index % len(flag_keys)]]
            context = contexts[index % len(contexts)]
            t0 = time.perf_counter()
            evaluate(flag, "production", context)
            samples.append(time.perf_counter() - t0)
        elapsed = time.perf_counter() - started
        samples.sort()
        database.close()
        return {
            "iterations": iterations,
            "elapsed_seconds": round(elapsed, 4),
            "evaluations_per_second": round(iterations / elapsed, 1),
            "mean_microseconds": round(statistics.mean(samples) * 1_000_000, 3),
            "median_microseconds": round(statistics.median(samples) * 1_000_000, 3),
            "p95_microseconds": round(samples[int(0.95 * len(samples))] * 1_000_000, 3),
            "p99_microseconds": round(samples[int(0.99 * len(samples))] * 1_000_000, 3),
        }


def http_benchmark(requests_count: int = 2000) -> dict:
    import os
    import tempfile

    directory = tempfile.mkdtemp()
    os.environ["TOLLGATE_DATA_DIR"] = directory
    os.environ["TOLLGATE_DATABASE"] = str(Path(directory) / "tollgate.db")
    os.environ["TOLLGATE_SEED_DEMO"] = "true"
    os.environ["TOLLGATE_RATE_LIMIT"] = "100000"
    from tollgate.config import Config
    from tollgate.main import create_app

    config = Config.from_env()
    app = create_app(config)
    from fastapi.testclient import TestClient

    payload = {
        "flag": "checkout-redesign",
        "context": {"key": "user-1", "role": "staff"},
        "environment": "production",
    }
    with TestClient(app) as client:
        # warm up
        for _ in range(50):
            response = client.post("/api/v1/evaluate", json=payload)
            assert response.status_code == 200
        started = time.perf_counter()
        for _ in range(requests_count):
            response = client.post("/api/v1/evaluate", json=payload)
            assert response.status_code == 200
        elapsed = time.perf_counter() - started
    try:
        Path(config.database_path).unlink(missing_ok=True)
        Path(directory).rmdir()
    except Exception:
        pass
    return {
        "requests": requests_count,
        "elapsed_seconds": round(elapsed, 4),
        "requests_per_second": round(requests_count / elapsed, 1),
        "mean_milliseconds": round((elapsed / requests_count) * 1000, 3),
    }


def main() -> int:
    spec = machine_spec()
    spec["memory_gb"] = memory_gb()
    pure = pure_benchmark()
    http = http_benchmark()
    report = {"machine": spec, "pure_evaluation": pure, "http_evaluation": http}
    print(json.dumps(report, indent=2))
    output = ROOT / "docs" / "BENCHMARKS.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Benchmarks",
        "",
        "Measured on the machine below. Re-run with `make benchmark`.",
        "",
        "## Machine",
        "",
        f"- Python: {spec['python']}",
        f"- Platform: {spec['platform']}",
        f"- Processor: {spec['processor']}",
        f"- CPU count: {spec['cpu_count']}",
        f"- Memory: {spec['memory_gb']} GB",
        "",
        "## Pure evaluation (in-process, no I/O)",
        "",
        f"- Iterations: {pure['iterations']:,}",
        f"- Throughput: **{pure['evaluations_per_second']:,.0f} eval/s**",
        f"- Mean: {pure['mean_microseconds']} µs",
        f"- Median: {pure['median_microseconds']} µs",
        f"- p95: {pure['p95_microseconds']} µs",
        f"- p99: {pure['p99_microseconds']} µs",
        "",
        "## HTTP evaluation (TestClient, single process)",
        "",
        f"- Requests: {http['requests']:,}",
        f"- Throughput: **{http['requests_per_second']:,.0f} req/s**",
        f"- Mean latency: {http['mean_milliseconds']} ms",
        "",
        "## Notes",
        "",
        "- The pure number is the cost of one `evaluate()` call against a cached flag,",
        "  including condition evaluation, bucketing and reason selection.",
        "- The HTTP number includes routing, JSON (de)serialisation, auth (open mode here)",
        "  and the in-process metrics counter.",
        "- Counters are process-lifetime and reset on restart; they are not a billing record.",
    ]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
