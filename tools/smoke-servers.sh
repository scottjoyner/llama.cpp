#!/usr/bin/env bash
# Read-only HTTP smoke test for llama.cpp-compatible servers.
# Only GET /health and GET /v1/models are sent; no generation, no service control.

set -uo pipefail

TIMEOUT="${SMOKE_TIMEOUT:-5}"
DEFAULT_KEY_FILE="${SMOKE_API_KEY_FILE:-}"

usage() {
    cat <<'EOF'
Usage: tools/smoke-servers.sh [ENDPOINT ...]

ENDPOINT format: [http://]HOST[:PORT][|KEY_FILE]
  KEY_FILE is optional and supplies the Bearer token for that endpoint.
  SMOKE_API_KEY_FILE supplies a default key file for endpoints without one.
  SMOKE_TIMEOUT sets the request timeout in seconds (default: 5).

Defaults: 127.0.0.1:1234  100.108.99.47:18302

Read-only: GET /health and GET /v1/models only.
Exit status: 1 if any endpoint is unreachable or unhealthy, else 0.
EOF
}

case "${1:-}" in
    -h | --help) usage; exit 0 ;;
esac

endpoints=("$@")
if ((${#endpoints[@]} == 0)); then
    endpoints=("127.0.0.1:1234" "100.108.99.47:18302")
fi

tmpdir="$(mktemp -d)" || exit 1
trap 'rm -rf "$tmpdir"' EXIT

failed=0

probe() {
    local base="$1" key_file="$2"
    local auth=() token health_rc=0 models_rc=0 health_status models_status models

    if [[ -n "$key_file" ]]; then
        if [[ ! -r "$key_file" ]]; then
            printf '  ERROR: cannot read key file: %s\n' "$key_file"
            return 1
        fi
        token="$(tr -d '\r\n' < "$key_file")"
        if [[ -n "$token" ]]; then
            auth=(-H "Authorization: Bearer $token")
        fi
    fi

    health_status="$(curl --noproxy '*' -sS -m "$TIMEOUT" -o "$tmpdir/health" -w '%{http_code}' "${auth[@]}" "$base/health" 2>"$tmpdir/health.err")" || health_rc=$?
    if ((health_rc != 0)); then
        printf '  GET /health    -> unreachable (curl rc=%s): %s\n' "$health_rc" "$(tr '\n' ' ' < "$tmpdir/health.err")"
    else
        printf '  GET /health    -> HTTP %s\n' "$health_status"
    fi

    models_status="$(curl --noproxy '*' -sS -m "$TIMEOUT" -o "$tmpdir/models" -w '%{http_code}' "${auth[@]}" "$base/v1/models" 2>"$tmpdir/models.err")" || models_rc=$?
    if ((models_rc != 0)); then
        printf '  GET /v1/models -> unreachable (curl rc=%s): %s\n' "$models_rc" "$(tr '\n' ' ' < "$tmpdir/models.err")"
    else
        printf '  GET /v1/models -> HTTP %s\n' "$models_status"
        models="$(grep -o '"id"[[:space:]]*:[[:space:]]*"[^"]*"' "$tmpdir/models" | sed -E 's/^.*:[[:space:]]*"([^"]*)"$/\1/' | sort -u | paste -sd, -)"
        if [[ -n "$models" ]]; then
            printf '    model ids: %s\n' "$models"
        else
            printf '    model ids: (none reported)\n'
        fi
        if [[ "$models_status" == 401 || "$models_status" == 403 ]]; then
            printf '    note: endpoint needs a Bearer token (pass |KEY_FILE or SMOKE_API_KEY_FILE)\n'
        fi
    fi

    if ((health_rc != 0)) || [[ "$health_status" != 200 ]] || ((models_rc != 0)); then
        return 1
    fi
    return 0
}

for spec in "${endpoints[@]}"; do
    key_file="$DEFAULT_KEY_FILE"
    if [[ "$spec" == *'|'* ]]; then
        key_file="${spec#*|}"
        spec="${spec%%|*}"
    fi
    base="${spec%/}"
    if [[ "$base" != http://* && "$base" != https://* ]]; then
        base="http://$base"
    fi

    printf '== %s ==\n' "$base"
    probe "$base" "$key_file" || failed=1
done

if ((failed)); then
    printf 'RESULT: FAIL (unreachable or unhealthy endpoint)\n'
    exit 1
fi
printf 'RESULT: OK\n'
