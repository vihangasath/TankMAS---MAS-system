import pytest

from tankmas.config import load_bundle
from tankmas.runner import run_scenario


def sc(name):
    return f"config/scenarios/{name}.yaml"


@pytest.fixture(scope="session")
def runs():
    cache = {}

    def get(scenario, strategy="mas", seed=1):
        key = (scenario, strategy, seed)
        if key not in cache:
            cache[key] = run_scenario(sc(scenario), strategy, seed)
        return cache[key]

    return get


@pytest.fixture
def bundle():
    return load_bundle
