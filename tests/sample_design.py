"""The design the layout tests run on: the real rule files with a frozen building layout."""
import shutil
import tempfile
from pathlib import Path

import yaml

from rules import RULES_DIR, load_rules
from units import read_yaml

LAYOUT = Path(__file__).parent / "data" / "sample_layout.yaml"
DUMPER = getattr(yaml, "CSafeDumper", yaml.SafeDumper)          # the C writer where it is installed
LISTS = ("rooms", "walls", "room_rules", "doors", "exits", "routes")


def sample_graph(doors=None, windows=None, catalog=None):
    """Build the design with the layout from tests/data/ in place of the architect's.

    Args:
        doors: Doors to use in place of the frozen ones, as rules.load_rules() takes them.
        windows, catalog: Windows and their sizes, as rules.load_rules() takes them; the
            frozen layout has none.

    Returns:
        A Graph from the real rule files, whose rooms, walls, location rules, doors,
        exits and routes are the frozen ones, whatever rules/ says today.
    """
    layout = read_yaml(LAYOUT)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(shutil.copytree(RULES_DIR, Path(tmp) / "rules"))
        for path in folder.glob("*.yaml"):
            data = read_yaml(path)
            for name in LISTS:
                data.pop(name, None)
            if data["discipline"] == "architectural":
                data |= layout
            path.write_text(yaml.dump(data, Dumper=DUMPER, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return load_rules(folder, doors, windows=windows, catalog=catalog)
