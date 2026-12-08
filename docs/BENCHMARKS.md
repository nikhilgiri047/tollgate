# Benchmarks

Measured on the machine below. Re-run with `make benchmark`.

## Machine

- Python: 3.11.9
- Platform: Windows-10-10.0.26300-SP0
- Processor: Intel64 Family 6 Model 151 Stepping 5, GenuineIntel
- CPU count: 8
- Memory: 15.75 GB

## Pure evaluation (in-process, no I/O)

- Iterations: 200,000
- Throughput: **117,989 eval/s**
- Mean: 8.264 µs
- Median: 10.8 µs
- p95: 20.0 µs
- p99: 25.2 µs

## HTTP evaluation (TestClient, single process)

- Requests: 2,000
- Throughput: **1,008 req/s**
- Mean latency: 0.992 ms

## Notes

- The pure number is the cost of one `evaluate()` call against a cached flag,
  including condition evaluation, bucketing and reason selection.
- The HTTP number includes routing, JSON (de)serialisation, auth (open mode here)
  and the in-process metrics counter.
- Counters are process-lifetime and reset on restart; they are not a billing record.
