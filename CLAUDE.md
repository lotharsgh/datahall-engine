# CLAUDE.md

Guidance for AI coding agents (and people) working in this repository.

## What this project is

A parametric design engine for data center halls. Engineering rules live in YAML files in `rules/`, one file per discipline. `graph_engine.py` turns them into a dependency graph that computes every value, records where it came from, and writes a calculation package. The engine knows nothing about data centers; the rule files do.

**Read `docs/direction.md` first.** It says where the project is going, what doesn't work yet and the order of the work. In short: requirements come first and everything else may change to meet them; no load is too big for a hall; height is a result; and nothing may be left out of a design without a failure that says so.

## Adding or changing an engineering rule

Domain rules go in `rules/<discipline>.yaml`. Do not put engineering rules in Python files.

Each file has a `discipline` and up to four lists:

```yaml
discipline: civil

inputs:          # values a person sets
  - name: existing_grade_m
    value: 1520
    units: m
    category: requirement      # requirement | criterion | constant
    source: site survey        # required: where the value came from
    assumption: average existing elevation

calculations:    # values the engine computes
  - name: cut_depth_m
    formula: existing_grade_m - pad_elevation_m
    units: m
    assumption: flat existing grade

checks:          # pass/fail rules
  - name: berm_fits_site
    rule: berm_footprint_m2 <= available_area_m2
    message: Berm does not fit between the highway and the facility

examples:        # worked examples: one per calculation or check, at least
  - node: cut_depth_m
    given: {existing_grade_m: 1520, pad_elevation_m: 1518}
    expect: 2.0
    note: 1520 - 1518 = 2.0 m
```

Two optional lists for reinforcing steel (see `rules/structural.yaml`): `bars:` picks a size per area from `catalog/rebar_us.yaml` (making `<name>_dia_m` and `<name>_weight_kg_per_m`), and `bar_list:` declares the bar list's marks, each naming a bar, a shape, and the nodes for its cut length (in m) and count. The loader checks both against the graph.

Three optional lists for the building's layout, in the project's `layout.yaml` or in one rule file, never both (see `projects/sample_10mw/layout.yaml`, and `rooms.py` for the schema). The architect places every room; another discipline says what its room needs and reads the position, never sets it.

```yaml
rooms:
  - name: electrical
    label: Electrical
    x: {after: data_hall}    # after a room (or a list, or outside), align with a room, or at a distance
    y: {after: outside}
    length: 20 ft            # clear inside, along x (the rack rows); a number, "20 ft" or a formula
    width: 50 ft             # along y
    source: "TBD: architect" # height, floor_load (kPa), slab_rating and assumption are optional

walls:                       # only walls that differ from exterior_wall_m and partition_wall_m
  - {between: [mechanical, storage], thickness: 8 in, source: "TBD: architect"}

room_rules:                  # distances between inside faces
  - {room: mechanical, away_from: data_hall, distance: 8 ft, reason: leaks, source: "TBD: architect"}
```

Each room makes `<name>_x_m`, `_y_m`, `_length_m`, `_width_m`, `_height_m`, `_x_end_m`, `_y_end_m` and `_area_m2`, which any formula can use. Place neighbours with `after`, not a fixed distance: the data hall's size follows the racks. These generated formulas need no worked example; `tests/test_rooms.py` covers them.

Doors are in a project's `doors.yaml`; exits and routes are in the file with the rooms (schema in `doors.py`, tests in `tests/test_doors.py`):

```yaml
doors:                       # clear openings; optional: name, offset, one_way (first to second only), egress: false
  - {between: [corridor, mechanical], width: 90 in, height: 9 ft, source: "TBD: architect"}
  - {between: [lobby, outside_x1], width: 3 ft, height: 7 ft, source: "TBD: architect"}

exits:                       # doors that must lead outside; apart is a fraction of the room's diagonal
  - {room: data_hall, at_least: 2, apart: 0.5, source: "TBD: architect, per the building code"}

routes:                      # a load, and the rooms it passes through in order
  - {name: racks, label: Racks, through: [outside_x1, high_bay, corridor, data_hall],
     width: rack_width_m + crate_allowance_m, length: rack_depth_m + crate_allowance_m, height: 8 ft, source: "TBD: architect"}
```

Windows are in a project's `windows.yaml` and take their size from a type in `catalog/windows.yaml`:

```yaml
windows:                     # optional: sill, offset, name
  - {between: [kitchen, outside_x1], type: W4, source: "TBD: architect"}
```

Room and yard sizes typed in the studio go through `sizes.py`: measurements only, and saving changes just those words in the rule file and the site layout. A size that follows from others is shown and never typed over; one that a place works out from what stands in it (see below) can be, and then stays fixed.

Geometry that doors and windows share goes in `openings.py`; don't copy it into either.

The engine counts and measures; how many exits, how far apart and how big a load are inputs with a source. Never write a code requirement into Python.

Layout tests run on a frozen copy, `tests/data/sample_layout.yaml` (use `sample_graph()` from `tests/sample_design.py`), so the architect can move, add or delete rooms and doors in `rules/` without breaking a test. Never assert a room or door of the real layout. Tests of the studio page use `studio_page()` from the same file, which runs `app.py` on a frozen project in a temporary folder.

## What has been learned
`standards/design_lessons.yaml` lists what makes a good layout and the tests that guard each lesson. Read it before
changing how anything is placed or routed. When someone points out a better way, add the lesson with a check or a
test that fails without it, so a later change can't undo it unseen.

## Cost and time
`cost.py` multiplies what the designs hold by `catalog/costs.yaml`. A price is for each, by the kW, ton, foot, inch-foot or
square foot, with a source; one that starts with TBD is our estimate. A new kind of item needs a line there, or the
estimate lists it under "No price". `settings` are what a project may change under `costs` in its `project.yaml`, 0
included; `on_hand: {transformer: 7}` says how many of a kind can be had now. They are estimates to compare layouts:
never present one as a quote.

## Rooms and yards that size themselves
`fitting.py` gives a room or a yard the size its equipment needs, so a change anywhere (the load, the battery time, a
unit) moves the walls, the slab and the yards with it. In `layout.yaml` a size refers to what a room needs:
`width: "max(electrical_needs_width_m, mechanical_needs_width_m)"`; in `site.yaml` a yard says `width: needed`.
`at_most: {width: ...}` says how far it may go before another row goes beside the first. Each engine's `space` says
the least it needs; where units still go past the end of their row the place grows a step at a time. Sizes are
rounded up to `size_step_m`. They always start over from the most, so the result never depends on what was tried
before. A size given as a measurement ("30 ft") is fixed, and the checks say when things don't fit it. Offices,
restrooms and the like are for people, not equipment, so they stay as typed.

## The template and the project

`templates/template.yaml` is the same for every project: what a project must give, what each discipline reads and sends, what it may assume until the real thing arrives, and the usual values with their sources. A project's `project.yaml` holds one project's own values, and any change to a usual value with its reason. `project.py` reads both; `workflow.py` says who can start, what is assumed, owed and out of date.

- **The Master Plan gives MW, never a rack.** `master_plan` in `project.yaml` (`master_plan.py`) has the phases, the hours of fuel and the side the utility comes from; white space names its rack in `white_space.yaml`, from `catalog/equipment/racks.yaml`. A project has a Master Plan or an `it_load`, not both.
- **The batteries follow the generator** (`battery_needed_time` in `engines/electrical.yaml`) unless the project asks for longer. `ready_in` and `lasts` on an item let the platform check it for any engine's design.
- **The agent sees what its tools return and nothing else** (`design_agent.py`). When a check is added somewhere new, make sure that `check_design()` returns it, and that no tool's description promises more than it looks at.
- **Every project says whether it designs for growth**, under `future`, and with yes how (`Future` in `project.py`). Ask `project.future`; an engine gets `power_growth`, which is 1 for none. Never assume growth a project hasn't asked for.
- **A rating is not a load.** An item's `gives` is its full rating; how much of it may be drawn is the project's `most_loaded`, for the kinds listed under `most_loaded` in the template. An engine sizes to it, and `Joined._supply()` checks it.
- **What can't be judged yet is not a failure.** `Joined.to_settle()` holds what waits for a number nobody has given, such as how long racks run without cooling, and what an engine lists as `unsettled`; it is shown apart from the findings. Something left out because it doesn't fit is a failure, not that: an engine lists it under `left_out`, and `Joined` puts it first in the findings. Phases of the Master Plan that aren't drawn are too.
- **Busway and conduit hang on top, straight under the trusses; pipes hang below them** (`overhead` and `busway_zone` in the template), and at least `ceiling_space_m` is kept above the data hall's false ceiling. A pipe over a room it serves hangs high enough for an elbow down and a straight piece through the tile.
- **What may not stop says so** (`keeps_running` on an item): electrical feeds it from a UPS, and the platform checks that it does.
- **Runs are laid in order before they are laid over each other.** `engines/wiring.py` sorts them so none crosses, and only falls back to another height when no order will do (`crossings()`, `outward()`).
- **Runs laid now for later are the platform's to draw**, from `later` in a design: today's runs named in `like`, a tier deeper, when the project's `stubbed_in` asks for them. They are in `Joined.stubs` and in no design.
- **A value the project gives is in the project's `project.yaml` only.** A rule file asks for it with `from_project: it_load` in place of a `value`; with both, the value is used when the project says nothing.
- **Racks are white space's**, in `rules/white_space.yaml`: the rack, its count, aisles and clearances, and its heat by liquid and by air. The hall is the architect's, and `hall_fits_racks_ok` compares the two. A project may not know its rack yet, so those inputs are optional in the template.
- **What a schedule holds** is in `templates/schedules/`, one file each. `made_from: items`, `buried_runs` or `openings` fills it from the designs, with the columns `_item_row()`, `_run_row()` and `_opening_row()` in `workflow.py` offer; `made_from: rows` checks rows a discipline sends.
- **A new kind of equipment or run** goes under `made_of` in the template, in the output it belongs to.
- **What an engine reads is one file**, from `Workflow.inputs(discipline)`. Its `version` is a code for everything in it; the design repeats it as `made_from`, so a later change to any of it marks the design out of date and says which.

## The site

A project's `site.yaml` is the architect's: yards for outdoor equipment, areas to keep clear, and buried routes. Everywhere else outside is gravel that trucks may drive on, with no edge given. `site_plan.py` places them from the building's edges and rooms, so they move with the building.

- **The architect says where, the discipline says how big.** A run names a `route` and gives its own size; `SitePlan.path()` works out where it goes. Don't write coordinates for a run the site layout has a route for.
- **Services in one route keep their order and working space through every turn**, so they can't cross. They lie in the order their discipline sends them, the first on the left going from the yard to the room; `side_by_side` lists the kinds a route may hold. The mechanical stand-in sends each loop's supply and return as a pair.
- **Edges are `outside_x0`, `outside_x1`, `outside_y0`, `outside_y1`**, as in the door schedule. In the studio's plan view they are top, bottom, left and right.
- **Equipment names its yard** in `room`; it must stand inside it with the yard's `clear_around`, and nothing may stand outside a yard. Anything buried outside gets the gravel's `cover_under`.

- **Doors need floor in front of them.** `doorways.py` works out how much on each side (`door_clear` in the template, or the leaf when it swings that way) and whether each delivery route's load can still cross a room past what stands in it. Engines get the same areas as `keep_clear` in their inputs, with where each route `comes_up`; the stand-ins place around both with `along_walls()` in `engines/common.py`.

- **Runs with a path of their own get the same checks.** `run_space.py` works out the floor a run takes and the walls and floors it goes through. Low ones may not cross a doorway, a delivery's way or an area kept clear for trucks (`truck_headroom`); none may go through the racks; each has to reach what it says it serves. A hole in a wall or floor isn't a fault: it goes in the openings schedule.

- **Yards keep room to drive between them.** `apart` is the least space from a yard to any other. One beside a room slides along its side to keep it from a yard round the corner, however long that one grows; `SitePlan.problems()` names any that are closer.
- **Pipes overhead may cross working space** once they are `pipe_headroom` up, but not pass over equipment. Buried ones may pass under working space, but not under equipment in a yard. The stand-in's yard is in `engines/piping.py`: two rows of units facing an aisle that points at the building, long runs side by side under it, and branches that cross below them.

- **The stand-in's mechanical room is in `engines/pump_room.py`.** Supplies come up at the outer wall and cross near the trusses; returns come through the inner wall, drop to their loop's pumps, and go out under the floor at the depth they have in the yard (a run on a route with `comes_up: false`). The row of pumps moves along the wall so the returns come in straight; `jog()` moves a pipe sideways with two 45s, or two 90s when there is no room. A unit's own piping, `Joined._piping()`, may be in its working space.
- **three.js is in `static/three/`**, served by Streamlit (`.streamlit/config.toml`; the rest of that folder is git-ignored because secrets live there). The page fetches it as text and falls back to jsdelivr. A new add-on goes in `ADDONS` in `web/index.html` and in that folder.

- **A room has two heights.** `height` is the floor to the trusses (`clear_height_m` unless the room has its own), and `ceiling` is the false ceiling, left out when the room is open to the trusses. Doors, windows and deliveries go by `layout.top(room)`, the lower of the two. Pipes run between them: the checks name one that hangs in sight below a ceiling, unless it serves something in that room, or goes up into the trusses.
- **Equipment inside stands on a raised pad** when its design lifts it off the floor by `pad_height`. `pads.py` works the pads out, and the door and delivery checks measure from the pad's edge.

## A discipline's design

An engine for one discipline writes one file, in the form every discipline shares (schema in `coordination.py`):

```yaml
discipline: mechanical
source: who or what made it      # required; an entry can give its own
status: preliminary              # or confirmed
                                 # front: {side: x1, space: 48 in}, on an item: the side it is worked on from, and the floor to keep clear there
space:                           # optional: the least room it needs in a yard or a room, now and grown
  - {place: chiller_yard, length: 115 ft, width: 110 ft, later_length: 118 ft, later_width: 178 ft, why: 11 units}
problems: []                     # optional: what the engine could not work out, a sentence each
items:                           # equipment, as upright boxes standing on the floor
  - id: CH-1                     # unique across every discipline's file
    type: chiller                # a kind under made_of in the template, in something this discipline sends
    position: {x: -60 ft, y: 40 ft}      # its low corner: x along the rack rows, y across them
    size: {length: 12 ft, width: 40 ft, height: 9 ft}    # length along x, width along y
    clearance: 4 ft              # optional: bottom, room, weight, clearance, gives, needs, assumption
    gives: {cooling: 2500 kW}
    needs: {power: 600 kW}
runs:                            # pipes, duct banks, busway
  - id: CHWS-1
    type: chilled water supply
    from: CH-1                   # an item, another run or a room
    to: data_hall
    diameter: 12 in              # outside; or width and height
    top: 42 in below ground      # or bottom; above or below, floor or ground. A point can have its own.
                                 # In place of top and path: `route: chilled_water`, from the site layout
    path:                        # its centerline in plan
      - {x: -48 ft, y: 60 ft}
      - {x: 4 ft, y: 60 ft}
    carries: {cooling: 2500 kW}
```

- **Measurements only, never a formula.** The file may come from someone else, and formulas run as code.
- **An engine writes only its own file.** It may read the building and other disciplines' files. A change to the form is a change to `coordination.py`, made before the engines use it.
- **Distances designs are checked against** go under `defaults` in the template with a source, never in Python.
- Try a folder of designs with `python workflow.py tests/data/designs`.

## A discipline's engine

`engines/` holds simplified stand-ins, one module and one rule file for each discipline, until that discipline's engineer sends designs from an engine of their own. A design in `designs/` always takes the stand-in's place.

- **An engine is a function `design(data)`**: its inputs file in, its design out, both as plain data. List it in `ENGINES` in `engines/__init__.py`. It never touches the graph, the project or another design: if it needs something more, add it to the inputs in `workflow.py`, where an outside engine gets it too. See `docs/connecting_an_engine.md`.
- **Its numbers are in its YAML file**, in the same form as `rules/`: every input with a source, every calculation with a worked example. No engineering value in the Python.
- **Say what feeds what** in `feeds`, down to each unit: `{from: SG-1, to: UPS-1, power: 1040 kW}`. That is how the platform knows everything that needs power or cooling gets it, before any path is drawn. Mark a standby unit `spare: true`; it is left out of the load.
- **It is for any building.** Find a room with `rooms_for(inputs, "ups")`, by the `purpose` the architect gives it in `layout.yaml`, never by its name. Choose how many units, loops and rows from the load and the space. `tests/test_any_size.py` runs every engine from 1 to 200 MW on the plain buildings in `tests/plain_hall.py`; add a new engine there. Passing there doesn't mean everything is drawn: past some loads the busway and the racks' pipes are left out and say so.
- **It says the least room it needs** in the design's `space`: a line for each yard and room, now and grown by the project's `power_growth`. A room's length is along x; a yard's is along the building. `test_the_space_the_engines_ask_for_is_enough_now_and_grown` builds to those sizes.
- **What it can't work out goes in the design's `problems`**, a sentence each, and the platform shows it as "not worked out". A ValueError from an engine becomes one too, so the other disciplines go on.
- **It never checks its own fit.** It lays equipment out where the architect said, and the platform's checks say when that no longer works.
- `engines.run()` runs them in turn until nothing changes, because two engines may read each other.
- **Say it isn't for design**, in `source`, and mark a guess `TBD: <who confirms it>`.
- A new kind of item or run also needs a style under `equipment` in `standards/drawing.yaml`.

### Equipment catalogs

`catalog/equipment/` has one file for each kind of unit, read by `equipment.py`; tests are in `tests/test_equipment.py`.

- **A unit's size, weight, rating and power are in its catalog only.** An engine's rule file says under `equipment:` which catalog a kind comes from, what all of them together must meet (`needs`) and how many to have running at most (`most`). The unit's numbers become inputs named after the kind, such as `chiller_kw` and `chiller_length_m`.
- A project may name a unit under `equipment:` in its `project.yaml`. Otherwise the smallest that does with no more than `most` is taken, or the biggest there is.
- **Every line has a maker's page as its source.** A number no maker gives starts its source or assumption with TBD and says how it was estimated. Never fill one in without saying so.
- A rating holds at its maker's conditions. Say which in `assumption`.

## House rules for rule files

- **Names** are lowercase with underscores and end in their unit where there is one: `hall_width_m`, `floor_load_kpa`, `it_load_kw`.
- **Every input needs a `source`.** If the value is not confirmed yet, write `TBD: <who or what will confirm it>`. Never invent a source.
- **Formulas** may use other node names, arithmetic, comparisons, and only these functions: `ceil`, `sqrt`, `min`, `max`, and `grid_gap(a0, da, na, b0, db, nb)` (the smallest distance between two rows of evenly spaced points, such as ties and the bars they pass), and `room_gap(ax, ay, al, aw, bx, by, bl, bw)` (the distance between two rectangles in plan, negative when they overlap). The door functions `wall_axis`, `shared_wall`, `door_x`, `door_y` and `turn_spare` are for the formulas `doors.py` writes. A formula can use nodes from any rule file.
- **A name is defined once** across all files. The loader rejects duplicates.
- **Units.** Inside, the engine is SI, and a node's declared `units` must be the internal unit for its quantity: `m`, `m²`, `m³`, `kg`, `kg/m`, `kPa`, `kW`, `m/s²`, `kN`, or a count (`racks`, `bars`, `pieces`, ...). The name's suffix must agree (`_m` is `m`, `_kpa` is `kPa`). Write a value in whatever unit it was given in, with the unit in the value: `value: 20 ft`, `value: 8 in`. The loader converts it with pint. Never change `units:` to `ft`; the loader rejects it.
- **No hidden conversions in formulas.** A conversion factor is a named constant input (`newtons_per_kilonewton`), never a bare `1000`. The tests run every formula with units attached, and a formula whose units don't fit, or whose number changes once pint does the conversion, fails.
- **Display units** are set in `settings.yaml`, never in code or rule files. Show a value with `g.shown(value, units)`, or `g.text(value, units)` for the display value with the internal value after it; never format units by hand.
- **Bar sizes** are chosen in a rule file's `bars:` list (`name`, `size` such as `"#5"`, `source`). Each becomes `<name>_dia_m` and `<name>_weight_kg_per_m` from `catalog/rebar_us.yaml`. Catalog files hold manufactured sizes and their published properties, not design choices.
- **Every calculation and check needs at least one worked example.** `given` must list exactly the formula's direct inputs. `expect` is the result worked out by hand, not copied from running the code. `note` shows the hand calculation. Use `rel` (relative tolerance, default 1e-6) when the expected value is rounded.
- **Changing a formula is a rule change.** Update its examples with new hand calculations in the same commit, and say why in the commit message. Never edit an `expect` value only to make a test pass.

## Checking your work

```
python -m pytest          # the quick ones; add --all after a change to app.py, door_table.py, window_table.py, sizes.py or schedule_file.py
```

This validates every rule file against the schema in `rules.py`, runs every worked example, and runs the engine tests. A rule file with a missing source, a misspelled field, an unknown node name or a duplicate name fails with a message naming the file and the rule.

If you change any rule, regenerate the baseline calculation package and commit it with the change:

```
python graph_engine.py
```

## Code changes

- `graph_engine.py` (engine), `rules.py` (loader and schema), `rooms.py` (rooms and walls), `doors.py` (doors, exits and routes), `units.py` (unit conversion, checks and display), `view.py` and `app.py` (viewers), `design_agent.py` (agent). Changes here need tests in `tests/` in the same commit.
- The engine and viewers contain no engineering values; they only display what the rules compute.
- **The studio writes to the project only through `schedule_file.save_files()`,** and only when `saving_allowed()` says so (the `STUDIO_CAN_SAVE` secret, on localhost). The online studio is public: never add another way to write a file.
- **Never pass text typed in the studio to a formula.** Formulas run as Python code and the studio is public. Typed values go through `door_table.measurement()` or a control with fixed choices.
- Studio controls (which inputs get a slider or a pick-one control, and slider ranges) go in `standards/studio.yaml`, never in `app.py`.
- Drawing styles (colours, opacity, outlines, which check turns a layer red) go in `standards/drawing.yaml`, never in `view.py`. Layer names must match the keys `layout_boxes` or `layout_lines` returns, and each layer's `kind` (boxes or lines) must match which one draws it.
- Public functions get Google-style docstrings: a one-line purpose, then `Args:`, `Returns:` and `Raises:` as needed. Give the unit of every physical quantity (m, kPa, kW). Private helpers (leading `_`) and nested functions get one line.
- Do not commit generated files: `reports/`, `view.html`, `.coverage`.
