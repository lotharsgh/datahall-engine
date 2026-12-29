"""Run one stand-in engine the way an outside one runs: it reads its inputs file and writes a design file.

Run with:  python -m engines mechanical inputs.yaml [design.yaml]
The platform writes the inputs:  python workflow.py --inputs mechanical inputs.yaml
"""
import sys
from pathlib import Path

from engines import ENGINES, design_text
from units import read_yaml

if __name__ == "__main__":
    words = sys.argv[1:]
    if len(words) < 2 or words[0] not in ENGINES:
        sys.exit(f"Say which engine, and its inputs file: python -m engines {' or '.join(ENGINES)} inputs.yaml [design.yaml]")
    try:
        data = read_yaml(words[1])
        if not isinstance(data, dict) or data.get("for") != words[0]:
            raise ValueError(f"{words[1]} is not an inputs file for {words[0]}")
        text = design_text(ENGINES[words[0]](data))
    except (ValueError, OSError) as e:
        sys.exit(f"Stopped: {e}")
    except KeyError as e:
        sys.exit(f"Stopped: {words[1]} has no {e}")
    if len(words) > 2:
        Path(words[2]).write_text(text, encoding="utf-8")
        text = f"wrote {words[2]}"
    print(text)
