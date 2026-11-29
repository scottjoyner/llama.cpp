#!/usr/bin/env bash

# make sure we are in the right directory
SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
cd "$SCRIPT_DIR"

set -eu

# no model downloads: skip preset warmup and any test that is not marked offline
export SERVER_TESTS_OFFLINE=1
pytest --durations=30 -v -x -m offline "$@"
