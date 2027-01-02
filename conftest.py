"""Which tests a run includes: the quick ones, or with --all the studio page tests too."""

from dataclasses import replace

import pytest

import equipment

PAGE_FIXTURES = {"run_page", "page"}                 # a test that asks for one of these runs the whole studio page


def pytest_configure(config):
    """The marker for a test that takes seconds."""
    config.addinivalue_line("markers", "slow: takes seconds, so only --all runs it")


def pytest_addoption(parser):
    """Add --all."""
    parser.addoption("--all", action="store_true", help="also run the slow tests that click through the studio page")


def pytest_collection_modifyitems(config, items):
    """Leave out the studio page tests, and those marked slow, unless asked for all of them."""
    if config.getoption("--all"):
        return
    slow = [i for i in items if PAGE_FIXTURES & set(getattr(i, "fixturenames", ())) or i.get_closest_marker("slow")]
    if slow:
        config.hook.pytest_deselected(items=slow)
        items[:] = [i for i in items if i not in slow]


OWN_CATALOGS = {"test_equipment", "test_any_size", "test_project", "test_campus"}             # tests of the real catalogs


@pytest.fixture(scope="module", autouse=True)
def frozen_chiller(request):
    """A 1,000 kW chiller in place of the maker's, so a change to the catalog doesn't change what the engines' tests expect."""
    if request.module.__name__.split(".")[-1] in OWN_CATALOGS:
        yield
        return
    real = equipment.catalog
    size = lambda u: replace(u, rating=1000.0, values=u.values | {"kw": 1000.0, "power_kw": 250.0}) if u.name == "TCAA220" else u
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(equipment, "catalog", lambda name, *folder: tuple(size(u) for u in real(name, *folder)))
        yield


def pytest_terminal_summary(terminalreporter, config):
    """Say what was left out, so a pass isn't taken for more than it is."""
    if terminalreporter.stats.get("deselected") and not config.getoption("--all"):
        terminalreporter.write_line("Quick tests only. GitHub runs them all; to run them all here: python -m pytest --all")
