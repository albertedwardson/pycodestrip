# Usage reference

## CLI and transformation behavior

Directories are searched recursively for `.py` files; hidden paths, `venv`, `__pycache__`, and symlinks are skipped. File arguments and directories can be combined. `--write` and `--check` parse all inputs before writing anything. I/O errors during writing can still leave a partial result. Exit codes are 0 for success, 1 when `--check` finds changes, and 2 for errors. `python -m pycodestrip` works too.

By default the tool strips `assert` statements and recognized standalone debug logging calls, and unwraps recognized single-line `cast(type, value)` and `assert_type(value, type)` calls from `typing` or `typing_extensions`, retaining the value. Each changed line retains its original code in a `# pycodestrip:` comment, preserving source line numbers for tracebacks. When an existing trailing comment remains in place, it is not repeated in the annotation. Removed statements become comment-only lines where possible; a `pass` remains when needed for valid syntax, to avoid creating a docstring, or on a shared statement line.

For logging, it recognizes `logging.debug(...)`, `logging.log(logging.DEBUG, ...)`, debug calls on inline `logging.getLogger(...)` results, and calls on logger names with an unambiguous direct `getLogger` assignment. `DEBUG` aliases and the literal level `10` are supported. It can also remove an `isEnabledFor(DEBUG)` guard with no `else` or `elif` when its body consists entirely of recognized debug calls and removing it does not alter compile-time bindings or generator status. Pass `--logger NAME` to recognize additional logger expressions such as `self.logger`; this matches expression text throughout the file, so choose names carefully. Aliased imports are supported when unambiguous. Calls used inside other expressions are left alone. Multiline typing calls and layouts involving multiline strings, explicit backslash continuations, or multiline statements sharing a line with other code may be left unchanged to preserve valid Python and line numbers; `--check` only reports transformations the tool can apply.

Literal `if` conditions are simplified when evaluating the condition has no side effects and removing a dead branch does not affect the surrounding scope or generator status. Dead assignments can be removed at module scope; inside a function or class they are retained when removal might change name binding. `elif` chains are simplified while preserving dynamic conditions; layouts that cannot safely retain their lines are left intact.

The tool also inlines some immutable local constants: an uppercase name must have one unconditional literal assignment directly in a function body, and the function cannot contain calls, deletions, nested definitions, or other constructs that can make the binding ambiguous. Inlining is limited to direct truth tests, `not` expressions, and integer arithmetic with another integer literal. After inlining, an unused local literal assignment can be removed when the function body contains only simple literal assignments, `pass`, and literal or numeric expressions and returns; more complex functions retain the assignment.

At module scope, a nearby literal assignment may also be propagated into an `if` or `elif` truth test when the intervening statements and preceding conditions cannot run arbitrary code. The assignment remains; calls, dynamic conditions, and uncertain rebindings stop propagation. Module names are not propagated into functions. Captured names, identity comparisons, and debug f-string expressions are not inlined. These restrictions are intentionally conservative, and normal Python runtime introspection can still observe source changes.

Use `--function PATTERN` (repeatable) to strip standalone calls whose full source-level name matches a shell-style wildcard pattern. For example, `print_debug` matches that exact name, and `trace.*` matches `trace.log` and `trace.detail.write`; `*` can match dots. Quote patterns in the shell. Matching is case-sensitive and applies to simple names and dotted attribute chains, regardless of imports or rebinding. Calls used as part of another expression are retained. Configured function patterns still apply with `--keep-debug-logs`.

`--keep-asserts` disables the assertion rule; `--keep-assert-types` disables the typing `assert_type` rule. Each `--keep-*` option disables its corresponding rule, but other rules can still affect the code. For example, condition simplification may remove a dead branch containing an assertion even with `--keep-asserts`, and constant propagation may change a condition even with `--keep-conditions`.

See the [safety warning](../README.md#pycodestrip) before transforming code. Removed logging calls and guards also stop evaluating logger lookups and messages. Python's `-O` already removes assertions at runtime, but this tool changes source files. By default, prints, annotations, imports, other logging levels, and unrelated `.debug` calls are preserved. Names may be rebound dynamically, which static import resolution cannot detect; review affected code.

## Custom rules and presets

Rules are Python classes built on LibCST. Compose the public `debug_logging()`
and `typing_calls()` presets with your own rules, or use `default_rules()` to
extend the default configuration. Passing `rules=` selects exactly that
collection; `rules=()` performs no transformations. `options=` and `rules=`
cannot be combined, but `default_rules(StripOptions(...))` configures the
defaults before composing them. The runtime decorator also accepts `rules=`.

For example, remove calls to a project-specific tracing function and treat a
feature flag as false during the build:

```python
import libcst as cst
from pycodestrip import default_rules, strip_code
from pycodestrip.rules import FunctionCallRule, StaticConditionRule


class RemoveTrace(FunctionCallRule):
    def leave_Expr(self, original_node, updated_node):
        call = original_node.value
        if (isinstance(call, cst.Call)
                and isinstance(call.func, cst.Name)
                and call.func.value == "trace"):
            self.replace(original_node, "pass")
        return updated_node


class DisableFeature(StaticConditionRule):
    def evaluate(self, node, module):
        if isinstance(node, cst.Name) and node.value == "FEATURE":
            return False
        return None  # Unknown conditions stay dynamic.


source = "trace(\"hello\")\nif FEATURE:\n    trace(\"disabled\")\n"
rules = (*default_rules(), RemoveTrace(), DisableFeature())
output = strip_code(source, rules=rules)
```

`FunctionCallRule` and `ConditionRule` expose LibCST visitor callbacks,
`self.module`, metadata providers, and `self.replace(original_node, text)` to
record edits. Return updated nodes when enclosing callbacks need to see nested
changes. `StaticConditionRule` applies the shared branch simplifier to the
truth values supplied by `evaluate`. Rule authors decide the behavior of
their transformations; recognizing a condition as true or false also declares
that removing its evaluation is intended. Built-in rule classes are available
from `pycodestrip.builtin_rules`, and their implementations and public preset
modules provide examples.

For edit precedence and the transformer pipeline, see [architecture](../AGENTS.md#architecture).
Collected edits retain their original source in comments, but custom source-level
rewrites must implement their own comment preservation if needed.

## Runtime decorator details

The decorator compiles transformed source and replaces Python function bodies in place. It preserves globals, defaults, closures, metadata, and original line numbers without running definitions or other decorators again. Decorating a class transforms its own Python methods, static methods, class methods, properties, and nested classes; inherited methods and arbitrary custom descriptors are not changed. A class body has already executed before the decorator runs, so class-level statements are not stripped retroactively. Apply the decorator directly to a function rather than to an opaque wrapper when its body should change.

The original source file must be readable and match the loaded code. The decorator does not verify that the file still matches: it locates code by qualified name and first line, so a changed file can silently supply a different function body. Interactive functions, built-ins, and dynamically generated code without a source file are unsupported. A transformation that changes a function's closure bindings raises `ValueError` rather than changing the closure; a class is left unchanged if a method cannot be transformed. Functions and classes are modified in place, so existing references see the transformed bodies. The same behavior-changing caveats described above apply.

## Source codec details

Call `register_codec()` before importing a module using the declaration. Python reads the declaration before executing the file, so importing or registering the codec within that same file is too late. To use the declaration in an entry script run directly as `python app.py`, register the codec during interpreter startup, for example via a separately configured `sitecustomize.py`. Registration is process-wide and the codec applies the default stripping options to the whole file. Python may cache transformed bytecode in `__pycache__`; clear that cache when changing how the source is loaded or when changing transformation behavior. The codec buffers the entire source before returning decoded text.
