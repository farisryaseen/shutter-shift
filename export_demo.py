"""Export dispatch decisions and benchmark results for the offline demo."""

from dataclasses import asdict
from pathlib import Path
import json

from evaluate import evaluate
from shutter_shift import (CORRIDORS, LANES, METHODS, ROOMS, SHUTTERS, build_plans, dispatch)


def main():
    plans = build_plans()
    data = {
        "rooms": ROOMS, "corridors": [asdict(edge) for edge in CORRIDORS],
        "lanes": LANES, "shutters": SHUTTERS, "methods": METHODS,
        "plans": {key: asdict(plan) for key, plan in plans.items()},
        "outcomes": {key: [asdict(dispatch(plan, mask)) for mask in range(1 << len(SHUTTERS))]
                     for key, plan in plans.items()},
        "benchmark": evaluate()["regimes"],
    }
    output = Path(__file__).resolve().parent / "demo" / "data.js"
    output.write_text("// Rebuild this file with python3 export_demo.py\nwindow.SHIFT = "
                      + json.dumps(data, separators=(",", ":")) + ";\n", encoding="utf-8")


if __name__ == "__main__":
    main()
