"""The design the layout tests run on: the real rule files with a frozen building layout."""
import shutil
import tempfile
from pathlib import Path

import yaml

from rules import RULES_DIR, load_rules

LAYOUT = Path(__file__).parent / "data" / "sample_layout.yaml"
LISTS = ("rooms", "walls", "room_rules", "doors", "exits", "routes")


def sample_graph(doors=None):
    """Build the design with the layout from tests/data/ in place of the architect's.

    Args:
        doors: Doors to use in place of the frozen ones, as rules.load_rules() takes them.

    Returns:
        A Graph from the real rule files, whose rooms, walls, location rules, doors,
        exits and routes are the frozen ones, whatever rules/ says today.
    """
    layout = yaml.safe_load(LAYOUT.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(shutil.copytree(RULES_DIR, Path(tmp) / "rules"))
        for path in folder.glob("*.yaml"):
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            for name in LISTS:
                data.pop(name, None)
            if data["discipline"] == "architectural":
                data |= layout
            path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return load_rules(folder, doors)
