"""Which tests a run includes: the quick ones, or with --all the studio page tests too."""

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


def pytest_terminal_summary(terminalreporter, config):
    """Say what was left out, so a pass isn't taken for more than it is."""
    if terminalreporter.stats.get("deselected") and not config.getoption("--all"):
        terminalreporter.write_line("Quick tests only. GitHub runs them all; to run them all here: python -m pytest --all")
