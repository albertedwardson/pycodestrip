set positional-arguments

# Show available recipes.
default:
    @just --list

# Install the project and its development dependencies.
install:
    uv sync --locked

# Install the prek Git hook after installing prek separately.
install-hooks:
    prek install

# Build the source distribution and wheel in dist/.
build:
    uv build

# Run all configured pre-commit checks over the repository.
lint:
    prek run --all-files

# Format Python sources; fixture files remain excluded by Ruff configuration.
format:
    uv run --locked ruff format pycodestrip tests benchmarks

# Run tests on Python 3.11 by default; e.g. just test 3.13 -q tests/test_pycodestrip.py
test python="3.11" *args:
    #!/usr/bin/env sh
    set -eu
    case "$1" in
        3.11|3.12|3.13|3.14|3.15) ;;
        *) printf 'Unsupported Python version: %s (choose 3.11, 3.12, 3.13, 3.14 or 3.15)\n' "$1" >&2; exit 2 ;;
    esac
    version=$(printf '%s' "$1" | tr -d .)
    shift
    uv run --locked tox -e "py$version" -- "$@"

# Run the suite against the transformed package, using Python 3.11 by default.
dogfood python="3.11" *args:
    #!/usr/bin/env sh
    set -eu
    case "$1" in
        3.11|3.12|3.13|3.14|3.15) ;;
        *) printf 'Unsupported Python version: %s (choose 3.11, 3.12, 3.13, 3.14 or 3.15)\n' "$1" >&2; exit 2 ;;
    esac
    version=$(printf '%s' "$1" | tr -d .)
    shift
    uv run --locked tox -e "dogfood-py$version" -- "$@"

# Test adapter configuration and both build backends in separate tox environments.
test-adapters *args:
    #!/usr/bin/env sh
    set -eu
    if [ "$#" -gt 0 ]; then
        exec uv run --locked tox -e adapters,build-hatchling,build-setuptools -- "$@"
    fi
    exec uv run --locked tox -e adapters,build-hatchling,build-setuptools
