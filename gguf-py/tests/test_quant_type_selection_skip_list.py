"""Hermetic guard test for the quant-type-selection remote spec skip list.

``tests/test-quant-type-selection.cpp`` fetches model metadata from HuggingFace
for each entry in its ``model_specs`` table.  One entry points at a gated repo
whose HF API answers with HTTP 401, so it is flagged ``skip = true``; both
generate mode and test mode must honour that flag *before* any fetch so the
request is never sent.

The C++ binary needs network access to run, so this test guards the contract at
the source level instead: the gated repo must be the only skipped spec, and in
both fetch paths the ``spec.skip`` guard (with its ``continue``) must appear
before the ``gguf_fetch_model_meta`` call.  No downloads or native libraries
are involved.
"""

import re
from pathlib import Path

import pytest


GATED_REPO = "ggml-org/NVIDIA-Nemotron-Nano-3-30B-A3B-GGUF"
CPP_TEST = Path(__file__).resolve().parents[2] / "tests" / "test-quant-type-selection.cpp"


@pytest.fixture(scope="module")
def cpp_source():
    return CPP_TEST.read_text(encoding="utf-8")


def _spec_table(source):
    """Return the lines of the ``remote_model_spec model_specs`` table."""
    start = source.index("static const remote_model_spec model_specs[] = {")
    end = source.index("};", start)
    return [line.strip() for line in source[start:end].splitlines()
            if line.strip().startswith("{")]


def _function_body(source, signature):
    """Return the braced body of the function with the given signature."""
    start = source.index(signature)
    open_brace = source.index("{", start)
    depth = 0
    for i in range(open_brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[open_brace:i + 1]
    raise AssertionError("unbalanced braces in " + signature)


def test_gated_repo_is_the_only_skipped_spec(cpp_source):
    specs = _spec_table(cpp_source)
    assert specs, "no model specs found"

    gated = [line for line in specs if GATED_REPO in line]
    assert len(gated) == 1, "gated repo must appear exactly once"

    skipped = [line for line in specs if re.search(r"\btrue\b", line)]
    assert skipped == gated, "only the gated repo may carry skip = true"
    assert gated[0].rstrip().endswith("true },"), "gated spec must set skip = true"


@pytest.mark.parametrize("signature", [
    "static int run_generate(",
    "static int run_remote_tests(",
])
def test_skip_guard_precedes_fetch(cpp_source, signature):
    body = _function_body(cpp_source, signature)

    guard = body.index("if (spec.skip)")
    fetch = body.index("gguf_fetch_model_meta")
    assert guard < fetch, signature + " fetches before checking spec.skip"

    between = body[guard:fetch]
    assert "continue" in between, signature + " does not skip the spec"
