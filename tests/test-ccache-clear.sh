#!/usr/bin/env bash
#
# Hermetic tests for scripts/ccache-clear.sh argument handling.
#
# No network access, no real `gh`, and no GitHub Actions environment are
# required: a fake `gh` executable is placed on PATH and cache listings are
# injected through FAKE_CACHES. Run from anywhere:
#
#   bash tests/test-ccache-clear.sh
#
set -euo pipefail

repo_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
script="$repo_root/scripts/ccache-clear.sh"
bash_bin=$(command -v bash)

tmpdir=$(mktemp -d)
trap 'rm -rf "$tmpdir"' EXIT
bindir="$tmpdir/bin"
emptybin="$tmpdir/empty-bin"
mkdir -p "$bindir" "$emptybin"

cat > "$bindir/gh" <<'FAKE_GH'
#!/usr/bin/env bash
set -u
printf '%s\n' "$*" >> "${GH_LOG:-/dev/null}"
case "${1:-} ${2:-}" in
    "cache list")   printf '%s' "${FAKE_CACHES:-}" ;;
    "cache delete") exit "${FAKE_DELETE_RC:-0}" ;;
    *) echo "fake gh: unexpected invocation: $*" >&2; exit 90 ;;
esac
FAKE_GH
chmod +x "$bindir/gh"

failures=0

# invoke <label> <expected_rc> <expected_substring> [ENV=VALUE ...] -- [script args...]
# Runs the script with a hermetic environment and checks exit code + output.
invoke() {
    local label="$1" expected_rc="$2" expected="$3"; shift 3
    local -a envs=()
    while [[ $# -gt 0 && "$1" != "--" ]]; do envs+=("$1"); shift; done
    [[ $# -gt 0 ]] && shift  # consume "--"

    local out rc
    set +e
    out=$(env PATH="$bindir:$PATH" \
              GITHUB_REPOSITORY="owner/repo" \
              GH_LOG="$tmpdir/gh.log" \
              "${envs[@]}" \
              "$bash_bin" "$script" "$@" 2>&1)
    rc=$?
    set -e

    if [[ "$rc" -ne "$expected_rc" ]]; then
        printf 'FAIL %s: expected exit %s, got %s\n%s\n' "$label" "$expected_rc" "$rc" "$out" >&2
        failures=$((failures + 1)); return
    fi
    if [[ -n "$expected" && "$out" != *"$expected"* ]]; then
        printf 'FAIL %s: output missing %q\n%s\n' "$label" "$expected" "$out" >&2
        failures=$((failures + 1)); return
    fi
    printf 'ok - %s\n' "$label"
}

# --- Argument parsing: unknown option and missing option values -------------
# These are rejected by the parsing loop before any gh/repo checks.
invoke "unknown option"          1 "Unknown argument: --bogus"  -- --bogus
invoke "--key without value"     1 "Missing value for --key"    -- --key
invoke "--older without value"   1 "Missing value for --older"  -- --older
invoke "--min without value"     1 "Missing value for --min"    -- --min

# --- Required-environment / required-option validation ---------------------
invoke "no --key"                1 "Error: --key is required"       -- --dry-run
invoke "non-numeric --min"       1 "Invalid min value: abc"         -- --key foo --min abc
invoke "missing gh"              1 "Error: GitHub CLI (gh) is required" \
    "PATH=$emptybin" -- --key foo
invoke "missing GITHUB_REPOSITORY" 1 "Error: GITHUB_REPOSITORY not set" \
    "GITHUB_REPOSITORY=" -- --key foo

# --- --older validation (needs at least one cache to be reached) ----------
two_caches=$'2026-01-01T00:00:00Z\t1\tccache-foo-1\n2026-01-02T00:00:00Z\t2\tccache-foo-2\n'
invoke "invalid --older"         1 "Invalid older value: 5x" \
    "FAKE_CACHES=$two_caches" -- --key foo --older 5x

# --- --dry-run with --min leaves caches untouched --------------------------
invoke "dry-run honors --min"    0 "Would delete cache: 1 (ccache-foo-1)" \
    "FAKE_CACHES=$two_caches" -- --key foo --dry-run --min 1
if grep -q "cache delete" "$tmpdir/gh.log" 2>/dev/null; then
    printf 'FAIL dry-run issued a cache delete:\n%s\n' "$(cat "$tmpdir/gh.log")" >&2
    failures=$((failures + 1))
else
    printf 'ok - dry-run issued no cache delete\n'
fi

if (( failures > 0 )); then
    printf '\n%s test(s) failed\n' "$failures" >&2
    exit 1
fi
printf '\nAll ccache-clear.sh tests passed\n'
