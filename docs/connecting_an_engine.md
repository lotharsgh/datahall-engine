# Connecting your engine

Your engine keeps its own rules, tools and language. It connects through two small YAML files: it reads one and writes one.

```
platform  -- mechanical_inputs.yaml -->  your engine  -- mechanical.yaml -->  platform
```

## 1. Read the inputs

In the studio, open **Exchange with the disciplines' engines** and download your discipline's inputs. Or, in this repo: `python workflow.py --inputs mechanical inputs.yaml`.

The file holds everything the template says your discipline reads: the project's values, the rack layout, the rooms, the doors with the floor to keep clear at each (`keep_clear`), the yards and routes with where each comes up inside (`comes_up`), and the other disciplines' equipment. What hasn't arrived yet says what to assume for now:

```yaml
version: v93b130-8bad40-7d862e-18cea7-01fd95-323251-70e738
inputs:
  cooling_loads: {liquid: 7000.0, air: 3000.0}
  electrical_equipment:
    assumed: {cooling: 500.0}
```

Lengths are in m, weights in kg, power and cooling in kW.

## 2. Write a design

```yaml
discipline: mechanical
source: your engine and its version
made_from: v93b130-8bad40-7d862e-18cea7-01fd95-323251-70e738     # copy of the inputs' version
items:
  - id: CH-1
    type: chiller
    room: chiller_yard
    position: {x: -60 ft, y: 40 ft}      # its low corner
    size: {length: 27 ft, width: 88 in, height: 106 in}
    gives: {cooling: 1000 kW}
    needs: {power: 250 kW}
    spare: true                          # only for one that stands by
runs:
  - {id: CHWS-1, type: chilled water supply, from: chiller_yard, to: mechanical, route: chilled_water, diameter: 14.75 in}
feeds:                                   # what feeds what, whether or not its path is drawn
  - {from: CHWS-1, to: UPS-1, cooling: 40 kW}
```

- A plain number is in the units above; or write the unit: `27 ft`, `88 in`, `1 MW`, `300 tons`.
- A run that follows one of the site's routes gives only its size. The platform works out its path and how deep it has to be. Give `top` as well, such as `top: 5 ft below ground`, to put it deeper, and `comes_up: false` to leave it under the floor for another run to go on from.
- Measurements only, never a formula.
- `gives` is the full rating. The project says how much of it may be drawn from a transformer, generator, switchgear or UPS (`most_loaded` in the inputs, usually 0.8), and the platform checks that.
- `front: {side: x1, space: 48 in}` keeps the floor clear on the side a unit is worked on from, and `headroom: 18 in` keeps the space above it clear of everything but its own pipes and cables.
- `keeps_running: true` is for equipment that may not stop when the utility is lost. Electrical has to feed it from a UPS, and the platform checks it.
- What your engine can't decide yet goes in `unsettled`, a line of text each. It is shown as still to settle, not as a failure; use `problems` for what is wrong.
- `made_from` is optional. With it, the platform says when your design is out of date and which input changed. Without it, the design is still used and checked.

## 3. Send it back

Upload it in the studio, under **Engines** in the sidebar, or put it in `designs/`. It takes the place of our stand-in. The platform then checks it against the building and every other discipline: clashes, cover, space, yards and rooms, blocked doors and ways through, racks, whether each run arrives, power and cooling supplied.

## When your engine reads something else

| It comes from | What it takes |
| --- | --- |
| Your own engine | Nothing. It stays there |
| The client or the project | One line under `project_inputs` in `templates/template.yaml`, and the value in the project's `project.yaml` |
| Another discipline's equipment or runs | Their kind under `made_of`, and a line under what you read |
| Another discipline, as a new kind of data | A small addition to the platform, once, for every project |

`engines/mechanical.py` and `engines/electrical.py` are working examples. They are simplified stand-ins, not for design, and each uses nothing but its inputs file.
