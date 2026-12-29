"""Run one stand-in engine and show, or write, the design file it sends.

Run with:  python -m engines mechanical [file to write]
"""
import sys
from pathlib import Path

from coordination import DESIGNS_DIR, load_designs
from engines import ENGINES, design_text
from graph_engine import build_graph
from project import load_project
from workflow import Workflow

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ENGINES:
        sys.exit(f"Say which engine to run: python -m engines {' or '.join(ENGINES)}")
    try:
        this, building = load_project(), build_graph()
        others = [d for d in load_designs(DESIGNS_DIR, this.template).values() if d.discipline != sys.argv[1]]
        text = design_text(ENGINES[sys.argv[1]](building, Workflow(this, others, building)))
    except ValueError as e:
        sys.exit(f"Stopped: {e}")
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(text, encoding="utf-8")
        print(f"wrote {sys.argv[2]}")
    else:
        print(text)
