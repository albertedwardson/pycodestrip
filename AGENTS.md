# Development guide

This file covers the contributor workflow and internal architecture. For public usage, see the [README](README.md) and [usage reference](docs/usage.md).

## Tests and development commands

Install `uv`, `just`, and `prek` separately (for example, `uv tool install prek`), then use the project recipes:

```sh
just install                  # Install development dependencies from the lockfile
just install-hooks            # Install the prek pre-commit hook
just test                     # Run tests using Python 3.11
just test 3.13 -q tests/test_pycodestrip.py
just dogfood                  # Run the suite against the transformed package
just dogfood 3.13             # Use Python 3.13 for the dogfooding test
just test-adapters            # Run adapter tests in separate tox environments
just build                    # Build a source distribution and wheel
just lint                     # Run all prek checks
just format                   # Format Python files with Ruff
```

`just test` and `just dogfood` accept Python 3.11, 3.12, 3.13, 3.14, or 3.15 followed by pytest arguments. Dogfooding uses separate tox environments (for example, `uv run tox -e dogfood-py311`) and is excluded from the default tox matrix. Tox uses `tox-uv` and the lockfile; the requested interpreter must be available (for example, install it with `uv python install 3.15`). Use `uv run tox` to run the ordinary suite across the entire matrix; all five interpreters must be available.

The build-adapter tox environments are also excluded from the default matrix.
They install the corresponding build backend independently and build and install
test wheels from project trees and source distributions. They resolve their
backend-specific test dependencies separately from the lockfile.
The `adapters` environment covers shared project configuration independently.
`just test-adapters` accepts pytest arguments and forwards them to each environment.

## CI and PyPI releases

The CI workflow runs a separate tox job for each Python version, the adapter tox environments, and all prek hooks on pushes and pull requests. The release workflow calls the same CI workflow, then builds and checks the distributions and uploads them to PyPI only after all checks pass. The release tag must match the version in `pyproject.toml`, optionally prefixed with `v` (for example, `v0.1.0`). Dependabot proposes updates to pinned GitHub Actions weekly.

Before the first release, configure a [PyPI trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) for project `pycodestrip`, repository `albertedwardson/pycodestrip`, workflow `release.yml`, and GitHub environment `pypi`. If the project already exists on PyPI, add the publisher in its publishing settings instead. Configure environment protection in GitHub as appropriate. Publishing a GitHub release then builds the source distribution and wheel and uploads them using short-lived credentials; no PyPI API token is needed.

## Linting and type checking

The prek hooks run Ruff lint and format checks, Flake8, Mypy, and Pyrefly. Ruff covers the project, including benchmarks; Flake8, Mypy, and Pyrefly cover `pycodestrip/` and `tests/`. The checks exclude `tests/fixtures/`, which contains source examples used to test the transformer. `just lint` runs the hooks on demand; `prek run mypy --all-files` runs a single hook. The hooks require `uv` and the installed development dependencies. Ruff selects all rules with the exceptions documented in `pyproject.toml`. Mypy and Pyrefly use strict mode, including override checks. Flake8 includes wemake-python-styleguide, with project-specific complexity limits and exceptions documented in `.flake8`.

The `hatchling` and `setuptools` dependency groups provide the optional build
backends for development and type checking; `dev` includes both groups.
The setuptools group also provides type stubs. The build-adapter tox environments
install their corresponding group independently.

## Transformation fixtures

Fixtures are grouped by behavior: `assertions`, `conditions`, `constants`,
`logging`, `safety`, `syntax`, `tracebacks`, and `typing`. Each category has an
`input/` directory and an `expected/` directory with matching Python filenames.

The reference test discovers each category, transforms every input, and compares
the whole result with its expected file, including comments and line layout. It
also checks that transformations preserve line counts and are idempotent. The
reference test uses the default transformations and configures `logger` as an
additional logger name. Add a matching pair to the appropriate category to cover
another example.

The `tracebacks` fixtures also run as real Python files before and after the CLI
transforms them, so tests can compare traceback frames and displayed source.

## Architecture

The transformer operates on **source text** and does not execute it. Adapters connect it to the CLI, runtime functions and classes, and Python source decoding. Rules implement individual transformations; public presets compose rules for a feature.

### Structure and dependencies

```text
pycodestrip/
├── rules.py                  # Public LibCST rule interfaces
├── builtin_rules.py          # Independently composable built-in rules
├── presets/                  # Public debug logging and typing presets
├── adapters/                 # CLI, runtime decorator, and source codec
├── bootstrap.py              # Public composition functions
└── _pycodestrip/
    ├── configuration.py      # Assemble default rules from options
    ├── transformer.py        # Repeated passes and validation
    ├── pipeline.py           # Collect edits and apply rewrites
    ├── source_edits.py       # Line-preserving source edits
    ├── analysis/             # Literals, positions, and names
    └── rules/                # Assertion, call, condition, constant machinery
```

`strip_code` and `Transformer.transform` accept either default `StripOptions` or an explicit sequence of rules. `default_rules` returns the configured default sequence for composition with custom rules. The runtime decorator also accepts explicit rules. The CLI and opt-in codec use the default configuration.

In each pass, rule visitors collect edits from the same parsed source. Earlier-starting edits win over overlapping edits; at the same start, longer edits win, and for identical ranges, earlier rules win. After edits and placeholder cleanup, source-level rule rewrites run in order. The transformer validates each result and repeats until unchanged; an exact cycle raises `ValueError`. The default `Rule.collect()` shallow-copies the rule for its visitor, while `rewrite()` runs on the original instance; custom `collect()` implementations may use different visitors. Avoid mutating shared configuration during a pass. Custom rule authors control the semantics of their transformations. Line-preserving edit handling and skipping unsafe layouts apply to collected edits. Source-level rewrites must preserve the physical line count; the transformer checks it before validating the result.

`StaticConditionRule` shares the condition branch simplifier with the literal condition rule. Classifiers return true, false, or unknown. The debug preset instead uses a condition visitor for its recognized guard and a call visitor for debug calls. The typing preset unwraps calls using its own call visitor. Rules can access LibCST metadata and supply edits using their public base class.

The runtime adapter compiles transformed source without executing it and replaces function bodies, preserving compatible closures. The source codec decodes UTF-8 and transforms complete source before compilation. LibCST is loaded when a transformation is performed or the public rule modules are explicitly imported.

## Candidates for future work

- Unwrap calls to known `NewType` objects when name resolution and rebinding make this safe.
- Simplify known `contextlib.nullcontext` blocks while preserving argument evaluation, bindings, object lifetime, and exception behavior.
- Consider an explicit policy for stripping warning calls, including filtered warnings and message expressions; warnings can be promoted to exceptions. Standalone warning calls can already be selected with `--function`.
- Remove unused diagnostic timing calls and assignments where their values and side effects are not needed.
- Simplify known `TYPE_CHECKING` blocks while preserving scope bindings and generator behavior.

## Benchmarks

See the [benchmark guide](benchmarks/README.md) for running the workloads, interpreting the results, and measurement limitations.
