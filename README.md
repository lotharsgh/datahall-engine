# Data Hall Parametric Engine

[![tests](https://github.com/lotharsgh/datahall-engine/actions/workflows/tests.yml/badge.svg)](https://github.com/lotharsgh/datahall-engine/actions/workflows/tests.yml)

https://github.com/user-attachments/assets/d6076380-8249-4f63-9788-563d78b2cc25

A small, auditable design engine for data center halls. You give it requirements (IT load, rack density, design criteria) and it computes a coordinated design. Every number traces back to its formula, inputs, assumption and source. An AI design agent answers what-if questions using only computed results and writes a calculation package for each scenario.

> The engineering rules here are simplified and illustrative, not for construction. The point of the project is the engine: how requirements become traceable, coordinated engineering outputs.


## What it does

- **Parametric dependency graph.** Each value is a node. Change an input and only the nodes downstream of it recompute (incremental, lazy evaluation).
- **Formula strings as the single source of truth.** A node is written as `"ceil(it_load_kw / density_kw)"`. Dependencies are read from the formula, inputs are bound by name, and the formula in the report is exactly the code that ran.
- **Traceability for every value.** Formula, inputs used, units, assumption, category (requirement / criterion / constant) and source.
- **Calculation package output.** A Markdown report with design inputs grouped by category, then every calculation in dependency order. Scenario reports include a *Changes from baseline* table.
- **Guardrails.** Clear errors for dependency cycles and for formulas that reference unknown nodes; exception-safe cleanup; calculated values and physical constants cannot be set.
- **Design agent.** A Claude-powered agent with tools to list inputs, change a parameter, explain a value and write a scenario report. Its system prompt allows only numbers that a tool returned.
- **Hall layout.** Racks per row, rows in front-to-front pairs across cold aisles, hot aisles between pairs; hall length and width follow from the layout.
- **Checks.** Pass/fail rules such as `floor_load_kpa <= slab_capacity_kpa`, reported with their message and listed for the agent.
- **3D view and design studio.** A Plotly view of the hall and a Streamlit studio where sliders rerun the engine live.


## Example

```
you> What happens to the floor load and hall size if we go to 80 kW per rack?
  [tool] set_param({'name': 'density_kw', 'value': 80})

agent> I changed density_kw from 40 to 80 kW/rack.
- Racks: 250 -> 125
- Hall area: 531 m² -> 315 m²
- Floor load: 5.542 -> 4.671 kPa
- Facility power: unchanged at 13,000 kW
```

See [`examples/scenario_80kw_racks.md`](examples/scenario_80kw_racks.md) for a generated scenario calculation package.


## Design notes

**Tools shape agent behavior more than prompts do.** The first version of `set_param` returned only the new value, so the agent made seven tool calls to reconstruct a before/after comparison. Returning a full diff (changed values before and after, unchanged values with their numbers) brought that to one or two calls with a complete, grounded answer, without loosening the "numbers only from tools" rule.

**Single source of truth.** Writing formulas as strings that are parsed (`ast`) and evaluated with a restricted namespace keeps the report text and the computation from drifting apart. Formulas are project code, not user input; a production system would use a restricted expression parser instead of `eval`.

**Domain rules as data (next).** The node definitions will move from `build_graph()` into per-discipline rule files (power, civil, ...) validated against a schema, so domain engineers can contribute rules, with worked-example tests, without editing the engine.


## Files

| File | Purpose |
| --- | --- |
| `graph_engine.py` | `Node`, `Graph`, formula helpers, checks, report generation, `build_graph()` |
| `design_agent.py` | Interactive design agent (Anthropic API, tool use) |
| `view.py` | 3D view of the hall (Plotly): rows, hot and cold aisles, slab colored by the load check |
| `app.py` | Design studio (Streamlit): live sliders, results, checks, 3D view, calculation package download |
| `tests/` | pytest suite, 43 tests: engine behavior, worked examples, geometry, checks, report and view layout |
| `calc_report.md` | Calculation package for the baseline design |


## Run it

```
pip install -r requirements.txt
python graph_engine.py          # baseline run, writes calc_report.md
python -m pytest                # tests, includes tests for the viewer
python design_agent.py          # needs ANTHROPIC_API_KEY set in the environment
python view.py                  # Start up the static viewer (in a browser)
python -m streamlit run app.py  # Start up the studio viewer (in a browser) with live parameter controls

python -m pytest --cov=graph_engine --cov=view --cov-report=term-missing    # Test for code coverage
```


## Roadmap

- [x] Dependency graph with traceability and calculation report
- [x] Design agent with grounded what-ifs and scenario reports
- [x] Test suite (43 tests, graph_engine.py and view.py at 100% line coverage)
- [ ] Rule files per discipline, schema validation, worked-example tests
- [x] Check nodes (pass/fail limits) in reports and the agent
- [x] CI with GitHub Actions
- [x] 3D view (Plotly) and live design studio (Streamlit)
- [ ] Civil/site discipline: earthworks, berm, sightlines
- [ ] Intake agent: plain-English brief to validated parameters
- [ ] Options comparison
- [ ] 3D viewer (three.js) from a scene description

Built with Claude as a pair programmer.
