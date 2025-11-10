# Runtime benchmarks

These examples compare readable development code with the same source passed through `pycodestrip.strip_code` using its default options. The workloads are in [workloads](workloads/); the transformer retains the removed lines as comments in the output. Each workload computes the same checksum in both versions. The runner checks that each source changes, but does not check that every intended call and assertion is removed. Tests cover the underlying transformations separately.

![Example runtime results](results/results.svg)

The chart is a snapshot from one run; its [raw results](results/results.json) include Python and platform details, iteration counts and every timing sample. Run it on your target environment for relevant numbers:

```sh
uv sync
uv run python benchmarks/run.py
# Save elsewhere, or adjust the number of timing samples:
uv run python benchmarks/run.py --samples 9 --output /tmp/pycodestrip-results
```

No plotting package is needed. The runner writes `results.json` and `results.svg` to the output directory. The default output directory is `benchmarks/results`, so a new run replaces the checked-in snapshot. Close other demanding programs and repeat the run to assess noise; the suite is not a statistical performance certification.

## What is measured

Each iteration adds an integer to a checksum. Individual examples add `typing.cast`, `typing.assert_type`, a successful `assert`, a disabled DEBUG call with an f-string, or a disabled DEBUG call using logging's lazy formatting. The combined example uses all four development constructs together. Loggers are set to WARNING, so these examples isolate disabled DEBUG calls; they do not measure writing logs. The eager example formats a 4 KiB payload on every iteration. The lazy example uses the same payload but leaves message formatting to logging, which does not format it when DEBUG is disabled. Arguments to a lazy log call are still evaluated before the call.

The typing examples measure the *runtime calls* to `cast` and `assert_type`, which return their value unchanged. They do not measure type annotations or claim that annotations themselves slow down a hot loop. Run without Python's `-O` or `PYTHONOPTIMIZE` if measuring assertion overhead: optimization removes assertions from the original workload as well. The shared loop and checksum remain in both versions, so timings include useful work as well as the selected construct. Results depend on the amount of useful work and should not be extrapolated directly to a real application.

By default, the runner calibrates the iteration count on the original source to at least 0.15 seconds, then uses that same count for both versions. Each version runs in a separate Python process, with imports, source transformation, compilation, setup and a warm-up outside the timed samples. Bars show the median elapsed nanoseconds per iteration from seven samples by default. `--target` and `--samples` change these defaults. Original runs precede stripped runs, so scheduling, CPU frequency and other system activity can bias comparisons. Each pair of bars has its own scale; use the printed values to compare different workloads.

Transformation time, startup cost, installation size, and memory usage are outside these measurements.

See the [usage safety warning](../README.md#pycodestrip) before applying transformations to a build.
