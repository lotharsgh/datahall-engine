# Where this is going

Read this before changing how anything is sized, placed or routed. It says what the platform has to become, what stands
in the way today, and the order of the work. `CLAUDE.md` has the house rules; `standards/design_lessons.yaml` has what
makes a good layout.

## The big picture

**The platform joins the disciplines' engines. It is not a CAD program, and it does not do an engineer's design for them.**
A requirement goes in, such as a compute load. Every discipline works out what it needs, the building and the site change
to hold it, and the platform says whether everything works, what it costs and how long it takes. Then another idea can be
tried and judged the same way.

**Requirements come first, and everything else may change to meet them.** The hall, its height, its structure, the rooms,
the yards and the kind of power are all results. Nothing we happen to have drawn today is a limit.

- **No load is too big for a hall.** Never write a MW limit, and never answer "it doesn't fit" with "make the load
  smaller" or "split it into small halls". Several halls are one more option to price, not a way round a layout that
  can't grow.
- **We have three dimensions.** Runs may be stacked, ceilings removed, roofs raised. Height is a result: what hangs below
  the roof, added up.
- **One platform, from 10 MW to 500 MW and more.** Not a small one and a big one. The same engines and the same blocks; what
  changes is how many blocks, how big each is, and how they stand.
- **Racks get denser.** 40 kW today, about 227 kW next, 600 kW and more after that. The hall itself hardly grows: 10 MW at
  40 kW a rack and 56 MW at 227 kW take the same 61 x 131 ft by our own rules. What grows is the power and the cooling
  around it.
- **Power is changing to 800 VDC.** First converted at the racks, in a building that is still AC, and then for the whole
  building, from medium voltage at its edge. That takes away most of the UPS room and the low-voltage busway. Both kinds
  have to work, as a choice. Sources: NVIDIA's technical blog on 800 VDC; SemiAnalysis, "Inside the 800VDC revolution".
- **Big halls are steel buildings.** Long spans, or columns between the rows. The roof's span and depth, and the columns,
  come from a structure engine. Today "trusses" are only a number, `clear_height_m`, and nothing checks the span.

## The two projects

- **`projects/campus_74mw` is the one we build on.** Its Master Plan asks for 74 MW of compute: two buildings, each in two
  phases, the second a duplicate of the first: 10 + 10 MW, then 27 + 27 MW. Its size is that of RACC, the research
  computing campus at Texas A&M's RELLIS. Only phase 1 is drawn, and the page says so as a failure.
- **`projects/sample_10mw` is the old one.** It stays as it is until the new one has taken over.

**Who decides what.** The Master Plan gives MW for each phase, the hours of fuel and the side the utility comes from, never
a rack. White space picks the rack. Every other number is a discipline's.

**How the new building lies.** North is up. From west to east: fire road, electrical yard, electrical room, UPS room, a strip where the busways
turn (the "power way"), racks, mechanical room, mechanical yard. Every strip runs the length of the hall, and the building grows
north, a phase at a time. The offices, the lobby and the high bay are at the south end. Nothing but the offices has a false ceiling.

## What is wrong today

In the new project, with the racks it has (132 kW):

| IT load | What happens |
| --- | --- |
| 2, 3, 6 and 8 to 20 MW | Everything drawn works. |
| 1 MW | A door is 2 in too near a wall. |
| 4 and 5 MW | The cooling units don't fit beside the north door, so they aren't drawn. |
| 22 MW and up | The busway isn't drawn. A hall this big is to be made of repeated segments (step 2 below). |
| 15 minutes of batteries at 10 MW | The battery rows leave no place for the busways, so they aren't drawn. |
| Racks of 227 kW from 13.5 MW | There is no room for the cooling units past the ends of the rows. |

In the old sample, at 40 kW a rack:

| IT load | What happens |
| --- | --- |
| 5 to 13 MW | Everything fits and is fed, and the rooms and yards follow. |
| 4 MW and below | The hall's two exits are too close together. |
| 14 MW and up | The warm water pipes hang 4 in too low to turn down through the false ceiling; 8 in at 20 MW. |
| 16 MW and up | The mechanical room outgrows the hall and squeezes the high bay. |
| 20 MW and up | The busway isn't drawn: 24 of them take 25 ft side by side, and there is 15'-8". |
| 30 minutes of batteries | Some busways run into each other. |

20 MW can be made to work by hand, which shows what the platform should find for itself: a UPS room of three rows, 43 x
103 ft, in place of two, 29 x 150 ft (set `ups_battery_most_width_m` to 110 ft), and either no false ceiling or 17 ft clear.
Then all 94 busways are drawn and one pair overlaps by 1 1/8 in. Lowering the ceiling to 11 ft doesn't work: the racks' own
pipes need the room. At 22 MW the same changes are not enough.

**Why it isn't found.** A room sizes itself for its own equipment and then stops. The busway says it has no room, and
nobody is listening. And all the power leaves one corner room, so the runs pile up as the load grows, whatever the room
is like.

## The work, in order

1. **Done: the new project**, its Master Plan, and nothing left out without a failure.
2. **Repeated segments and phases.** A 27 MW phase is two segments of 13.5 MW. A duplicate is worked out once. What a phase has
   built stays where it is when the next one is drawn, and a later phase may have its own racks.
3. **A substation pad, then more than one building** on a site.
4. **Rooms that negotiate** (below), with "give me a list of layouts that work".
5. The structure engine, and the kind of power as a choice.

Agents are learned on the way, one with each step: one that sees the whole design (done), one that turns a brief into a
Master Plan, one that compares options and is itself tested over many runs, one that proposes a layout.

### Rooms that negotiate

Every engine can say what it **needs**, what it **asks** of another (who, which way, how much), and what it can **offer**
(the UPS room: two rows, three or four, and its size for each). One coordinator handles them; rooms never answer each
other directly.

1. Run all the engines, and collect every failure with its asks. Something not drawn for want of room is a failure.
2. Try each ask on a copy of the design.
3. Run **everything** again on the copy, not only what changed.
4. Compare: fewest MW of racks without power or cooling first, then fewest failures, then cost and time (`cost.py`).
5. Keep the best, and repeat.

It can't run for ever: a change is kept only when it makes the design better, nothing is tried twice, there is a most
number of tries, and when it is stuck it gives the best design it found and says what is in the way. The same project
always gives the same answer. `fitting.py` is the seed of this: it has one such ask, `NoRoom.short` in `engines/wiring.py`.

- **Changes freely:** sizes of rooms and yards, numbers of rows, routes, layers, height and ceiling.
- **Proposes, and a person approves:** moving a room or a yard to another side, splitting a hall, a different kind of power.
- **Never changes:** the load, safety clearances, code rules, and anything a person fixed. A slider is only a try; a value is
  fixed once it is saved.

*Done when* it finds a working 20 MW by itself, with no false ceiling or more height and a third UPS row, and says what it did.

### Power beside the racks it feeds

Blocks of power along both sides of the hall, each next to the rows it feeds, in place of one corner room. A longer hall
gets more blocks, and no place has to hold all the runs. Busway may lie in as many layers as it needs.

**A real example.** An aerial photo of a built data center shows this layout. Along the left wall one block repeats about a
dozen times, each square to the building: what look like a generator with its tall stack at the road, then a transformer,
then an enclosure against the wall, feeding straight through it. A road runs along the outside, so a truck reaches every one. Along
the right wall stands a row of enclosures with pipes into the building, and beside it a long steel deck with fan units on
top and equipment and stairs below. The offices are at the front, and the building could be made longer at the back by adding
more blocks. (What each box is, we judged from the photo.)

So a block is a set of units in line, from the road to the wall, and its run indoors is short. The blocks also have to be
apart enough to open their doors and for one to be taken away.

**The layout to aim for.** From one side to the other: road, line of power blocks, UPS and batteries, racks, cooling on its
deck with water tanks below, road. Each strip runs the length of the hall, so more load makes all of them longer together. The roads are
on the outside of both lines, so trucks reach every unit and never pass between it and the building.

**The UPS and battery strip is behind a fire wall, not in with the racks.** Lithium batteries are usually held to 600 kWh in
one fire area and 3 ft between groups of 50 kWh, unless fire tests and the local authority allow more (NFPA 855, as Vertiv's
white paper sums it up). 10 MW for 5 minutes is 833 kWh already. So the strip is cut into fire areas as it gets longer, which goes
well with blocks. TBD: a fire protection engineer. With 800 VDC some of the batteries may move to the racks.

**The wall does not run out.** An earlier version of this page said that 500 MW needs about 5,400 ft of wall. That was wrong: it stood
every generator in one line beside the building. They may stand several deep in the yard, and only what they send has to get through the wall. By
the spacing we use, 16 duct banks take about 59 ft of it, and 32 busways 34 ft in one layer or 17 ft in two. What does run out is the way for the
busways between the electrical room and the racks when all of it is in one piece. That is why a long hall is made of segments, each with its own.

**Equipment and pipes may use the height too**, each as a choice of the project, with what it costs:

- **A steel deck outside**, with coolers on top and pumps, tanks or switchgear below: about half the ground for the same
  cooling. It needs stairs, railings, room for air to get in and out, a way to lift a unit off, and the structure engine.
- **Insulated pipes above ground outside**, on supports. Cheaper to lay, and to inspect and repair, than buried ones. They
  need protection from freezing and from trucks, and a bridge or a dive under each road they cross. Today every pipe
  outside is buried.
- **A raised floor of steel grating** in the mechanical room, on supports strong enough for people and equipment. Pipes and
  power run below it, with a cable ladder coming up beside each pump, and a panel lifts out to get at them. We don't have one; a room should be able to ask for it, with a
  height. Power and water both below it have to be kept apart: a leak collects at the bottom, so the power goes higher, and
  there are drains and leak detection. To settle with the electrical engineer.
- **Pumps anywhere in the mechanical room**, in rows across it with aisles between, not only along a wall. A photo of a big
  pumping hall has about a dozen identical lines side by side: pump, strainer and plate heat exchanger, one line for each.
  A bigger load gets more lines. Only people need the aisles, since grating is no good for pallet jacks or robots: the crane does the carrying.
- **A bridge crane** in the mechanical room and the high bay, as a choice. It reaches the place where a truck backs in, so a pump
  goes from the truck to its place without touching the floor. It adds to the height (the hook, the load under it and what it
  passes over) and its rails load the columns, so the structure engine needs it. Pipes and busway stay out of its way.
- **High ceilings wherever there is equipment.** Only offices, restrooms and the like have low ones.
- **Small pumps carried by their pipes**, in line, with the pipe held on both sides of them. Big ones still stand on the
  floor. Which size is which comes from the maker: TBD.

*Done when* one hall is fed and cooled at 10, 20, 56, 200 and 500 MW, at 40, 227 and 600 kW a rack where that makes sense.

### A structure engine

Its span, its columns (which racks, aisles and runs then keep clear of), the depth of its steel, and what hangs from it.
Height becomes the sum of the layers and the steel. Numbers from a structural engineer; the stand-in's say TBD.

### The kind of power as a choice

480 VAC, 800 VDC at the racks, or 800 VDC for the building, as different kinds of block. Each with its own equipment,
losses, space, prices and delivery times.

### What an agent is for

Code tries what can be listed: sizes, rows, layers. An AI agent comes in where no known ask works: move the room, turn the
high bay, notice that two centers don't line up. Its ideas go through the same loop and the same checks, so it can't talk
its way past a failure. It never writes a formula or an engineering number. Agents run on your own PC only, never in the public studio.

## Before the studio goes live with this

- ~~Nothing is left out of the drawing without a failed check at the top of the page that says so.~~ Done.
- A test moves every slider from end to end, and the racks have power and cooling at every stop, or the page says why not.
- A slider change takes about a second. 58% of the time goes to one search in `engines/pump_room.py`, `move_row()`.
- What fails keeps its own color and gets an outline. Red is for fire pipes.
- The README's pictures and words match what it does.

## Kept for later

- **When a block fails, the spare can't take its load:** nothing joins the blocks. To choose, with the electrical engineer: a tie at 480 V, one at
  medium voltage, or racks fed from two blocks.
- **Gas generators** as a choice. They need a gas line in place of a tank, and take minutes to start, so the batteries get bigger. The engine knows only
  diesel tanks so far.
- **What the generators' and tanks' numbers still need:** the ones marked TBD in `catalog/equipment/generators.yaml`, and the tank's own shape, which a tank
  maker decides. Whether the fire marshal wants the road wider than 20 ft, or hydrants.
- A slider in the studio for the phase to look at, and one for what the Master Plan says.

- **Saved options:** name an idea, keep only what differs, and compare them all: cost, $/MW, months, areas, lengths, bends and
  failed checks. First: 22 racks a row (an 8% smaller building, if the white space engineer allows more than 20), the
  electrical yard moved west of the building, and the chillers turned to face it.
- **Pumps:** the catalog starts at 1,500 gpm, and the chilled water loops need about 260 and 515, so 6 of the 9 are too big.
- A 4 ft sidewalk round the building, except at the truck pad; which side the utility comes from, as a project's setting; fan
  coils; the electrical room's switchboards; a data hall rounded up to 6 in; building sides at an angle when the architect asks.
- Mechanical prices look low: 11% of the cost before the additions, where published splits say 22 to 33%.
