import os

import pytest
from utils import *


# SERVER_TESTS_OFFLINE=1 keeps the suite from fetching any model during setup or test execution.
def is_offline_mode() -> bool:
    return os.environ.get("SERVER_TESTS_OFFLINE") == "1"


def pytest_runtest_setup(item):
    if is_offline_mode() and "offline" not in item.keywords:
        pytest.skip("requires downloaded models; not part of the offline subset")


# ref: https://stackoverflow.com/questions/22627659/run-code-before-and-after-each-test-in-py-test
@pytest.fixture(autouse=True)
def stop_server_after_each_test():
    # do nothing before each test
    yield
    # stop all servers after each test
    instances = set(
        server_instances
    )  # copy the set to prevent 'Set changed size during iteration'
    for server in instances:
        server.stop()


@pytest.fixture(scope="session", autouse=True)
def load_server_presets():
    # this will be run once per test session, before any tests
    if is_offline_mode():
        print("SERVER_TESTS_OFFLINE=1: skipping model cache warmup")
        return
    ServerPreset.load_all()
