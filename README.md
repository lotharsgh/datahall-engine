# Data Hall Parametric Engine

[![tests](https://github.com/lotharsgh/datahall-engine/actions/workflows/tests.yml/badge.svg)](https://github.com/lotharsgh/datahall-engine/actions/workflows/tests.yml)

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://lotharsgh-datahall-engine-app-2jf9vm.streamlit.app)

**Try it live:** [lotharsgh-datahall-engine-app-2jf9vm.streamlit.app](https://lotharsgh-datahall-engine-app-2jf9vm.streamlit.app). Move the IT load slider and watch every discipline's equipment and checks follow. (If it has been idle, it takes about a minute to wake up.)

**A platform that joins the disciplines of a data center design.** Each discipline works from the others' results and sends back its own design. The platform puts them in one model and finds the conflicts that no single discipline can see in its own files.

![The whole site: generator yard, duct banks, chiller yard, buried pipes and the building](docs/images/site.jpg)

*A 10 MW design. The racks set the heat, the heat sets the chillers and dry coolers, their power sets the generators, and the building, yards, pipes and duct banks follow. All of it is computed from the inputs, and every number traces back to its formula, assumption and source.*

![The same site at 12 MW and less liquid cooling, with what no longer fits in red](docs/images/overloaded.jpg)

*The same site asked for 12 MW, with less of it cooled by liquid. What no longer fits turns red, and the checks say why: "GEN-8 (generator) reaches 3'-8" outside Generator yard; it needs 12'-0" round it".*

![The mechanical room: pumps, their drives, supply pipes overhead and returns under the floor](docs/images/mechanical_room.jpg)

*The mechanical room with the building hidden. Supplies cross near the trusses; returns drop through their pumps and leave under the floor, one level below the supplies.*

> **The engineering here is simplified and not for construction.** The mechanical and electrical designs come from stand-in engines with placeholder numbers, so the platform has something to join. A discipline's own engine, in any language, takes a stand-in's place by reading one file and writing one: see [connecting an engine](docs/connecting_an_engine.md).


## What it does

- **Parametric dependency graph.** Each value is a node. Change an input and only the nodes downstream of it recompute (incremental, lazy evaluation).
- **Formula strings as the single source of truth.** A node is written as `"ceil(it_load_kw / density_kw)"`. Dependencies are read from the formula, inputs are bound by name, and the formula in the report is exactly the code that ran.
- **Engineering rules as data.** Inputs, formulas and checks live in one YAML file per discipline (`rules/`), not in code. A schema rejects a malformed rule file and names it; every input must state its source (TBD is allowed, and shows in the report).
- **Worked examples as tests.** Every calculation and check carries a hand calculation in its rule file, and the test suite runs each one. A domain engineer reviews the physics without reading Python.
- **Units at the edges.** Inside, every value is SI in a fixed unit per node. Rule files and the agent take values as people have them (`20 ft`, `8 in`, `2600 lb`); reports, the viewer and the agent show them in the units set in `settings.yaml` (US by default: 35'-4", 8", psf). Every formula is also run with units attached, which catches mixed dimensions and hidden conversion factors.
- **Traceability for every value.** Formula, inputs used, units, assumption, category (requirement / criterion / constant) and source.
- **Calculation package output.** A Markdown report with design inputs grouped by category, then every calculation in dependency order. Scenario reports include a *Changes from baseline* table.
- **Bar list.** The rebar a fabricator would order and bend, by bar mark (size, shape, cut length, count, total length, weight), declared in the structural rule file from the computed lengths and counts. It ends the calculation package and downloads from the studio as CSV.
- **Guardrails.** Schema validation of rule files, clear errors for duplicate names across files, dependency cycles and for formulas that reference unknown nodes; exception-safe cleanup; calculated values and physical constants cannot be set.
- **Design agent.** A Claude-powered agent with tools to list inputs, change a parameter, run every engine and check the whole design, explain a value and write a scenario report. Its system prompt allows only numbers that a tool returned, and no "it works" without the check. `--blind` takes the check away, to see what an agent says when a tool shows it too little.
- **Hall layout.** Racks per row, rows in front-to-front pairs across cold aisles, hot aisles between pairs and along the side walls the outer rows blow at; hall length and width follow from the layout.
- **White space.** Which rack, how many, how they stand, the room they need, and the heat they give off by liquid and by air, all in `rules/white_space.yaml`. A project starts with little more than its compute power, so the file has a stand-in rack until the hardware is chosen. The architect owns the hall itself: if it is given a size, it must hold the racks and their clearances.
- **Rooms.** The architect lists each room in the project's `layout.yaml`: its clear inside size, and where it starts (after another room and the wall between, aligned with a room, or at a distance). Sizes and positions can be formulas, so the data hall is sized by its racks and its neighbors move with it. Default exterior and partition walls, with any single wall set separately; near and away rules between rooms, each with a reason and a source; floor loads checked room by room. The slab grows and shrinks to fit, or is fixed and fails when the rooms outgrow it. Overlapping rooms, missing wall space and broken location rules fail by name; floor area in no room is reported. The layout in the repo is a placeholder that exercises the engine, not a building design.
- **Doors, exits and delivery routes.** Each door joins two rooms, or a room and an outside edge, with its clear opening; it is centered on the shared wall unless placed, works both ways unless it is one way, and is drawn as a double door when wider than a set width. The engine checks that each door fits its wall, that every room has a way outside, that a room has the number and spacing of ways out its engineer entered, and that a delivery's load passes every door and has room to turn. The numbers and their sources are the engineer's; a PASS means those are met, not that a building meets a code.
- **Checks.** Pass/fail rules such as `floor_load_kpa <= slab_capacity_kpa`, reported with their message and listed for the agent.
- **One scene, any viewer.** `scene()` turns the computed design into plain data: each layer's boxes and style, the dimensions, the hall size. Viewers only draw it, so they can't disagree with the engine or each other.
- **3D viewer (three.js).** Instanced racks, outlines, a layer panel grouped by discipline like the studio's sidebar (every section starts closed; a section's checkbox, or All layers, switches all its layers, with a dash when only some are on), hover tooltips, and a true-to-scale plan view. The wheel zooms toward the pointer, a dragged box (Shift-drag in 3D) zooms to exactly what was inside it, in 3D by narrowing the angle of view like a zoom lens; a right-click steps back through box zooms, and Reset view goes back to the start and closes the layer sections, leaving the layers on or off as they were. Embedded in the studio and redrawn on every slider change, keeping your view.
- **Dimensions from the rules.** Drafting-style dimension strings outside the building: a chain of the parts (one typical row pair across, clearances and row along), the hall, and the slab, with extension lines. Each dimension line's length is tested against the node it labels, and the chains are tested to add up to the overall. Labels show the value; hovering shows the node name. Dimension text is placed as a drafter would: along its line, across it in a narrow space, staggered when crowded, and hidden until you rotate or zoom when nothing fits, never overlapping another label or dimension line. The order of those choices is in the drawing standard.
- **Rebar at true size.** Zoom in and the bars become solid round bars at their catalog diameter: the slab mat's two layers touching, lapped pieces side by side in contact, footing bars meeting at the corners by one of three details (L clamp, overlap clamp, U clamp) with their turned ends and corner bars lapped in contact, bends on the bend diameter from the rules, bars along one side resting on those along the other where they cross, and ties at every corner, as the engineer chooses: closed stirrups round the outside of the bars, hooked 135° at one corner; two-piece ties, an open U stirrup closed by a cap tie (135° and 90° hooks), for cages a closed loop can't be threaded onto; or straight cross bars on top of (or under) the bottom and top bars. Zoomed out, where the thickest bars would be under a pixel and a half wide, all the rebar is drawn as thin lines instead; the whole cage switches together.
- **Wireframe theme.** One button switches the viewer to a dark look: faint faces, glowing edges, an amber building outline, a ground grid kept clear of the building and its dimensions, and dimension text on opaque tags. The design is the same; only the drawing changes, and every color is in the drawing standard.
- **Drawing standard as data.** Layer colors, opacity, outlines, which check turns a layer red, and the dimension style live in `standards/drawing.yaml`, validated like the rule files and shared by both viewers.
- **Design studio (Streamlit).** Controls rerun the engine live; results, checks, the 3D viewer and a calculation package download for the scenario. The sidebar has a collapsible section per discipline, built from `standards/studio.yaml`: which inputs get a slider or a pick-one control, with each slider's range in US or SI units, and bar-size pickers (#3 to #8, from the rebar catalog) for the slab, footing and tie bars. A picked size changes the bar's diameter and weight and everything downstream, and the calculation package marks it as a studio pick. Adding a control is a line of YAML, checked against the rule files.
- **Room and yard sizes.** Under Schedules in the studio's sidebar, type a new length or width for a room or a yard: the walls, doors, yards, routes and both engines' equipment follow, and the checks say what fits.
- **Cost and time.** What a design would cost and how many months it would take, from what the engines drew, prices anyone can update in `catalog/costs.yaml`, and delivery times. It says which equipment the project waits for and what each month of waiting is worth, and shows the loads where the price jumps because one more generator or UPS is needed. Rough numbers to compare layouts, not quotes. Try `python cost.py 5 6 7 8 9 10`.
- **Lessons that stay learned.** `standards/design_lessons.yaml` lists what makes a good layout, such as no needless 90s in a pipe, and the test that fails when a later change forgets it.
- **Rooms and yards that size themselves.** The electrical, mechanical and UPS rooms and both yards are as big as their equipment needs, rounded up to 6 in, and the building and its slab follow. Change the load or the battery time and the walls move. Type a size and it stays fixed; the checks then say whether everything fits.
- **Door schedule.** Under Schedules in the studio's sidebar, every door in a table: move, resize, add or delete one and the drawing, checks and report follow. Adding a door offers only rooms that share a wall and says how big a door fits there as it is typed, keeping the trim and some finished wall clear of the side walls (8 in, set in `rules/architectural.yaml`). Inside doors open into the room you reach from the lobby and outside doors open out, unless the schedule says otherwise; the studio works out the hand (LH, RH, LHR, RHR), the drawing shows each swing, and doors that hit each other or a wall fail by name. An entry can also be a roll-up door, or an open side with no door. An edit that can't work (a deleted door a delivery needs) says why, and the last doors that worked stay on screen. A new door starts at the default size in the rule file, with a sketch of where it lands in its wall. Tick a door in the table and *Edit door* opens the same fields filled in, to move it to another wall or change anything about it; *Delete door* names the ticked doors and asks before they go. The drawing follows the fields while a door or window is added or edited, before anything is saved. Undo and redo step through every change. On your own computer, *Save to project* writes the project's `doors.yaml`, changing only the lines of doors that changed so comments stay; the online studio offers that file as a download instead. The page is public, so a length takes a plain measurement only, never a formula.
- **One form for every discipline.** Each discipline's engine sends a YAML file in the same form: *items* (chillers, transformers, switchgear) as boxes with what they give and need, and *runs* (pipes, duct banks, busway) along a path. `coordination.py` joins the files with the building and finds what no single discipline can see in its own: a chilled water pipe through a duct bank, equipment nothing feeds, equipment or a low pipe in front of a door, a run through the racks or one that stops short of what it serves, racks without enough power or cooling, a buried run too shallow or too close to another, a pipe through the footing. Files hold measurements only, never formulas, so a file from someone else can't run code. The distances are in `templates/template.yaml`, each with its source.
- **Site layout.** A project's `site.yaml` says where things go outside: yards for generators and chillers, a concrete pad at the truck door to keep clear, and buried routes, with open gravel for trucks everywhere else. A route names its yard, its room and what runs in it side by side; the engine works out the path, keeping each service's order and working space through every turn, deep enough for trucks to pass over. Equipment outside a yard or too near its yard's edge fails, and so do routes that run into each other. It all moves with the building, and the viewer draws it.
- **Discipline engines, joined.** `engines/` holds a simplified stand-in for the mechanical engineer's engine, not for design. It reads the racks' heat, the site layout and the mechanical room; sizes chilled water loops for the heat that leaves by air and a warm water loop with dry coolers for the racks' liquid heat, with a spare of each unit; and sends back chillers, dry coolers, pumps with their drives, every pipe between them with its size and insulation, and the power they need. Raise the IT load and it runs again: when the units outgrow the architect's yard or the pumps outgrow the room, the check says so and the drawing turns them red. A real design in `designs/`, or uploaded to the studio, takes its place.
- **Two engines that feed each other.** The electrical stand-in, also not for design, reads the power each chiller, dry cooler and pump needs and sizes the site in blocks, one of them spare, none loaded past 80% of its rating (the project can change that): a transformer, a generator and outdoor switchgear in the yard, a duct bank to the building, UPS units with batteries, and a distribution board. The UPS units' heat goes back to mechanical, and the two run in turn until neither changes. The joined result says what feeds what, down to each pump, writes the panel schedule, and gives the current from the utility.
- **Exchange with outside engines.** An engine reads one file of inputs and writes one design file, in any language: see [`docs/connecting_an_engine.md`](docs/connecting_an_engine.md). The studio offers each discipline's inputs, takes its design back in place of the stand-in, says when a design is out of date and which input changed, and gives the joined report across all of them. An uploaded file is only read, never saved or run, and only its sender sees it.
- **Projects.** Each building has a folder in `projects/`, and everything outside it is shared: the rules, the template, the catalogs and the engines. The studio shows a menu when there is more than one, and `python workflow.py --project <folder>` works with one of them. The sample is `projects/sample_10mw`; the new one, `projects/campus_74mw`, starts from a Master Plan.
- **Master Plan.** A project can start from what the whole site has to hold: MW of compute for each phase, which building it is in, and whether it is a duplicate of an earlier one. What isn't drawn yet is a failure at the top of the page, so nobody takes one phase for the whole.
- **Nothing left out quietly.** When there is no room to draw something, such as the busway to the racks, that is a failed check, first in the list.
- **Generators, batteries and fuel.** The batteries last as long as the generator takes to start, by its maker's numbers and the tries it is allowed. Under each generator is a tank for the hours the Master Plan asks for at the load it carries: double-walled, or single-walled inside walls that hold a spill and rain. Each has a fill point a truck can draw up to, with a curb, and steps to the generator.
- **Fire road.** A site can have a road round the building. The checks measure the way round to the farthest wall, and the road's width.
- **Equipment from makers' catalogs.** `catalog/equipment/` lists chillers, dry coolers, generator sets, transformers, switchgear, UPS units, batteries, pumps and drives, with sizes, weights, ratings and where each number comes from; what no maker's page gives says TBD. A project names the unit it wants, or the stand-in engine takes the smallest that does the job without too many of them. The equipment schedule and the hover tips give the model. An engineer checks each one with its maker.
- **Engines for any size of building.** The stand-in engines work from 1 to 200 MW, on any layout: they find rooms by what they are for, not by name, and choose the units, the loops, the bays of the chiller yard, the rows of generators and the rows of UPS units to suit. The tests run them on two plain buildings with nothing chosen for them, and nothing may be wrong where there is room. What doesn't fit, or can't be worked out, is reported and never stops the page. The limit today is overhead: in the sample building the busway and the racks' pipes fit up to about 13 MW at 40 kW a rack, and removing it is the next step ([where this is going](docs/direction.md)).
- **Space to build and to grow.** Each engine says the least room its equipment needs in the yards and rooms, now and when the project has grown (2.2 times the power in the same hall, unless the project says otherwise). The studio, under *Exchange with the disciplines' engines*, and the joined report set that beside what the architect gave, and say what fits, what doesn't and what has no room to grow. The tests build plain buildings to exactly the sizes asked for, and nothing may be wrong in them.
- **Batteries by run time.** A project says how long the batteries carry the load (5 minutes unless it says otherwise), beside its compute power, and the electrical engine works out the cabinets and the UPS room from the two. UPS units face their batteries across an aisle, and a check on every design fails equipment whose front is blocked by other equipment or a wall.
- **Wired overhead.** Busway runs from each block's duct bank to its UPS units, back along the hall, and over every row of racks, with the battery cables and a disconnect for each battery. It is laid in order, so that nothing crosses that doesn't have to: the first duct bank goes to the farthest UPS units, and those feed the farthest racks. What does cross hangs higher. Conduit with more than four quarter bends between pull points is found, and needs a pull box. Busway and conduit have the space straight under the trusses, and pipes hang below it, so a leak can't drip on them, yet high enough for an elbow and a straight piece down through the ceiling tile. Past a certain size it no longer fits between the racks and the trusses, and the platform says so instead of drawing it. Pipes and duct banks for later growth are drawn under today's, capped below the floor.
- **Water to the racks.** Cooling units (CDUs) stand past the far ends of the rows, each with a heat exchanger, so the building's warm water and the racks' own never mix. The engine picks them from a catalog with one to spare, drops the building's water straight down through the ceiling to each, and runs the racks' water below it to the aisle behind every row. They run from the UPS units, since they may not stop.
- **When the utility is lost.** A project says what its batteries are for: to last until the generators take over, or long enough for a controlled shutdown. The platform follows what feeds what and says when the batteries would carry the racks with nothing cooling them. It fails that once the engineers have given how long the racks can go without cooling, and until then lists it as still to settle.
- **Designed for the future, or not.** Every project has to say, under `future` in its `project.yaml`. With yes it says how: empty space in the hall, open ground kept beside the building, how many times the power and cooling, yards and rooms built full size now or over open ground later, and whether pipes and duct banks for the growth go in the ground now. The hall is sized for it, the drawing shows the ground kept clear, the engines size what comes later, and the checks fail what would stand in its way.
- **Blocks of rows.** Racks stand in one or more blocks side by side with a cross aisle between them, so the hall can be made longer or wider.
- **One template for every project.** No discipline can start without someone else's results. `templates/template.yaml` says what a project must give, what each discipline reads and sends, what it may assume until the real thing arrives, and the usual values with their sources; `project.yaml` holds only what is particular to one project. `python workflow.py [folder of designs]` prints who can start, who is waiting and for whom, what is assumed, what is still owed, and whose design is out of date because something it used has changed; then the equipment and buried-run schedules and the checks across disciplines. What each schedule holds is a file in `templates/schedules/`.
- **Window schedule.** Windows work like doors, with their sizes in a catalog (`catalog/windows.yaml`) by type: W1, W2 and so on. The studio offers only the sizes that fit the chosen wall and stay 18 in from its side walls (also in `rules/architectural.yaml`), sizes are added, edited and deleted the same way as windows, and changing a size changes every window of that type; one that a window still uses can't be deleted; the report lists just the types in use. Each window has a sill height or follows the default. Two openings that overlap in one wall fail by name, and the studio says where the wall is free.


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
    formula: racks * rack_weight_kg * g_accel / newtons_per_kilonewton / hall_area_m2
    units: kPa
    assumption: weight spread evenly over the hall floor

examples:
  - node: floor_load_kpa
    given: {racks: 250, rack_weight_kg: 1200, g_accel: 9.81, newtons_per_kilonewton: 1000, hall_area_m2: 531}
    expect: 5.5424
    rel: 1.0e-4
    note: 250 x 1200 kg x 9.81 m/s² = 2943 kN; 2943 / 531 m² = 5.5424 kPa
```

Moving the rules out of Python changed no result: the regenerated baseline report matched the hard-coded version line for line except for its date. [`CLAUDE.md`](CLAUDE.md) gives AI coding agents the same house rules: names carry units, every input has a source, every calculation gets a worked example in the same commit, and no engineering values in code. The 3D view follows that too: slab thickness and ceiling height come from the rule files.

**Units: fixed inside, chosen at the edges.** Formulas are written against each node's internal unit, so that unit never changes. What changes is how a value is written in and how it is shown. A rule file can say `value: 20 ft`; the loader converts it with [pint](https://pint.readthedocs.io). The display units in `settings.yaml` change what the report, the viewer and the agent show, never what is computed. The calculation package shows both: `slab_thickness_m = 8" (0.203 m)`.

| Quantity | Internal unit | Name ends in | US display | Write US values as |
| --- | --- | --- | --- | --- |
| Length | m | `_m` | ft-in | `20 ft`, `8 in`, `5/8 in`, `20 ft + 4 in` |
| Area | m² | `_m2` | ft² | `500 ft**2` |
| Volume | m³ | `_m3` | yd³ | `40 yd**3` |
| Mass | kg | `_kg` | lb | `2600 lb` |
| Mass per length | kg/m | `_kg_per_m` | lb/ft | `1.043 lb/ft` |
| Pressure | kPa | `_kpa` | psf | `100 psf` |
| Force | kN | `_kn` | kip | `10 kip` |
| Power | kW | `_kw` | kW | `500 kW` |
| Acceleration | m/s² | - | ft/s² | `32.2 ft/s**2` |
| Speed | m/s | `_m_per_s` | ft/s | `8 ft/s` |
| Flow | m³/s | `_m3_per_s` | gallon/minute | `1500 gallon/minute` |
| Temperature rise | K | `_k` | K | `10` |
| Heat held | kJ/m³/K | `_kj_per_m3_k` | kJ/m³/K | `4186` |
| Current | A | `_a` | A | `1600` |
| Voltage | V | `_v` | V | `14.4 kV` |

Lengths in ft-in show under 12" in inches (8", 5/8") and from 12" up in feet and inches (1'-1", 35'-4 1/2"), rounded to 1/8" by default. Counts (racks, bars, pieces) have no unit to convert. A declared unit other than the internal one, a name whose suffix disagrees with its unit (`_ft`), or a formula with a bare conversion factor fails when the rules load or when the tests run. A test keeps this table in step with `units.py` and `settings.yaml`.


## Files

| File | Purpose |
| --- | --- |
| `graph_engine.py` | `Node`, `Graph`, formula helpers, checks, report generation, `build_graph()` |
| `rules/*.yaml` | Engineering rules, one file per discipline: inputs with sources, formulas, checks, worked examples |
| `projects/` | One folder for each project: `project.yaml` (its compute power or its Master Plan, its location, and any change to the usual values with a reason), `white_space.yaml` (the rack, by its name in the catalog), `layout.yaml` (rooms, walls, exits and delivery routes), `doors.yaml`, `windows.yaml` and `site.yaml`. Everything else is shared by all of them |
| `catalog/` | What there is to choose from: window sizes, bar sizes, pipe and breakers |
| `catalog/equipment/`, `equipment.py` | Makers' equipment, one file for each kind, and the module that reads it and picks a unit |
| `rules.py` | Loads and validates the rule files (Pydantic schema) and builds the graph |
| `rooms.py` | Rooms, walls and location rules: turns the room list into nodes, checks and a report section |
| `doors.py` | Doors, ways out and delivery routes: turns their lists into nodes, checks and a report section |
| `door_table.py` | The studio's door schedule: rows to doors and back, typed lengths, the YAML download |
| `windows.py`, `window_table.py` | Windows and their catalog, and the studio's window schedule |
| `swings.py` | What a door leaf sweeps, whether two doors hit each other, and a door's hand |
| `templates/template.yaml`, `templates/schedules/` | The same for every project: who reads what from whom, usual values, and the columns of each schedule |
| `project.py`, `master_plan.py` | Reads and checks the template, the project file and its Master Plan |
| `engines/` | The disciplines' stand-in engines, each with its rules, and what runs them together |
| `docs/direction.md` | Where the project is going, what doesn't work yet, and the order of the work |
| `standards/design_lessons.yaml` | What makes a good layout, and the test that keeps each lesson |
| `docs/connecting_an_engine.md` | How an engine outside this repo connects: the file it reads and the file it writes |
| `symbols.py` | The marks on equipment in the drawing: fans, pumps, generators, transformers |
| `catalog/pipe_us.yaml`, `catalog/breakers_us.yaml` | US steel pipe by nominal size (ASME B36.10M); standard breaker ratings (NEC 240.6) |
| `cost.py` | What a design costs and how long it takes, and how both change with the load |
| `fitting.py` | Rooms and yards that size themselves to what stands in them |
| `workflow.py` | Who can start, what is assumed, owed and out of date; schedules made from the designs; the joined report |
| `coordination.py` | The form every discipline sends its design in, its reader, and the checks across disciplines when they are joined |
| `engines/rack_water.py` | The mechanical stand-in's cooling units in the data hall, and the water to the racks |
| `engines/wiring.py` | The electrical stand-in's overhead busway and battery cables |
| `engines/piping.py` | The mechanical stand-in's yard: two rows of units facing an aisle, and the buried pipes under it |
| `engines/pump_room.py` | The mechanical stand-in's room: pumps on the inner wall, their drives, and the pipes between the yard and the data hall |
| `static/three/` | three.js 0.170.0 (MIT license), the files the viewer reads; jsdelivr is the fallback |
| `pads.py` | The raised concrete pads under equipment inside: how far they reach, and which ones are shared |
| `run_space.py` | The floor a pipe, duct bank or tray takes, and the holes it needs in walls, floors and the roof |
| `doorways.py` | The floor to keep clear at each door, and whether a delivery can still get through a room past the equipment in it |
| `site_plan.py` | Places a project's site layout and works out the routes |
| `solids.py` | The space between boxes, pipes and ducts in any direction, or how deep they overlap |
| `openings.py` | What doors and windows share: where an opening sits, whether it fits, how it is drawn, overlaps |
| `sizes.py` | Room and yard sizes typed in the studio: read, applied to the design, and saved |
| `schedule_file.py` | Saves an edited schedule or catalog, changing only the lines that changed |
| `settings.yaml` | Display units: US or SI, and the US unit for each internal unit |
| `units.py` | Units at the edges (pint): values written as `20 ft` convert to the engine's SI units; declared units and name suffixes checked; every formula re-run with units attached; display units and feet-and-inches |
| `catalog/rebar_us.yaml` | US rebar sizes #3 to #8: nominal diameter and weight (ASTM A615) |
| `CLAUDE.md` | House rules for AI coding agents working in this repo |
| `design_agent.py` | Interactive design agent (Anthropic API, tool use) |
| `standards/drawing.yaml`, `standards.py` | Drawing standard (layer styles, fail style, dimension style) and its validated loader |
| `view.py` | Layout (boxes and dimensions from computed values), `scene()` for any viewer, and the three.js page with the scene built in |
| `web/index.html` | three.js viewer: 3D and plan views, dimensions, legend toggles, hover; reads `window.SCENE` or `web/scene.json` |
| `web/scene.json` | Baseline scene, written by `python view.py` |
| `app.py` | Design studio (Streamlit): discipline sections of controls, results, checks, 3D viewer, calculation package download |
| `standards/studio.yaml`, `studio.py` | Which inputs get studio controls, per discipline, with slider ranges per display system and bar-size pickers; validated against the rule files |
| `tests/` | pytest suite, 1296 tests: engine behavior, worked examples from the rule files, rule-file and drawing-standard validation, layout, dimensions, scene, viewer embedding, checks and reports |
| `calc_report.md` | Calculation package for the baseline design |


## Run it

```
pip install -r requirements.txt
python graph_engine.py          # baseline run, writes calc_report.md
python -m pytest                # the quick tests, includes tests for the viewer
python -m pytest --all          # every test: also the slow ones that click through the studio page
python design_agent.py          # needs ANTHROPIC_API_KEY set in the environment; add campus_74mw for that project
python view.py                  # writes web/scene.json and view.html, and opens the viewer
python -m http.server           # then open http://localhost:8000/web/ for the three.js viewer on its own
python -m streamlit run app.py  # the studio, with live controls and the 3D viewer
                                # to let it save schedules: put STUDIO_CAN_SAVE = true in .streamlit/secrets.toml

python -m pytest --all --cov --cov-report=term-missing    # Test for code coverage (settings in .coveragerc)
```


## Roadmap

- [x] Dependency graph with traceability and calculation report
- [x] Design agent with grounded what-ifs and scenario reports
- [x] Test suite (1296 tests, run on every push)
- [x] Rule files per discipline, schema validation, worked-example tests
- [x] Check nodes (pass/fail limits) in reports and the agent
- [x] CI with GitHub Actions
- [x] 3D view (Plotly) and live design studio (Streamlit)
- [ ] Civil/site discipline: earthworks, berm, sightlines
- [ ] Intake agent: plain-English brief to validated parameters
- [ ] Rooms and engines that ask each other for changes, so a hall of any load works itself out ([docs/direction.md](docs/direction.md))
- [ ] Blocks of power along both sides of the hall, a structure engine, and 800 VDC as a choice
- [x] Cost and time estimates, and where they jump with the load
- [ ] Options comparison
- [x] White-space rules: rack spacing (bayed racks = no gap)
- [x] Drawing standard: layer styles, fail style and dimension style, separate from design rules
- [x] 3D viewer (three.js) from a scene description, with a plan view and dimensions from the rules, embedded in the studio
- [x] Remove the Plotly fallback: one viewer, one set of display units
- [x] A shared form for every discipline's design, with checks across them: clashes, clearances, cover, reach, what feeds what
- [x] Site layout: yards, buried routes and areas to keep clear
- [x] Stand-in mechanical and electrical engines that feed each other, and an exchange for outside ones
- [ ] Room layout: finish it first; the pipe work below follows from it
- [x] Mechanical room piping: fewer 90° turns: pumps lined up with their returns, and two 45° bends where a pipe has to move sideways
- [ ] Mechanical room piping: simpler return pipes around the pumps
- [ ] Mechanical engine, chilled water for the other rooms: one main supply and one main return down the middle of the corridor, easy to inspect, with branches to each room, so a room that moves (such as the high bay to the other side of the building) changes only its own branch. Fan coils may hang above the corridor too, where they are easy to service; wherever they are, both mains need room to pass them. The data hall gets its own return, and the warm water return stays separate
- [ ] Cooling inside the building: coolant distribution units and air units in the data hall, air units for the UPS room and the other rooms
- [ ] A new demo video
- [x] Structural: thickened slab edge as the perimeter footing, checked against the frost depth; slab and footing rebar (counts, spacing, cover), 20 ft stock pieces with 40-diameter laps staggered on alternate bars, ties, 2 bottom and 1 top footing bars, corner details (L, overlap or U clamp) with 50-diameter corner laps, and ties at each corner (start, spacing and count per side, mirrored by default, with a minimum clearance from the corner square, and no tie inside the corner square allowed to run through any of the other side's bars), tie cut lengths with 135° and 90° hook allowances, three tie types, clear spacing between the footing's bar layers, and the slab mat's cover measured to its upper layer; all drawn in the viewer
- [x] Units: values written in US units (`20 ft`, `8 in`) convert to SI on load; internal units enforced; a formula unit check catches mixed dimensions and hidden conversion factors; bar sizes per area from a rebar catalog, with rebar weights
- [x] Display units: `settings.yaml` chooses US or SI for the report, the studio, the viewer's dimensions and tooltips, and the agent
- [x] Rooms: a room list with positions, walls, location rules and floor loads; the slab follows the rooms or is fixed; rooms drawn and named in the viewer
- [x] Doors, required exits per room and delivery routes (the largest load through every door on its way)
- [x] Door schedule in the studio, with the edited list as a download
- [ ] More schedules: floor finishes, the bar list
- [x] Windows: sizes by type from a catalog, placed like doors, with a check that openings don't overlap
- [ ] Rigid insulation outside the footings, covered by the wall finish (the slab size doesn't change)
- [ ] Structural: rack footprint load, rack anchorage and overturning checks
- [ ] Every discipline represented: busway over the racks, fire protection, telecom, controls (BMS sensors, leak detection), architectural roof and walls
- [ ] A user manual per discipline: generated from the rule files (inputs, units, assumptions, sources, checks, worked examples), plus written pages on the decisions behind them
- [ ] Penetrations: a schedule of pipes, conduits and openings through the slab and footings (service, size, location, sleeve or blockout, source), with checks per penetration (edge and corner distances, keep-outs, footing crossings), bars cut at cover around openings plus trim bars, and clashes drawn in the fail style; later generated by the other disciplines' layouts
- [ ] Grounding: a ground grid in the soil under the slab or past the footings (spacing, conductor size, depth, rods), bonding busbars and their risers, the footing rebar checked as a concrete-encased (Ufer) electrode, and checks that the grid clears the footings; sources NEC 250, TIA-607 and IEEE 80/142, values confirmed by an electrical engineer
- [ ] Footings that follow any building outline (bump-outs, angled or curved walls), with corner details and ties per corner rather than per x and y side
- [ ] Click a part in the viewer to see its formula, inputs and sources
- [ ] Branching scheme (to be worked out): `develop` for software work, with `master` as the base the live studio deploys from; discipline branches for design changes (a studio "Save scenario" that commits an engineer's changed inputs to their branch); merges checked by the full test suite, since two disciplines can merge cleanly and still fail each other's checks; the baseline report built after a merge or by CI instead of committed on every branch; pull requests once there's a team
- [ ] Saved layer setups: each person saves the layers and sections they work with (the electrical engineer's, the mechanical engineer's) and loads them later; viewer settings only, not design inputs
- [ ] Controls: BMS points list generated from the design, served by a BACnet/IP controller simulator; later, compare the design points list with a scan of what is installed (a commissioning check)

Built with Claude as a pair programmer.
