# Data Hall Parametric Engine

[![tests](https://github.com/lotharsgh/datahall-engine/actions/workflows/tests.yml/badge.svg)](https://github.com/lotharsgh/datahall-engine/actions/workflows/tests.yml)

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://lotharsgh-datahall-engine-app-2jf9vm.streamlit.app)

**Try it live:** [lotharsgh-datahall-engine-app-2jf9vm.streamlit.app](https://lotharsgh-datahall-engine-app-2jf9vm.streamlit.app). Move the sliders and watch the hall, checks and calculation package update. (If it has been idle, it takes about a minute to wake up.)

https://github.com/user-attachments/assets/d6076380-8249-4f63-9788-563d78b2cc25

A small, auditable design engine for data center halls. You give it requirements (IT load, rack density, design criteria) and it computes a coordinated design. Every number traces back to its formula, inputs, assumption and source. An AI design agent answers what-if questions using only computed results and writes a calculation package for each scenario.

> The engineering rules here are simplified and illustrative, not for construction. The point of the project is the engine: how requirements become traceable, coordinated engineering outputs.


## What it does

- **Parametric dependency graph.** Each value is a node. Change an input and only the nodes downstream of it recompute (incremental, lazy evaluation).
- **Formula strings as the single source of truth.** A node is written as `"ceil(it_load_kw / density_kw)"`. Dependencies are read from the formula, inputs are bound by name, and the formula in the report is exactly the code that ran.
- **Engineering rules as data.** Inputs, formulas and checks live in one YAML file per discipline (`rules/`), not in code. A schema rejects a malformed rule file and names it; every input must state its source (TBD is allowed, and shows in the report).
- **Worked examples as tests.** Every calculation and check carries a hand calculation in its rule file, and the test suite runs each one. A domain engineer reviews the physics without reading Python.
- **Traceability for every value.** Formula, inputs used, units, assumption, category (requirement / criterion / constant) and source.
- **Calculation package output.** A Markdown report with design inputs grouped by category, then every calculation in dependency order. Scenario reports include a *Changes from baseline* table.
- **Guardrails.** Schema validation of rule files, clear errors for duplicate names across files, dependency cycles and for formulas that reference unknown nodes; exception-safe cleanup; calculated values and physical constants cannot be set.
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

**Domain rules as data.** Each discipline has its own rule file, so a structural engineer can add or change a rule without touching the engine:

```yaml
calculations:
  - name: floor_load_kpa
    formula: racks * rack_weight_kg * g_accel / 1000 / hall_area_m2
    units: kPa
    assumption: weight spread evenly over the hall floor

examples:
  - node: floor_load_kpa
    given: {racks: 250, rack_weight_kg: 1200, g_accel: 9.81, hall_area_m2: 531}
    expect: 5.5424
    rel: 1.0e-4
    note: 250 x 1200 kg x 9.81 / 1000 = 2943 kN; 2943 / 531 m² = 5.5424 kPa
```

Moving the rules out of Python changed no result: the regenerated baseline report matched the hard-coded version line for line except for its date. [`CLAUDE.md`](CLAUDE.md) gives AI coding agents the same house rules: names carry units, every input has a source, every calculation gets a worked example in the same commit, and no engineering values in code. The 3D view follows that too: slab thickness and ceiling height come from the rule files.


## Files

| File | Purpose |
| --- | --- |
| `graph_engine.py` | `Node`, `Graph`, formula helpers, checks, report generation, `build_graph()` |
| `rules/*.yaml` | Engineering rules, one file per discipline: inputs with sources, formulas, checks, worked examples |
| `rules.py` | Loads and validates the rule files (Pydantic schema) and builds the graph |
| `CLAUDE.md` | House rules for AI coding agents working in this repo |
| `design_agent.py` | Interactive design agent (Anthropic API, tool use) |
| `view.py` | 3D view of the hall (Plotly): rows, hot and cold aisles, slab colored by the load check |
| `app.py` | Design studio (Streamlit): live sliders, results, checks, 3D view, calculation package download |
| `tests/` | pytest suite, 67 tests: engine behavior, worked examples from the rule files, rule-file validation, geometry, checks, report and view layout |
| `calc_report.md` | Calculation package for the baseline design |


## Run it

```
pip install -r requirements.txt
python graph_engine.py          # baseline run, writes calc_report.md
python -m pytest                # tests, includes tests for the viewer
python design_agent.py          # needs ANTHROPIC_API_KEY set in the environment
python view.py                  # Start up the static viewer (in a browser)
python -m streamlit run app.py  # Start up the studio viewer (in a browser) with live parameter controls

python -m pytest --cov --cov-report=term-missing    # Test for code coverage (settings in .coveragerc)
```


## Roadmap

- [x] Dependency graph with traceability and calculation report
- [x] Design agent with grounded what-ifs and scenario reports
- [x] Test suite (67 tests; engine, rules and viewer at 100% line coverage; app and agent exercised by hand)
- [x] Rule files per discipline, schema validation, worked-example tests
- [x] Check nodes (pass/fail limits) in reports and the agent
- [x] CI with GitHub Actions
- [x] 3D view (Plotly) and live design studio (Streamlit)
- [ ] Civil/site discipline: earthworks, berm, sightlines
- [ ] Intake agent: plain-English brief to validated parameters
- [ ] Options comparison
- [ ] White-space rules: rack spacing (bayed racks), rack anchorage and overturning checks
- [ ] Drawing standards file: colors and layers per standard, separate from design rules
- [ ] 3D viewer (three.js) from a scene description

Built with Claude as a pair programmer.
