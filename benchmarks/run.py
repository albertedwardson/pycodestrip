"""Run isolated before/after microbenchmarks and produce JSON and SVG results."""

# ruff: noqa: E501, PLC0415, S102, S603, T201

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import platform
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

ROOT = Path(__file__).resolve().parent.parent
WORKLOADS = ROOT / "benchmarks" / "workloads"
CASES = {
    "typing_cast": "typing.cast",
    "typing_assert_type": "typing.assert_type",
    "debug_eager": "Disabled DEBUG, f-string",
    "debug_lazy": "Disabled DEBUG, lazy formatting",
    "assertions": "Successful assertion",
    "combined": "Combined development checks",
}


def load_workload(case: str, stripped: bool) -> Callable[[int], int]:
    # Import only in the worker, before measurement, and use the checkout.
    sys.path.insert(0, str(ROOT))
    from pycodestrip import strip_code

    path = WORKLOADS / f"{case}.py"
    source = path.read_text(encoding="utf-8")
    transformed = strip_code(source, filename=path.name)
    if transformed == source:
        raise RuntimeError(f"{case}: no source was transformed")
    namespace: dict[str, Any] = {"__name__": f"benchmark_{case}"}
    exec(compile(transformed if stripped else source, path.name, "exec"), namespace)
    return cast("Callable[[int], int]", namespace["run"])


def worker(
    case: str, stripped: bool, iterations: int, samples: int, target: float
) -> dict[str, Any]:
    run = load_workload(case, stripped)
    if not iterations:
        iterations = 1000
        while True:
            start = time.perf_counter()
            run(iterations)
            if time.perf_counter() - start >= target:
                break
            iterations *= 2
    expected = iterations * (iterations - 1) // 2
    if run(iterations) != expected:
        raise RuntimeError(f"{case}: incorrect checksum")
    timings = []
    for _ in range(samples):
        start = time.perf_counter_ns()
        result = run(iterations)
        elapsed = time.perf_counter_ns() - start
        if result != expected:
            raise RuntimeError(f"{case}: incorrect checksum")
        timings.append(elapsed / iterations)
    return {
        "iterations": iterations,
        "samples_ns_per_iteration": timings,
        "median_ns_per_iteration": statistics.median(timings),
    }


def invoke(
    case: str, stripped: bool, iterations: int, samples: int, target: float
) -> dict[str, Any]:
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        case,
        "--iterations",
        str(iterations),
        "--samples",
        str(samples),
        "--target",
        str(target),
    ]
    if stripped:
        command.append("--stripped")
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    return cast("dict[str, Any]", json.loads(result.stdout))


def make_svg(results: dict[str, Any]) -> str:
    width = 650
    height = 140 + len(results) * 100
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Runtime before and after stripping</title>',
        '<desc id="desc">Bars are scaled separately for each workload. Numbers are measured values.</desc>',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<g font-family="Arial, sans-serif" fill="#1f2937">',
        '<text x="20" y="30" font-size="22" font-weight="bold">Development source vs stripped source</text>',
        '<text x="20" y="54" font-size="13">Microbenchmarks; bars are scaled within each pair. Shorter bars are lower.</text>',
        '<rect x="20" y="69" width="12" height="12" fill="#64748b"/><text x="38" y="80" font-size="13">Original</text>',
        '<rect x="120" y="69" width="12" height="12" fill="#2563eb"/><text x="138" y="80" font-size="13">Stripped</text>',
        '<text x="275" y="105" font-size="15" font-weight="bold">Runtime per iteration (ns)</text>',
    ]
    for index, (case, values) in enumerate(results.items()):
        y = 125 + index * 100
        parts.append(
            f'<text x="20" y="{y + 14}" font-size="14">{html.escape(CASES[case])}</text>'
        )
        before = values["original"]["median_ns_per_iteration"]
        after = values["stripped"]["median_ns_per_iteration"]
        # Preserve a shared scale if the stripped result exceeds the original.
        scale = max(before, after, 1)
        for offset, value, color in (
            (0, before, "#64748b"),
            (25, after, "#2563eb"),
        ):
            bar_width = 205 * value / scale
            label = f"{value:,.1f}"
            parts.append(
                f'<rect x="275" y="{y + offset}" width="{bar_width:.2f}" height="16" fill="{color}"/>'
            )
            parts.append(
                f'<text x="490" y="{y + offset + 13}" font-size="13">{label}</text>'
            )
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "benchmarks" / "results")
    parser.add_argument("--samples", type=int, default=7)
    parser.add_argument(
        "--target",
        type=float,
        default=0.15,
        help="minimum calibration duration in seconds",
    )
    parser.add_argument("--worker", choices=CASES, help=argparse.SUPPRESS)
    parser.add_argument("--iterations", type=int, default=0, help=argparse.SUPPRESS)
    parser.add_argument("--stripped", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.samples < 1 or args.target <= 0 or args.iterations < 0:
        parser.error(
            "samples and target must be positive; iterations must be non-negative"
        )
    if args.worker:
        print(
            json.dumps(
                worker(
                    args.worker,
                    args.stripped,
                    args.iterations,
                    args.samples,
                    args.target,
                )
            )
        )
        return

    results = {}
    for case, label in CASES.items():
        print(f"Measuring {label}...", flush=True)
        original = invoke(case, False, 0, args.samples, args.target)
        stripped = invoke(case, True, original["iterations"], args.samples, args.target)
        results[case] = {"original": original, "stripped": stripped}
    report = {
        "generated_at_utc": dt.datetime.now(dt.UTC).isoformat(),
        "python": sys.version,
        "platform": platform.platform(),
        "processor": platform.processor(),
        "samples": args.samples,
        "calibration_target_seconds": args.target,
        "results": results,
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "results.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    (args.output / "results.svg").write_text(make_svg(results), encoding="utf-8")
    print(f"Wrote {args.output / 'results.json'} and {args.output / 'results.svg'}")


if __name__ == "__main__":
    main()
