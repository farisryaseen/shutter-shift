# Shutter Shift

Shutter Shift is a COMP 3106 project on route planning under correlated failures. A museum rover reserves two routes before it sees which shutters are closed. A shared relay can block both of the shortest routes, so the planner uses A* to enumerate candidate paths and an empirical joint distribution to decide whether a longer backup is worth reserving.

## Run the project

The planner and benchmark use Python 3.10+ and the standard library. The interactive demo runs offline in a browser.

```bash
python3 evaluate.py --json results/benchmark.json
python3 -m unittest -v
python3 export_demo.py
```

Open `demo/index.html` in a browser. On macOS, `open demo/index.html` opens it directly. Start with **Shared relay fault** and compare the **Independent tail planner** with the **Joint tail planner**. The floor plan can switch between the two policies. The individual shutter controls cover all 16 closure states, and the benchmark table switches between nominal and stress conditions. `export_demo.py` regenerates the browser payload directly from the Python implementation.

## Compare the results

Each regime has 10,000 held-out trials. Policies within a regime face the same closures. Costs include travel time and the switch or failure penalty when applicable.

| Planner | Nominal failure | Stress failure | Stress worst-20% loss |
| --- | ---: | ---: | ---: |
| Shortest route | 23.15% | 36.16% | 65.00 |
| Two fastest routes | 22.06% | 34.77% | 65.00 |
| Joint mean-cost planner | 6.41% | 13.70% | 49.88 |
| Independent tail planner | 22.06% | 34.77% | 65.00 |
| Joint tail planner | 2.80% | 7.28% | 40.83 |

The two fastest routes share the gallery relay. Accounting for their joint failure makes the slower Archive Passage attractive as a backup. Compared with the joint mean-cost planner, the joint tail planner accepts a small increase in nominal mean loss (16.54 vs. 16.23) and reduces delivery failures. These figures come from a hand-designed synthetic floor plan and fault model.

## Repository guide

- `shutter_shift.py` contains the graph, fault simulator, A* route search, probability fitting, and planner.
- `evaluate.py` runs the seeded benchmark and calculates paired confidence intervals.
- `test_shutter_shift.py` compares A* against exhaustive search, checks the optimal pair, and tests dispatch and tail calculation.
- `export_demo.py` supplies the browser with the Python planner's outcomes for every closure state.
