#!/usr/bin/env python3

# Checks the offline runner contract without starting a server or fetching a model.

import json
import os
from pathlib import Path
import subprocess

import pytest


TESTS_DIR = Path(__file__).resolve().parent
OFFLINE_SCRIPT = TESTS_DIR / 'tests-offline.sh'


def _run_script(tmp_path, *args):
    # A fake pytest on PATH records the argv and the offline flag the script uses.
    fake_pytest = tmp_path / 'pytest'
    fake_pytest.write_text(
        '#!/usr/bin/env python3\n'
        'import json, os, sys\n'
        'print(json.dumps({"args": sys.argv[1:], "offline": os.environ.get("SERVER_TESTS_OFFLINE")}))\n'
    )
    fake_pytest.chmod(0o755)

    env = dict(os.environ)
    env['PATH'] = f'{tmp_path}{os.pathsep}{env["PATH"]}'
    proc = subprocess.run(
        [str(OFFLINE_SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout)


def _offline_marker_index(args):
    index = args.index('-m')
    assert args[index + 1] == 'offline'
    return index


@pytest.mark.offline
def test_offline_script_sets_env_and_deselects_model_tests(tmp_path):
    captured = _run_script(tmp_path)
    assert captured['offline'] == '1'
    _offline_marker_index(captured['args'])


@pytest.mark.offline
def test_offline_script_passes_extra_args_to_pytest(tmp_path):
    extra = ('unit/test_mcp_servers.py', '-v', '-x', '-k', 'fixture')
    captured = _run_script(tmp_path, *extra)
    assert captured['offline'] == '1'
    index = _offline_marker_index(captured['args'])
    assert captured['args'][index + 2:] == list(extra)
