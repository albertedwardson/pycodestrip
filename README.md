# pycodestrip

pycodestrip is a source-to-source tool for removing selected diagnostic and typing constructs and simplifying Python code. Its built-in transformations retain stripped source as comments on the original lines, so traceback line numbers remain useful. Use it to prepare a build copy while retaining readable development source.

**Transformations can change behavior:** stripped assertions, calls and debug guards no longer evaluate their arguments or conditions, and typing helpers no longer evaluate their type arguments. Review and test the result; do not strip required side effects. Built-in transformations retain original code in comments, so stripping does not hide secrets.

## Benchmarks

![Example runtime benchmark results](benchmarks/results/results.svg)

These microbenchmarks are a snapshot from one environment. See the [benchmark guide](benchmarks/README.md) for the workloads, methodology, and limitations.

## Installation

Requires Python 3.11 or newer.

`pip install pycodestrip`, or `uv tool install pycodestrip`

## Command line

```sh
# Print transformed source without changing the file
pycodestrip src/app.py > build/app.py

# Report files that would change (exit 1 if changes are needed)
pycodestrip --check src/

# Transform a disposable build copy in place
pycodestrip --write --logger logger --logger self.logger build/

# Also strip standalone calls matching these names
pycodestrip --write --function print_debug --function 'trace.*' build/
```

By default, pycodestrip strips assertions and recognized debug logging calls, unwraps certain typing calls, simplifies safe literal conditions, and propagates some constants. Use `--keep-asserts`, `--keep-casts`, `--keep-assert-types`, `--keep-debug-logs`, `--keep-conditions`, or `--keep-constants` to disable the corresponding rules. Other enabled rules can still change or remove the same code. The [usage reference](docs/usage.md#cli-and-transformation-behavior) describes matching, limits, and exit codes.

The CLI, runtime decorator, codec, and build adapters share project options:

```toml
[tool.pycodestrip]
asserts = false
logger_names = ["logger"]
```

The CLI, decorator and codec read `pyproject.toml` from the current working
directory. The CLI also accepts `--config FILE`. See the
[configuration reference](docs/usage.md#project-configuration) for precedence
and for using configuration with the Python source API.

## Build adapters

Transform Python files as part of a standard wheel build with Hatchling or
setuptools. Add `pycodestrip` to the project's build requirements; it does not
need to be a runtime dependency. Editable installs continue to use the original
source. See the [build adapter reference](docs/usage.md#build-adapters) for
configuration, file selection, and source distribution behavior.

## Python API

```python
from pycodestrip import StripOptions, strip_code

output = strip_code(source, filename="app.py", options=StripOptions(
    logger_names=("logger",), function_names=("print_debug", "trace.*"),
))
```

`strip_code` returns a string without writing files and raises an exception for invalid Python. You can also compose [custom rules and presets](docs/usage.md#custom-rules-and-presets).

## Runtime decorator

```python
from pycodestrip import StripOptions, pycodestrip

@pycodestrip
def calculate(value):
    assert value > 0
    return value * 2

@pycodestrip(options=StripOptions(asserts=False))
class Worker:
    def run(self):
        return calculate(3)
```

The decorator transforms source-backed functions and classes in place without rerunning their definitions. See the [runtime decorator details](docs/usage.md#runtime-decorator-details) for supported objects and limitations.

## Source encoding

Register the codec before loading a UTF-8 file that uses its encoding declaration:

```python
# coding: pycodestrip
assert False  # removed before compilation
print("This runs")
```

For example, launch the file with:

```sh
python -c 'from pycodestrip import register_codec; register_codec(); import runpy, sys; runpy.run_path(sys.argv[1], run_name="__main__")' app.py
```

See the [source codec details](docs/usage.md#source-codec-details) for registration, caching, and entry-script usage.

## More information

- [Usage reference](docs/usage.md): transformation behavior, custom rules, and adapter limitations.
- [Development guide](AGENTS.md): tests, tooling, fixtures, and architecture.
