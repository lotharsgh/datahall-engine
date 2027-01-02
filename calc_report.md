# Data hall calculation report

Generated 2027-01-02 by graph_engine.py.

## Inputs

| Name | Value | Internal value | Assumption | Category | Source |
| --- | --- | --- | --- | --- | --- |
| `g_accel` | 32.185 ft/s² | 9.81 m/s² |  | constant | Gravity, standard |
| `layout_tolerance_m` | 0" | 0.001 m | rounding allowed when rooms and walls are compared | constant | project choice |
| `newtons_per_kilonewton` | 1,000 N/kN | 1,000 N/kN | named, so no bare 1000 hides a unit conversion inside a formula | constant | SI definition |
| `pi` | 3.142 | 3.142 | for bend arcs | constant | mathematics |
| `bend_diameters` | 6 bar diameters | 6 bar diameters | inside diameter of a bend, as a multiple of the bar diameter (corners of footing bars) | criterion | TBD: structural engineer, per the governing concrete code (6 is typical for #3 to #8) |
| `ceiling_space_m` | 4'-0" | 1.219 m | least from the data hall's false ceiling to the trusses, for busway, pipes, air, lights and sprinklers | criterion | project requirement |
| `clear_height_m` | 16'-0" | 4.877 m | finished floor to the underside of the trusses, unless a room has its own height | criterion | TBD: architect |
| `cold_aisle_m` | 4'-0" | 1.219 m | between the fronts of two rows; for server lifts and carts | criterion | NVIDIA DGX SuperPOD Data Center Design guide: 36 in at least, 48 in recommended |
| `corner_detail` | 1 | 1 | how footing bars meet at the corners: 1 = L clamp (outer bars stop at cover, one L bar laps both, inner bars turn and lap the outer bars); 2 = overlap clamp (the x-side outer bar turns and laps the y-side outer bar, which stops at cover; inner bars turn and lap the outer bars); 3 = U clamp (all bars run to cover, two U bars lap each side's bars) | criterion | TBD: structural engineer |
| `corner_lap_diameters` | 50 bar diameters | 50 bar diameters | lap of corner bars and turned bar ends onto the outer bars, as a multiple of the bar diameter | criterion | TBD: structural engineer |
| `corner_tie_levels` | 2 | 2 | straight cross bars only: 1 = at the bottom bars; 2 = at the bottom and the top bars | criterion | TBD: structural engineer |
| `corner_tie_min_clear_m` | 1 1/2" | 0.038 m | least distance from the inner face of the corner square to the first tie beyond it, on either side | criterion | TBD: structural engineer |
| `corner_tie_on_top_flag` | 1 | 1 | straight cross bars only: 1 = resting on top of the main bars; 0 = under them | criterion | TBD: structural engineer |
| `corner_tie_type` | 1 | 1 | 1 = closed loop round the outside of all the footing bars (a stirrup, both ends hooked 135 degrees at one corner); 2 = straight cross bars tied to the main bars; 3 = two-piece: an open U stirrup round the bottom and sides, closed by a cap tie across the top (for cages where a closed loop can't be threaded on). A closed or two-piece tie is wired to the two bottom bars and the top bar: three points in its plane hold it, so its top corners need no bars | criterion | TBD: structural engineer |
| `corner_ties_x_count` | 5 ties | 5 ties | ties on the x sides at each corner, some inside the corner square and the rest beyond it | criterion | TBD: structural engineer |
| `corner_ties_x_spacing_m` | 11" | 0.279 m | tie spacing on the x sides | criterion | TBD: structural engineer |
| `corner_ties_x_start_m` | 4" | 0.102 m | first tie on the x sides, from the outer edge of the footing | criterion | TBD: structural engineer |
| `corner_ties_y_count` | 3 ties | 3 ties | ties on the y sides at each corner; used only when corner_ties_y_mirror_flag = 0 | criterion | TBD: structural engineer |
| `corner_ties_y_mirror_flag` | 1 | 1 | 1 = the y sides mirror the x-side ties beyond the corner square; 0 = the y sides use their own start, spacing and count (for example where lateral loads differ) | criterion | TBD: structural engineer |
| `corner_ties_y_spacing_m` | 10" | 0.254 m | tie spacing on the y sides; used only when corner_ties_y_mirror_flag = 0 | criterion | TBD: structural engineer |
| `corner_ties_y_start_m` | 2'-2" | 0.66 m | first tie on the y sides, from the outer edge of the footing; used only when corner_ties_y_mirror_flag = 0 | criterion | TBD: structural engineer |
| `crate_allowance_m` | 1'-0" | 0.305 m | packing round a delivered rack, added to its width, depth and height (estimated) | criterion | TBD: rack vendor |
| `cross_aisle_m` | 6'-0" | 1.829 m | between two blocks of rows, for people and for moving a rack | criterion | TBD: architect |
| `default_door_height_m` | 7'-0" | 2.134 m | clear opening the studio offers for a new door | criterion | TBD: architect |
| `default_door_width_m` | 3'-0" | 0.914 m | clear opening the studio offers for a new door | criterion | TBD: architect |
| `default_window_sill_m` | 3'-0" | 0.914 m | floor to the bottom of a window, unless the window has its own | criterion | TBD: architect |
| `door_end_clearance_m` | 12'-0" | 3.658 m | past the ends nearer the door, to bring racks in and turn them | criterion | project requirement: 10 to 12 ft |
| `door_side_margin_m` | 8" | 0.203 m | least distance from a door's clear opening to a side wall: the trim, a strip of finished wall, and room for the handle to clear the opening | criterion | TBD: architect |
| `double_door_over_m` | 4'-0" | 1.219 m | a door with a wider clear opening is a double door | criterion | TBD: architect |
| `end_clearance_m` | 10'-0" | 3.048 m | past the far ends of the rows, where the cooling units for the racks' liquid stand | criterion | project requirement: 10 to 12 ft |
| `exterior_wall_m` | 4" | 0.102 m | default exterior wall, finished inside face to the slab edge; the finished wall is flush with the slab | criterion | TBD: architect |
| `finished_ceiling_m` | 9'-0" | 2.743 m | false ceiling in the offices and the other finished rooms | criterion | TBD: architect |
| `footing_bar_layer_min_clear_m` | 1" | 0.025 m | least clear space between the footing's bottom and top layers of steel, so concrete flows between them | criterion | TBD: structural engineer, per the governing concrete code (1 in is the usual least clear spacing between layers) |
| `footing_bars_bottom` | 2 bars | 2 bars | continuous bars near the bottom, spread across the footing width | criterion | TBD: structural engineer |
| `footing_bars_top` | 1 bars | 1 bars | continuous bar near the top; also what wall anchor bolts hook under | criterion | TBD: structural engineer |
| `footing_bottom_bar_dia_m` | 5/8" | 0.016 m | #5 bar | criterion | TBD: structural engineer; #5 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `footing_bottom_bar_weight_kg_per_m` | 1.043 lb/ft | 1.552 kg/m | #5 bar | criterion | TBD: structural engineer; #5 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `footing_bottom_cover_m` | 3" | 0.076 m | cover to the bottom bars, concrete cast against earth; may be less if cast on rigid insulation | criterion | TBD: structural engineer |
| `footing_depth_m` | 2'-6" | 0.762 m | top of slab to bottom of footing; top of slab at finished grade | criterion | TBD: structural engineer |
| `footing_side_cover_m` | 3" | 0.076 m | cover from the footing's sides, cast against earth; may be less if cast against rigid insulation | criterion | TBD: structural engineer |
| `footing_top_bar_depth_m` | 6" | 0.152 m | from the footing's top surface (the top of the slab) down to the top bar's center | criterion | TBD: structural engineer |
| `footing_top_bar_dia_m` | 5/8" | 0.016 m | #5 bar | criterion | TBD: structural engineer; #5 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `footing_top_bar_offset_m` | 6" | 0.152 m | from the outer edge of the slab and footing in to the top bar's center; set by the anchor bolt line in the wall section, so the J-bolts hook under it | criterion | TBD: wall section and anchor bolt layout |
| `footing_top_bar_weight_kg_per_m` | 1.043 lb/ft | 1.552 kg/m | #5 bar | criterion | TBD: structural engineer; #5 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `footing_width_m` | 2'-0" | 0.61 m | width of the thickened edge, measured in from the slab edge | criterion | TBD: structural engineer |
| `frost_depth_m` | 2'-0" | 0.61 m | typical for the area | criterion | TBD: local building department |
| `hall_ceiling_m` | 12'-0" | 3.658 m | finished floor to the data hall's false ceiling; pipes and conduits run above it | criterion | TBD: architect |
| `high_bay_least_m` | 29'-0" | 8.839 m | least depth of a high bay, to unload a truck and turn what comes off it | criterion | TBD: architect |
| `hot_aisle_m` | 6'-0" | 1.829 m | between the backs of two rows, where the pipes to the racks hang | criterion | Schneider Electric Reference Design 111, for GB300 NVL72 racks |
| `lap_diameters` | 40 bar diameters | 40 bar diameters | lap splice length as a multiple of the bar diameter (default 40) | criterion | TBD: structural engineer, per the governing concrete code |
| `liquid_cooled_share` | 0.7 | 0.7 | stand-in; part of the rack's heat that liquid carries away, 0 to 1; the rest goes to the air | criterion | TBD: rack vendor, when the hardware is chosen |
| `max_bar_spacing_m` | 1'-6" | 0.457 m | largest spacing allowed | criterion | TBD: structural engineer, per the governing concrete code |
| `max_racks_per_row` | 20 racks | 20 racks |  | criterion | TBD: OCP Open Data Center Spec |
| `partition_wall_m` | 6" | 0.152 m | default wall between rooms, finished face to finished face | criterion | TBD: architect |
| `passage_ceiling_m` | 10'-0" | 3.048 m | false ceiling where equipment comes through; above the 9 ft doors | criterion | TBD: architect |
| `pue` | 1.3 | 1.3 | design PUE | criterion | TBD: OCP Open Data Center Spec |
| `rack_depth_m` | 3'-11 1/4" | 1.2 m |  | criterion | TBD: OCP Open Data Center Spec |
| `rack_gap_m` | 0" | 0 m | bayed racks bolt side to side, so no gap | criterion | TBD: rack vendor |
| `rack_height_m` | 7'-2 5/8" | 2.2 m |  | criterion | TBD: OCP Open Data Center Spec |
| `rack_weight_kg` | 2,645.547 lb | 1,200 kg | loaded rack weight | criterion | TBD: OCP Open Data Center Spec |
| `rack_width_m` | 1'-11 5/8" | 0.6 m |  | criterion | TBD: OCP Open Data Center Spec |
| `rebar_stock_length_m` | 20'-0" | 6.096 m | stock bar length | criterion | TBD: rebar supplier |
| `row_blocks` | 1 pieces | 1 pieces | blocks of rows side by side, with a cross aisle between them | criterion | TBD: architect with owner |
| `row_walk_most_m` | 50'-0" | 15.24 m | farthest anyone in a row should be from its nearer end | criterion | TBD: architect, per the building code |
| `side_clearance_m` | 6'-0" | 1.829 m | behind the first row and the last, which back onto the side walls: as wide as a hot aisle | criterion | as hot_aisle_m |
| `size_step_m` | 6" | 0.152 m | rooms and yards that size themselves are rounded up to a multiple of this | criterion | project requirement |
| `slab_bar_dia_m` | 1/2" | 0.013 m | #4 bar | criterion | TBD: structural engineer; #4 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `slab_bar_spacing_m` | 1'-0" | 0.305 m | target spacing each way | criterion | TBD: structural engineer |
| `slab_bar_weight_kg_per_m` | 0.668 lb/ft | 0.994 kg/m | #4 bar | criterion | TBD: structural engineer; #4 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `slab_capacity_kpa` | 250.625 psf | 12 kPa | slab rated live load (illustrative) | criterion | TBD: structural engineer |
| `slab_cover_m` | 2" | 0.051 m | concrete cover to the slab bars, from the top surface and the slab edges | criterion | TBD: structural engineer |
| `slab_fixed_flag` | 0 | 0 | 0 = the slab grows and shrinks to fit the rooms; 1 = the slab is slab_fixed_length_m x slab_fixed_width_m | criterion | TBD: architect |
| `slab_fixed_length_m` | 110'-0" | 33.528 m | used only when slab_fixed_flag = 1 | criterion | TBD: architect |
| `slab_fixed_width_m` | 120'-0" | 36.576 m | used only when slab_fixed_flag = 1 | criterion | TBD: architect |
| `slab_thickness_m` | 8" | 0.203 m | structural slab thickness (illustrative) | criterion | TBD: structural engineer |
| `slab_tie_fraction` | 0.5 | 0.5 | share of slab bar crossings tied (every other crossing) | criterion | TBD: specification or contractor |
| `tie_bar_dia_m` | 3/8" | 0.01 m | #3 bar | criterion | TBD: structural engineer; #3 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `tie_bar_weight_kg_per_m` | 0.376 lb/ft | 0.56 kg/m | #3 bar | criterion | TBD: structural engineer; #3 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `tie_bend_diameters` | 4 bar diameters | 4 bar diameters | inside diameter of tie and stirrup bends and hooks, as a multiple of the tie bar diameter | criterion | TBD: structural engineer, per the governing concrete code (4 is typical for #3 to #5 ties) |
| `tie_hook_diameters` | 6 bar diameters | 6 bar diameters | straight extension past the bend of a tie hook (90 or 135 degrees), as a multiple of the tie bar diameter | criterion | TBD: structural engineer, per the governing concrete code (6 is typical for #3 to #5 ties) |
| `tie_hook_min_m` | 3" | 0.076 m | least straight extension of a 135 degree tie hook | criterion | TBD: structural engineer, per the governing concrete code |
| `window_side_margin_m` | 1'-6" | 0.457 m | least distance from a window to a side wall | criterion | TBD: architect |
| `battery_run_time` | 5 | 5 | minutes the batteries carry the whole load, while the generators start and take over | requirement | TBD: owner with electrical engineer |
| `density_kw` | 40 kW/rack | 40 kW/rack | stand-in rack | requirement | TBD: owner, when the hardware is chosen |
| `hall_space` | 1 | 1 | floor for so many times today's racks; the rest stays empty until they come | requirement | project requirement |
| `it_load_kw` | 10,000 kW | 10,000 kW |  | requirement | project requirement |

## Calculations

### 1. `racks` = 250 racks

- **Formula:** `ceil(it_load_kw / density_kw)`
- **Inputs:** `it_load_kw` = 10,000 kW, `density_kw` = 40 kW/rack

### 2. `racks_per_row` = 20 racks

- **Formula:** `min(max_racks_per_row, racks)`
- **Inputs:** `max_racks_per_row` = 20 racks, `racks` = 250 racks
- **Assumption:** in one block

### 3. `row_length_m` = 39'-4 1/2" (12 m)

- **Formula:** `racks_per_row * rack_width_m + (racks_per_row - 1) * rack_gap_m`
- **Inputs:** `racks_per_row` = 20 racks, `rack_width_m` = 1'-11 5/8" (0.6 m), `rack_gap_m` = 0" (0 m)
- **Assumption:** gaps only between racks, none at the row ends

### 4. `hall_length_m` = 61'-4 1/2" (18.706 m)

- **Formula:** `row_blocks * row_length_m + (row_blocks - 1) * cross_aisle_m + end_clearance_m + door_end_clearance_m`
- **Inputs:** `row_blocks` = 1 pieces, `row_length_m` = 39'-4 1/2" (12 m), `cross_aisle_m` = 6'-0" (1.829 m), `end_clearance_m` = 10'-0" (3.048 m), `door_end_clearance_m` = 12'-0" (3.658 m)
- **Assumption:** what the racks need along the rows, end clearances included

### 5. `slab_length_m` = 124'-6 1/2" (37.959 m)

- **Formula:** `slab_fixed_flag * slab_fixed_length_m + (1 - slab_fixed_flag) * rooms_length_m`
- **Inputs:** `slab_fixed_flag` = 0, `slab_fixed_length_m` = 110'-0" (33.528 m), `rooms_length_m` = 124'-6 1/2" (37.959 m)
- **Assumption:** final concrete size along the rows; what the rooms and exterior walls need, unless the slab is fixed

### 6. `rack_places` = 250 racks

- **Formula:** `ceil(racks * hall_space)`
- **Inputs:** `racks` = 250 racks, `hall_space` = 1
- **Assumption:** what the hall has floor for, today's racks included

### 7. `rows` = 13

- **Formula:** `ceil(rack_places / (racks_per_row * row_blocks))`
- **Inputs:** `rack_places` = 250 racks, `racks_per_row` = 20 racks, `row_blocks` = 1 pieces
- **Assumption:** across all the blocks

### 8. `row_pairs` = 7

- **Formula:** `ceil(rows / 2)`
- **Inputs:** `rows` = 13

### 9. `hall_width_m` = 131'-1 3/8" (39.965 m)

- **Formula:** `row_pairs * (2 * rack_depth_m + cold_aisle_m) + (row_pairs - 1) * hot_aisle_m + 2 * side_clearance_m`
- **Inputs:** `row_pairs` = 7, `rack_depth_m` = 3'-11 1/4" (1.2 m), `cold_aisle_m` = 4'-0" (1.219 m), `hot_aisle_m` = 6'-0" (1.829 m), `side_clearance_m` = 6'-0" (1.829 m)
- **Assumption:** what the racks need across the rows, side clearances included

### 10. `slab_width_m` = 161'-11 3/8" (49.363 m)

- **Formula:** `slab_fixed_flag * slab_fixed_width_m + (1 - slab_fixed_flag) * rooms_width_m`
- **Inputs:** `slab_fixed_flag` = 0, `slab_fixed_width_m` = 120'-0" (36.576 m), `rooms_width_m` = 161'-11 3/8" (49.363 m)
- **Assumption:** final concrete size across the rows; what the rooms and exterior walls need, unless the slab is fixed

### 11. `facility_kw` = 13,000 kW

- **Formula:** `it_load_kw * pue`
- **Inputs:** `it_load_kw` = 10,000 kW, `pue` = 1.3

### 12. `hall_area_m2` = 8,046.729 ft² (747.566 m²)

- **Formula:** `hall_length_m * hall_width_m`
- **Inputs:** `hall_length_m` = 61'-4 1/2" (18.706 m), `hall_width_m` = 131'-1 3/8" (39.965 m)
- **Assumption:** the floor the rack layout needs

### 13. `floor_load_kpa` = 82.221 psf (3.937 kPa)

- **Formula:** `racks * rack_weight_kg * g_accel / newtons_per_kilonewton / hall_area_m2`
- **Inputs:** `racks` = 250 racks, `rack_weight_kg` = 2,645.547 lb (1,200 kg), `g_accel` = 32.185 ft/s² (9.81 m/s²), `newtons_per_kilonewton` = 1,000 N/kN, `hall_area_m2` = 8,046.729 ft² (747.566 m²)
- **Assumption:** weight spread evenly over the hall floor

### 14. `slab_bars_x` = 163 bars

- **Formula:** `ceil((slab_width_m - 2 * slab_cover_m) / slab_bar_spacing_m) + 1`
- **Inputs:** `slab_width_m` = 161'-11 3/8" (49.363 m), `slab_cover_m` = 2" (0.051 m), `slab_bar_spacing_m` = 1'-0" (0.305 m)
- **Assumption:** bars running along the slab, spread across its width; rounding up keeps spacing at or under the target

### 15. `slab_bars_y` = 126 bars

- **Formula:** `ceil((slab_length_m - 2 * slab_cover_m) / slab_bar_spacing_m) + 1`
- **Inputs:** `slab_length_m` = 124'-6 1/2" (37.959 m), `slab_cover_m` = 2" (0.051 m), `slab_bar_spacing_m` = 1'-0" (0.305 m)
- **Assumption:** bars running across the slab, spread along its length

### 16. `slab_bar_pitch_x_m` = 1'-0" (0.304 m)

- **Formula:** `(slab_width_m - 2 * slab_cover_m) / (slab_bars_x - 1)`
- **Inputs:** `slab_width_m` = 161'-11 3/8" (49.363 m), `slab_cover_m` = 2" (0.051 m), `slab_bars_x` = 163 bars
- **Assumption:** actual spacing of the bars that run along the slab

### 17. `slab_bar_pitch_y_m` = 11 7/8" (0.303 m)

- **Formula:** `(slab_length_m - 2 * slab_cover_m) / (slab_bars_y - 1)`
- **Inputs:** `slab_length_m` = 124'-6 1/2" (37.959 m), `slab_cover_m` = 2" (0.051 m), `slab_bars_y` = 126 bars
- **Assumption:** actual spacing of the bars that run across the slab

### 18. `slab_bar_depth_m` = 4" (0.102 m)

- **Formula:** `slab_thickness_m / 2`
- **Inputs:** `slab_thickness_m` = 8" (0.203 m)
- **Assumption:** one mat at mid-depth, below the top of the slab: the line where its two layers meet, the upper bars (along x) resting on the lower ones (along y)

### 19. `slab_rebar_length_m` = 40609'-0 1/2" (12,377.635 m)

- **Formula:** `slab_bars_x * (slab_length_m - 2 * slab_cover_m) + slab_bars_y * (slab_width_m - 2 * slab_cover_m)`
- **Inputs:** `slab_bars_x` = 163 bars, `slab_length_m` = 124'-6 1/2" (37.959 m), `slab_cover_m` = 2" (0.051 m), `slab_bars_y` = 126 bars, `slab_width_m` = 161'-11 3/8" (49.363 m)
- **Assumption:** straight bars, no laps or hooks

### 20. `footing_concrete_m3` = 76.725 yd³ (58.661 m³)

- **Formula:** `(slab_length_m * slab_width_m - (slab_length_m - 2 * footing_width_m) * (slab_width_m - 2 * footing_width_m)) * (footing_depth_m - slab_thickness_m)`
- **Inputs:** `slab_length_m` = 124'-6 1/2" (37.959 m), `slab_width_m` = 161'-11 3/8" (49.363 m), `footing_width_m` = 2'-0" (0.61 m), `footing_depth_m` = 2'-6" (0.762 m), `slab_thickness_m` = 8" (0.203 m)
- **Assumption:** the ring below the slab only; the slab itself is counted separately

### 21. `footing_rebar_length_m` = 1694'-11 1/8" (516.614 m)

- **Formula:** `(footing_bars_bottom + footing_bars_top) * 2 * (slab_length_m + slab_width_m - 2 * footing_width_m)`
- **Inputs:** `footing_bars_bottom` = 2 bars, `footing_bars_top` = 1 bars, `slab_length_m` = 124'-6 1/2" (37.959 m), `slab_width_m` = 161'-11 3/8" (49.363 m), `footing_width_m` = 2'-0" (0.61 m)
- **Assumption:** bars on the footing centerline, no laps or hooks

### 22. `slab_lap_m` = 1'-8" (0.508 m)

- **Formula:** `lap_diameters * slab_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `slab_bar_dia_m` = 1/2" (0.013 m)

### 23. `footing_bottom_lap_m` = 2'-1" (0.635 m)

- **Formula:** `lap_diameters * footing_bottom_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `footing_bottom_bar_dia_m` = 5/8" (0.016 m)

### 24. `footing_top_lap_m` = 2'-1" (0.635 m)

- **Formula:** `lap_diameters * footing_top_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `footing_top_bar_dia_m` = 5/8" (0.016 m)

### 25. `slab_piece_reach_m` = 18'-4" (5.588 m)

- **Formula:** `rebar_stock_length_m - slab_lap_m`
- **Inputs:** `rebar_stock_length_m` = 20'-0" (6.096 m), `slab_lap_m` = 1'-8" (0.508 m)
- **Assumption:** how far each added stock piece extends a bar, after its lap

### 26. `footing_bottom_piece_reach_m` = 17'-11" (5.461 m)

- **Formula:** `rebar_stock_length_m - footing_bottom_lap_m`
- **Inputs:** `rebar_stock_length_m` = 20'-0" (6.096 m), `footing_bottom_lap_m` = 2'-1" (0.635 m)

### 27. `footing_top_piece_reach_m` = 17'-11" (5.461 m)

- **Formula:** `rebar_stock_length_m - footing_top_lap_m`
- **Inputs:** `rebar_stock_length_m` = 20'-0" (6.096 m), `footing_top_lap_m` = 2'-1" (0.635 m)

### 28. `slab_bar_run_x_m` = 124'-2 1/2" (37.857 m)

- **Formula:** `slab_length_m - 2 * slab_cover_m`
- **Inputs:** `slab_length_m` = 124'-6 1/2" (37.959 m), `slab_cover_m` = 2" (0.051 m)
- **Assumption:** length of each bar running along the slab

### 29. `slab_bar_run_y_m` = 161'-7 3/8" (49.261 m)

- **Formula:** `slab_width_m - 2 * slab_cover_m`
- **Inputs:** `slab_width_m` = 161'-11 3/8" (49.363 m), `slab_cover_m` = 2" (0.051 m)
- **Assumption:** length of each bar running across the slab

### 30. `slab_pieces_x` = 1,222 pieces

- **Formula:** `ceil(slab_bars_x / 2) * max(1, ceil((slab_bar_run_x_m - slab_lap_m) / slab_piece_reach_m)) + (slab_bars_x - ceil(slab_bars_x / 2)) * max(1, ceil((slab_bar_run_x_m + slab_piece_reach_m / 2 - slab_lap_m) / slab_piece_reach_m))`
- **Inputs:** `slab_bars_x` = 163 bars, `slab_bar_run_x_m` = 124'-2 1/2" (37.857 m), `slab_lap_m` = 1'-8" (0.508 m), `slab_piece_reach_m` = 18'-4" (5.588 m)
- **Assumption:** every other bar starts half a piece earlier, so neighboring laps don't line up; its first piece is cut short

### 31. `slab_pieces_y` = 1,197 pieces

- **Formula:** `ceil(slab_bars_y / 2) * max(1, ceil((slab_bar_run_y_m - slab_lap_m) / slab_piece_reach_m)) + (slab_bars_y - ceil(slab_bars_y / 2)) * max(1, ceil((slab_bar_run_y_m + slab_piece_reach_m / 2 - slab_lap_m) / slab_piece_reach_m))`
- **Inputs:** `slab_bars_y` = 126 bars, `slab_bar_run_y_m` = 161'-7 3/8" (49.261 m), `slab_lap_m` = 1'-8" (0.508 m), `slab_piece_reach_m` = 18'-4" (5.588 m)
- **Assumption:** staggered the same way as slab_pieces_x

### 32. `slab_rebar_ordered_m` = 48380'-0" (14,746.224 m)

- **Formula:** `(slab_pieces_x + slab_pieces_y) * rebar_stock_length_m`
- **Inputs:** `slab_pieces_x` = 1,222 pieces, `slab_pieces_y` = 1,197 pieces, `rebar_stock_length_m` = 20'-0" (6.096 m)
- **Assumption:** whole stock pieces; offcuts from shortened pieces are not reused

### 33. `slab_ties` = 10,269 ties

- **Formula:** `ceil(slab_bars_x * slab_bars_y * slab_tie_fraction)`
- **Inputs:** `slab_bars_x` = 163 bars, `slab_bars_y` = 126 bars, `slab_tie_fraction` = 0.5

### 34. `footing_bottom_pieces` = 64 pieces

- **Formula:** `footing_bars_bottom * (2 * max(1, ceil((slab_length_m - footing_width_m - footing_bottom_lap_m) / footing_bottom_piece_reach_m)) + 2 * max(1, ceil((slab_width_m - footing_width_m - footing_bottom_lap_m) / footing_bottom_piece_reach_m)))`
- **Inputs:** `footing_bars_bottom` = 2 bars, `slab_length_m` = 124'-6 1/2" (37.959 m), `footing_width_m` = 2'-0" (0.61 m), `footing_bottom_lap_m` = 2'-1" (0.635 m), `footing_bottom_piece_reach_m` = 17'-11" (5.461 m), `slab_width_m` = 161'-11 3/8" (49.363 m)
- **Assumption:** bars on the footing centerline; each side's bar is lapped separately along its run, the corners being made by the corner detail

### 35. `footing_top_pieces` = 32 pieces

- **Formula:** `footing_bars_top * (2 * max(1, ceil((slab_length_m - footing_width_m - footing_top_lap_m) / footing_top_piece_reach_m)) + 2 * max(1, ceil((slab_width_m - footing_width_m - footing_top_lap_m) / footing_top_piece_reach_m)))`
- **Inputs:** `footing_bars_top` = 1 bars, `slab_length_m` = 124'-6 1/2" (37.959 m), `footing_width_m` = 2'-0" (0.61 m), `footing_top_lap_m` = 2'-1" (0.635 m), `footing_top_piece_reach_m` = 17'-11" (5.461 m), `slab_width_m` = 161'-11 3/8" (49.363 m)
- **Assumption:** as footing_bottom_pieces, for the top bars

### 36. `footing_bottom_corner_lap_m` = 2'-7 1/4" (0.794 m)

- **Formula:** `corner_lap_diameters * footing_bottom_bar_dia_m`
- **Inputs:** `corner_lap_diameters` = 50 bar diameters, `footing_bottom_bar_dia_m` = 5/8" (0.016 m)

### 37. `footing_top_corner_lap_m` = 2'-7 1/4" (0.794 m)

- **Formula:** `corner_lap_diameters * footing_top_bar_dia_m`
- **Inputs:** `corner_lap_diameters` = 50 bar diameters, `footing_top_bar_dia_m` = 5/8" (0.016 m)

### 38. `footing_bottom_corner_bars` = 4 bars

- **Formula:** `4 * ((corner_detail == 1) * (footing_bars_bottom >= 1) + (corner_detail == 3) * (2 * (footing_bars_bottom >= 2) + (footing_bars_bottom == 1)))`
- **Inputs:** `corner_detail` = 1, `footing_bars_bottom` = 2 bars
- **Assumption:** bars added at the four corners for the bottom layer: L clamp, one L bar; overlap clamp, none (the bars themselves turn); U clamp, two U bars, or an L bar for a single bar

### 39. `footing_top_corner_bars` = 4 bars

- **Formula:** `4 * ((corner_detail == 1) * (footing_bars_top >= 1) + (corner_detail == 3) * (2 * (footing_bars_top >= 2) + (footing_bars_top == 1)))`
- **Inputs:** `corner_detail` = 1, `footing_bars_top` = 1 bars
- **Assumption:** as footing_bottom_corner_bars, for the top layer

### 40. `footing_corner_bars` = 8 bars

- **Formula:** `footing_bottom_corner_bars + footing_top_corner_bars`
- **Inputs:** `footing_bottom_corner_bars` = 4 bars, `footing_top_corner_bars` = 4 bars

### 41. `footing_bottom_corner_bar_m` = 5'-2 1/2" (1.587 m)

- **Formula:** `2 * footing_bottom_corner_lap_m + (corner_detail == 3) * (footing_bars_bottom >= 2) * (footing_width_m - 2 * footing_side_cover_m)`
- **Inputs:** `footing_bottom_corner_lap_m` = 2'-7 1/4" (0.794 m), `corner_detail` = 1, `footing_bars_bottom` = 2 bars, `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m)
- **Assumption:** one added corner bar: an L bar's two legs, one corner lap each; a U bar's two legs plus its closed end across the footing between the side covers

### 42. `footing_top_corner_bar_m` = 5'-2 1/2" (1.587 m)

- **Formula:** `2 * footing_top_corner_lap_m + (corner_detail == 3) * (footing_bars_top >= 2) * (footing_width_m - 2 * footing_side_cover_m)`
- **Inputs:** `footing_top_corner_lap_m` = 2'-7 1/4" (0.794 m), `corner_detail` = 1, `footing_bars_top` = 1 bars, `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m)
- **Assumption:** as footing_bottom_corner_bar_m, for the top layer

### 43. `footing_bottom_turned_ends` = 8 bars

- **Formula:** `4 * ((corner_detail == 1) * 2 * max(0, footing_bars_bottom - 1) + (corner_detail == 2) * max(0, 2 * footing_bars_bottom - 1))`
- **Inputs:** `corner_detail` = 1, `footing_bars_bottom` = 2 bars
- **Assumption:** run ends turned round a corner to lap the other side's bars, a corner lap long: L clamp, each inner bar on both sides; overlap clamp, one outer bar plus each inner bar on both sides; U clamp, none

### 44. `footing_top_turned_ends` = 0 bars

- **Formula:** `4 * ((corner_detail == 1) * 2 * max(0, footing_bars_top - 1) + (corner_detail == 2) * max(0, 2 * footing_bars_top - 1))`
- **Inputs:** `corner_detail` = 1, `footing_bars_top` = 1 bars
- **Assumption:** as footing_bottom_turned_ends, for the top layer

### 45. `footing_bottom_corner_steel_m` = 41'-8" (12.7 m)

- **Formula:** `footing_bottom_corner_bars * footing_bottom_corner_bar_m + footing_bottom_turned_ends * footing_bottom_corner_lap_m`
- **Inputs:** `footing_bottom_corner_bars` = 4 bars, `footing_bottom_corner_bar_m` = 5'-2 1/2" (1.587 m), `footing_bottom_turned_ends` = 8 bars, `footing_bottom_corner_lap_m` = 2'-7 1/4" (0.794 m)
- **Assumption:** steel added at the corners for the bottom layer; straight runs are counted on the centerline elsewhere

### 46. `footing_top_corner_steel_m` = 20'-10" (6.35 m)

- **Formula:** `footing_top_corner_bars * footing_top_corner_bar_m + footing_top_turned_ends * footing_top_corner_lap_m`
- **Inputs:** `footing_top_corner_bars` = 4 bars, `footing_top_corner_bar_m` = 5'-2 1/2" (1.587 m), `footing_top_turned_ends` = 0 bars, `footing_top_corner_lap_m` = 2'-7 1/4" (0.794 m)
- **Assumption:** as footing_bottom_corner_steel_m, for the top layer

### 47. `footing_corner_steel_kg` = 65.188 lb (29.569 kg)

- **Formula:** `footing_bottom_corner_steel_m * footing_bottom_bar_weight_kg_per_m + footing_top_corner_steel_m * footing_top_bar_weight_kg_per_m`
- **Inputs:** `footing_bottom_corner_steel_m` = 41'-8" (12.7 m), `footing_bottom_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m), `footing_top_corner_steel_m` = 20'-10" (6.35 m), `footing_top_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m)

### 48. `corner_ties_x_inside` = 2 ties

- **Formula:** `min(corner_ties_x_count, max(0, ceil((footing_width_m - corner_ties_x_start_m) / corner_ties_x_spacing_m)))`
- **Inputs:** `corner_ties_x_count` = 5 ties, `footing_width_m` = 2'-0" (0.61 m), `corner_ties_x_start_m` = 4" (0.102 m), `corner_ties_x_spacing_m` = 11" (0.279 m)
- **Assumption:** x-side ties that fall inside the corner square (nearer the outer edge than the footing width)

### 49. `corner_ties_x_first_out_m` = 2'-2" (0.66 m)

- **Formula:** `corner_ties_x_start_m + corner_ties_x_inside * corner_ties_x_spacing_m`
- **Inputs:** `corner_ties_x_start_m` = 4" (0.102 m), `corner_ties_x_inside` = 2 ties, `corner_ties_x_spacing_m` = 11" (0.279 m)
- **Assumption:** from the outer edge to the first x-side tie beyond the corner square

### 50. `corner_ties_y_start_used_m` = 2'-2" (0.66 m)

- **Formula:** `corner_ties_y_mirror_flag * corner_ties_x_first_out_m + (1 - corner_ties_y_mirror_flag) * corner_ties_y_start_m`
- **Inputs:** `corner_ties_y_mirror_flag` = 1, `corner_ties_x_first_out_m` = 2'-2" (0.66 m), `corner_ties_y_start_m` = 2'-2" (0.66 m)
- **Assumption:** the y sides' first tie; mirrors the x sides' first tie past the corner square unless the y sides have their own

### 51. `corner_ties_y_spacing_used_m` = 11" (0.279 m)

- **Formula:** `corner_ties_y_mirror_flag * corner_ties_x_spacing_m + (1 - corner_ties_y_mirror_flag) * corner_ties_y_spacing_m`
- **Inputs:** `corner_ties_y_mirror_flag` = 1, `corner_ties_x_spacing_m` = 11" (0.279 m), `corner_ties_y_spacing_m` = 10" (0.254 m)

### 52. `corner_ties_y_count_used` = 3 ties

- **Formula:** `corner_ties_y_mirror_flag * (corner_ties_x_count - corner_ties_x_inside) + (1 - corner_ties_y_mirror_flag) * corner_ties_y_count`
- **Inputs:** `corner_ties_y_mirror_flag` = 1, `corner_ties_x_count` = 5 ties, `corner_ties_x_inside` = 2 ties, `corner_ties_y_count` = 3 ties

### 53. `footing_bottom_bar_first_m` = 3" (0.076 m)

- **Formula:** `(footing_bars_bottom >= 2) * footing_side_cover_m + (footing_bars_bottom == 1) * footing_width_m / 2`
- **Inputs:** `footing_bars_bottom` = 2 bars, `footing_side_cover_m` = 3" (0.076 m), `footing_width_m` = 2'-0" (0.61 m)
- **Assumption:** from the footing's outer edge to the first bottom bar's center; a single bar sits mid-width

### 54. `footing_bottom_bar_pitch_m` = 1'-6" (0.457 m)

- **Formula:** `(footing_width_m - 2 * footing_side_cover_m) / max(1, footing_bars_bottom - 1)`
- **Inputs:** `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m), `footing_bars_bottom` = 2 bars
- **Assumption:** bottom bars spread evenly between the side covers

### 55. `footing_top_bar_pitch_m` = 1'-3" (0.381 m)

- **Formula:** `(footing_width_m - footing_side_cover_m - footing_top_bar_offset_m) / max(1, footing_bars_top - 1)`
- **Inputs:** `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m), `footing_top_bar_offset_m` = 6" (0.152 m), `footing_bars_top` = 1 bars
- **Assumption:** top bars spread evenly from the anchor bolt line to the inner side cover

### 56. `footing_ties` = 32 ties

- **Formula:** `4 * (corner_ties_x_count + corner_ties_y_count_used)`
- **Inputs:** `corner_ties_x_count` = 5 ties, `corner_ties_y_count_used` = 3 ties
- **Assumption:** ties at the four corners only, for now

### 57. `tie_bend_radius_m` = 7/8" (0.024 m)

- **Formula:** `(tie_bend_diameters + 1) * tie_bar_dia_m / 2`
- **Inputs:** `tie_bend_diameters` = 4 bar diameters, `tie_bar_dia_m` = 3/8" (0.01 m)
- **Assumption:** radius of a tie bend to the bar's centerline

### 58. `tie_hook_135_ext_m` = 3" (0.076 m)

- **Formula:** `max(tie_hook_diameters * tie_bar_dia_m, tie_hook_min_m)`
- **Inputs:** `tie_hook_diameters` = 6 bar diameters, `tie_bar_dia_m` = 3/8" (0.01 m), `tie_hook_min_m` = 3" (0.076 m)
- **Assumption:** straight tail of a 135 degree hook, into the core

### 59. `tie_hook_90_ext_m` = 2 1/4" (0.057 m)

- **Formula:** `tie_hook_diameters * tie_bar_dia_m`
- **Inputs:** `tie_hook_diameters` = 6 bar diameters, `tie_bar_dia_m` = 3/8" (0.01 m)
- **Assumption:** straight tail of a 90 degree hook

### 60. `tie_hook_135_m` = 5 1/4" (0.132 m)

- **Formula:** `0.75 * pi * tie_bend_radius_m + tie_hook_135_ext_m`
- **Inputs:** `pi` = 3.142, `tie_bend_radius_m` = 7/8" (0.024 m), `tie_hook_135_ext_m` = 3" (0.076 m)
- **Assumption:** steel in one 135 degree hook past the corner it wraps; the bend on the centerline plus the tail

### 61. `tie_hook_90_m` = 3 3/4" (0.095 m)

- **Formula:** `0.5 * pi * tie_bend_radius_m + tie_hook_90_ext_m`
- **Inputs:** `pi` = 3.142, `tie_bend_radius_m` = 7/8" (0.024 m), `tie_hook_90_ext_m` = 2 1/4" (0.057 m)
- **Assumption:** steel in one 90 degree hook past the corner it wraps

### 62. `footing_tie_width_m` = 1'-7" (0.483 m)

- **Formula:** `footing_width_m - 2 * footing_side_cover_m + max(footing_bottom_bar_dia_m, footing_top_bar_dia_m) + tie_bar_dia_m`
- **Inputs:** `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m), `footing_bottom_bar_dia_m` = 5/8" (0.016 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m)
- **Assumption:** across a loop, U stirrup or cap tie on the tie's centerline, wrapped tight round the outside of the bars (bottom bars at the side covers)

### 63. `corner_tie_levels_used` = 1

- **Formula:** `1 + (corner_tie_levels == 2) * (footing_bars_top >= 2)`
- **Inputs:** `corner_tie_levels` = 2, `footing_bars_top` = 1 bars
- **Assumption:** straight cross bars at the top level only when there are two or more top bars to hold them; across a single top bar a straight tie would pivot on its wire tie and could stick up into the slab

### 64. `corner_tie_over_top_flag` = 1

- **Formula:** `(corner_tie_type == 1) + (corner_tie_type == 3) + (corner_tie_type == 2) * (corner_tie_levels_used == 2) * corner_tie_on_top_flag`
- **Inputs:** `corner_tie_type` = 1, `corner_tie_levels_used` = 1, `corner_tie_on_top_flag` = 1
- **Assumption:** 1 when a corner tie passes over the footing top bars: a loop, a cap tie, or straight ties on top of both levels; 0 otherwise

### 65. `footing_top_bar_depth_used_m` = 6" (0.152 m)

- **Formula:** `max(footing_top_bar_depth_m, slab_bar_depth_m + slab_bar_dia_m + 1.5 * footing_top_bar_dia_m + tie_bar_dia_m * corner_tie_over_top_flag)`
- **Inputs:** `footing_top_bar_depth_m` = 6" (0.152 m), `slab_bar_depth_m` = 4" (0.102 m), `slab_bar_dia_m` = 1/2" (0.013 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m), `corner_tie_over_top_flag` = 1
- **Assumption:** the set depth, or deeper when that is what it takes for the highest footing steel (the y-side top bars, a diameter over the x-side ones, or a tie over them) to sit under the slab mat, touching it as crossing bars do; any bar size then fits without footing steel running through the mat

### 66. `footing_tie_height_m` = 1'-10 5/8" (0.575 m)

- **Formula:** `footing_depth_m - footing_bottom_cover_m - footing_top_bar_depth_used_m + footing_bottom_bar_dia_m / 2 + 1.5 * footing_top_bar_dia_m + tie_bar_dia_m`
- **Inputs:** `footing_depth_m` = 2'-6" (0.762 m), `footing_bottom_cover_m` = 3" (0.076 m), `footing_top_bar_depth_used_m` = 6" (0.152 m), `footing_bottom_bar_dia_m` = 5/8" (0.016 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m)
- **Assumption:** up a loop or U stirrup on the tie's centerline, from under the bottom bars to over the top bars at the depth used (the y-side ones a diameter higher)

### 67. `tie_loop_m` = 7'-9 5/8" (2.379 m)

- **Formula:** `2 * (footing_tie_width_m + footing_tie_height_m) + 2 * tie_hook_135_m`
- **Inputs:** `footing_tie_width_m` = 1'-7" (0.483 m), `footing_tie_height_m` = 1'-10 5/8" (0.575 m), `tie_hook_135_m` = 5 1/4" (0.132 m)
- **Assumption:** one closed stirrup, cut length; sharp-corner centerline plus its two 135 degree hooks, the bends at the other corners not deducted

### 68. `tie_u_m` = 6'-2 5/8" (1.897 m)

- **Formula:** `footing_tie_width_m + 2 * footing_tie_height_m + 2 * tie_hook_135_m`
- **Inputs:** `footing_tie_width_m` = 1'-7" (0.483 m), `footing_tie_height_m` = 1'-10 5/8" (0.575 m), `tie_hook_135_m` = 5 1/4" (0.132 m)
- **Assumption:** one open U stirrup, cut length; bottom and both sides, a 135 degree hook round each top corner bar

### 69. `tie_cap_m` = 2'-3 7/8" (0.709 m)

- **Formula:** `footing_tie_width_m + tie_hook_135_m + tie_hook_90_m`
- **Inputs:** `footing_tie_width_m` = 1'-7" (0.483 m), `tie_hook_135_m` = 5 1/4" (0.132 m), `tie_hook_90_m` = 3 3/4" (0.095 m)
- **Assumption:** one cap tie across the top of a U stirrup, cut length; a 135 degree hook at one end and a 90 degree hook at the other (alternated from tie to tie on site)

### 70. `tie_straight_m` = 1'-6" (0.457 m)

- **Formula:** `footing_width_m - 2 * footing_side_cover_m`
- **Inputs:** `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m)
- **Assumption:** one straight cross tie between the side covers, without hooks

### 71. `tie_loops` = 32 ties

- **Formula:** `(corner_tie_type == 1) * footing_ties`
- **Inputs:** `corner_tie_type` = 1, `footing_ties` = 32 ties

### 72. `tie_straights` = 0 ties

- **Formula:** `(corner_tie_type == 2) * corner_tie_levels_used * footing_ties`
- **Inputs:** `corner_tie_type` = 1, `corner_tie_levels_used` = 1, `footing_ties` = 32 ties
- **Assumption:** one straight bar per level used at each tie position

### 73. `tie_us` = 0 ties

- **Formula:** `(corner_tie_type == 3) * footing_ties`
- **Inputs:** `corner_tie_type` = 1, `footing_ties` = 32 ties

### 74. `tie_caps` = 0 ties

- **Formula:** `(corner_tie_type == 3) * footing_ties`
- **Inputs:** `corner_tie_type` = 1, `footing_ties` = 32 ties

### 75. `footing_tie_length_m` = 7'-9 5/8" (2.379 m)

- **Formula:** `(corner_tie_type == 1) * tie_loop_m + (corner_tie_type == 2) * corner_tie_levels_used * tie_straight_m + (corner_tie_type == 3) * (tie_u_m + tie_cap_m)`
- **Inputs:** `corner_tie_type` = 1, `tie_loop_m` = 7'-9 5/8" (2.379 m), `corner_tie_levels_used` = 1, `tie_straight_m` = 1'-6" (0.457 m), `tie_u_m` = 6'-2 5/8" (1.897 m), `tie_cap_m` = 2'-3 7/8" (0.709 m)
- **Assumption:** cut length of the steel at one tie position: a closed stirrup, a straight bar at each level used, or a U stirrup plus its cap tie

### 76. `footing_steel_top_depth_m` = 4 5/8" (0.119 m)

- **Formula:** `footing_top_bar_depth_used_m - 1.5 * footing_top_bar_dia_m - tie_bar_dia_m * corner_tie_over_top_flag`
- **Inputs:** `footing_top_bar_depth_used_m` = 6" (0.152 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m), `corner_tie_over_top_flag` = 1
- **Assumption:** depth below the top of the slab to the highest footing steel

### 77. `footing_bar_layers_clear_m` = 1'-7 3/4" (0.502 m)

- **Formula:** `footing_depth_m - footing_bottom_cover_m - footing_top_bar_depth_used_m - 1.5 * footing_bottom_bar_dia_m - footing_top_bar_dia_m / 2 - tie_bar_dia_m * (corner_tie_type == 2) * (corner_tie_on_top_flag + (corner_tie_levels_used == 2) * (1 - corner_tie_on_top_flag))`
- **Inputs:** `footing_depth_m` = 2'-6" (0.762 m), `footing_bottom_cover_m` = 3" (0.076 m), `footing_top_bar_depth_used_m` = 6" (0.152 m), `footing_bottom_bar_dia_m` = 5/8" (0.016 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m), `corner_tie_type` = 1, `corner_tie_on_top_flag` = 1, `corner_tie_levels_used` = 1
- **Assumption:** clear space between the footing's bottom steel (the y-side bottom bars, a diameter over the x-side ones, plus straight ties on top of them) and its top steel (the x-side top bars, plus straight ties under them)

### 78. `slab_pieces` = 2,419 pieces

- **Formula:** `slab_pieces_x + slab_pieces_y`
- **Inputs:** `slab_pieces_x` = 1,222 pieces, `slab_pieces_y` = 1,197 pieces

### 79. `footing_tie_weight_kg` = 93.918 lb (42.6 kg)

- **Formula:** `footing_ties * footing_tie_length_m * tie_bar_weight_kg_per_m`
- **Inputs:** `footing_ties` = 32 ties, `footing_tie_length_m` = 7'-9 5/8" (2.379 m), `tie_bar_weight_kg_per_m` = 0.376 lb/ft (0.56 kg/m)

### 80. `slab_rebar_weight_kg` = 32,317.84 lb (14,659.126 kg)

- **Formula:** `slab_rebar_ordered_m * slab_bar_weight_kg_per_m`
- **Inputs:** `slab_rebar_ordered_m` = 48380'-0" (14,746.224 m), `slab_bar_weight_kg_per_m` = 0.668 lb/ft (0.994 kg/m)
- **Assumption:** whole stock pieces as ordered

### 81. `footing_bottom_rebar_weight_kg` = 1,178.541 lb (534.577 kg)

- **Formula:** `footing_bars_bottom * 2 * (slab_length_m + slab_width_m - 2 * footing_width_m) * footing_bottom_bar_weight_kg_per_m`
- **Inputs:** `footing_bars_bottom` = 2 bars, `slab_length_m` = 124'-6 1/2" (37.959 m), `slab_width_m` = 161'-11 3/8" (49.363 m), `footing_width_m` = 2'-0" (0.61 m), `footing_bottom_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m)
- **Assumption:** bars on the footing centerline, without laps

### 82. `footing_top_rebar_weight_kg` = 589.27 lb (267.289 kg)

- **Formula:** `footing_bars_top * 2 * (slab_length_m + slab_width_m - 2 * footing_width_m) * footing_top_bar_weight_kg_per_m`
- **Inputs:** `footing_bars_top` = 1 bars, `slab_length_m` = 124'-6 1/2" (37.959 m), `slab_width_m` = 161'-11 3/8" (49.363 m), `footing_width_m` = 2'-0" (0.61 m), `footing_top_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m)
- **Assumption:** bars on the footing centerline, without laps

### 83. `rebar_total_kg` = 34,244.756 lb (15,533.16 kg)

- **Formula:** `slab_rebar_weight_kg + footing_bottom_rebar_weight_kg + footing_top_rebar_weight_kg + footing_corner_steel_kg + footing_tie_weight_kg`
- **Inputs:** `slab_rebar_weight_kg` = 32,317.84 lb (14,659.126 kg), `footing_bottom_rebar_weight_kg` = 1,178.541 lb (534.577 kg), `footing_top_rebar_weight_kg` = 589.27 lb (267.289 kg), `footing_corner_steel_kg` = 65.188 lb (29.569 kg), `footing_tie_weight_kg` = 93.918 lb (42.6 kg)
- **Assumption:** slab, perimeter footing, corner steel and corner ties; laps along the footing's straight runs not yet included

### 84. `liquid_load_kw` = 7,000 kW

- **Formula:** `it_load_kw * liquid_cooled_share`
- **Inputs:** `it_load_kw` = 10,000 kW, `liquid_cooled_share` = 0.7
- **Assumption:** rack heat that leaves by liquid

### 85. `air_load_kw` = 3,000 kW

- **Formula:** `it_load_kw - liquid_load_kw`
- **Inputs:** `it_load_kw` = 10,000 kW, `liquid_load_kw` = 7,000 kW
- **Assumption:** rack heat that leaves by air

## Checks

| Name | Formula | PASS/FAIL | Message |
| --- | --- | --- | --- |
| `hall_fits_racks_ok` | `hall_length_m <= data_hall_length_m + layout_tolerance_m and hall_width_m <= data_hall_width_m + layout_tolerance_m` | PASS |  |
| `ceiling_space_ok` | `clear_height_m - hall_ceiling_m >= ceiling_space_m - layout_tolerance_m` | PASS |  |
| `slab_fixed_flag_ok` | `slab_fixed_flag == 0 or slab_fixed_flag == 1` | PASS |  |
| `slab_fits_rooms_ok` | `rooms_length_m <= slab_length_m + layout_tolerance_m and rooms_width_m <= slab_width_m + layout_tolerance_m` | PASS |  |
| `electrical_floor_load_ok` | `electrical_floor_load_kpa <= slab_capacity_kpa` | PASS |  |
| `ups_battery_floor_load_ok` | `ups_battery_floor_load_kpa <= slab_capacity_kpa` | PASS |  |
| `high_bay_floor_load_ok` | `high_bay_floor_load_kpa <= slab_capacity_kpa` | PASS |  |
| `storage_floor_load_ok` | `storage_floor_load_kpa <= slab_capacity_kpa` | PASS |  |
| `rooms_size_ok` | `min(data_hall_length_m, data_hall_width_m, data_hall_height_m, electrical_length_m, electrical_width_m, electrical_height_m, mechanical_length_m, mechanical_width_m, mechanical_height_m, ups_battery_length_m, ups_battery_width_m, ups_battery_height_m, high_bay_length_m, high_bay_width_m, high_bay_height_m, corridor_length_m, corridor_width_m, corridor_height_m, storage_length_m, storage_width_m, storage_height_m, janitor_length_m, janitor_width_m, janitor_height_m, restrooms_length_m, restrooms_width_m, restrooms_height_m, kitchen_length_m, kitchen_width_m, kitchen_height_m, office_1_length_m, office_1_width_m, office_1_height_m, office_2_length_m, office_2_width_m, office_2_height_m, control_length_m, control_width_m, control_height_m, lobby_length_m, lobby_width_m, lobby_height_m, telecom_length_m, telecom_width_m, telecom_height_m) > layout_tolerance_m` | PASS |  |
| `ceilings_fit_ok` | `min(data_hall_height_m - data_hall_ceiling_m, corridor_height_m - corridor_ceiling_m, storage_height_m - storage_ceiling_m, janitor_height_m - janitor_ceiling_m, restrooms_height_m - restrooms_ceiling_m, kitchen_height_m - kitchen_ceiling_m, office_1_height_m - office_1_ceiling_m, office_2_height_m - office_2_ceiling_m, control_height_m - control_ceiling_m, lobby_height_m - lobby_ceiling_m, telecom_height_m - telecom_ceiling_m) >= -layout_tolerance_m` | PASS |  |
| `rooms_apart_ok` | `min(data_hall_spare_m, electrical_spare_m, mechanical_spare_m, ups_battery_spare_m, high_bay_spare_m, corridor_spare_m, storage_spare_m, janitor_spare_m, restrooms_spare_m, kitchen_spare_m, office_1_spare_m, office_2_spare_m, control_spare_m, lobby_spare_m) >= -layout_tolerance_m` | PASS |  |
| `rooms_start_ok` | `min(data_hall_x_m - exterior_wall_m, data_hall_y_m - exterior_wall_m, electrical_x_m - exterior_wall_m, electrical_y_m - exterior_wall_m, mechanical_x_m - exterior_wall_m, mechanical_y_m - exterior_wall_m, ups_battery_x_m - exterior_wall_m, ups_battery_y_m - exterior_wall_m, high_bay_x_m - exterior_wall_m, high_bay_y_m - exterior_wall_m, corridor_x_m - exterior_wall_m, corridor_y_m - exterior_wall_m, storage_x_m - exterior_wall_m, storage_y_m - exterior_wall_m, janitor_x_m - exterior_wall_m, janitor_y_m - exterior_wall_m, restrooms_x_m - exterior_wall_m, restrooms_y_m - exterior_wall_m, kitchen_x_m - exterior_wall_m, kitchen_y_m - exterior_wall_m, office_1_x_m - exterior_wall_m, office_1_y_m - exterior_wall_m, office_2_x_m - exterior_wall_m, office_2_y_m - exterior_wall_m, control_x_m - exterior_wall_m, control_y_m - exterior_wall_m, lobby_x_m - exterior_wall_m, lobby_y_m - exterior_wall_m, telecom_x_m - exterior_wall_m, telecom_y_m - exterior_wall_m) >= -layout_tolerance_m` | PASS |  |
| `electrical_near_ups_battery_ok` | `electrical_to_ups_battery_m <= electrical_to_ups_battery_max_m` | PASS |  |
| `storage_near_corridor_ok` | `storage_to_corridor_m <= storage_to_corridor_max_m` | PASS |  |
| `restrooms_away_from_data_hall_ok` | `restrooms_to_data_hall_m >= restrooms_to_data_hall_min_m` | PASS |  |
| `kitchen_away_from_data_hall_ok` | `kitchen_to_data_hall_m >= kitchen_to_data_hall_min_m` | PASS |  |
| `janitor_away_from_data_hall_ok` | `janitor_to_data_hall_m >= janitor_to_data_hall_min_m` | PASS |  |
| `office_1_away_from_electrical_ok` | `office_1_to_electrical_m >= office_1_to_electrical_min_m` | PASS |  |
| `office_2_away_from_electrical_ok` | `office_2_to_electrical_m >= office_2_to_electrical_min_m` | PASS |  |
| `doors_join_ok` | `max(door_outside_x1_high_bay_gap_m, door_high_bay_corridor_gap_m, door_corridor_data_hall_gap_m, door_hall_far_end_gap_m, door_mechanical_electrical_gap_m, door_electrical_outside_y0_gap_m, door_high_bay_mechanical_gap_m, door_electrical_ups_battery_gap_m, door_ups_battery_outside_x0_gap_m, door_corridor_telecom_gap_m, door_corridor_storage_gap_m, door_corridor_janitor_gap_m, door_corridor_restrooms_gap_m, door_corridor_kitchen_gap_m, door_corridor_office_1_gap_m, door_corridor_office_2_gap_m, door_corridor_control_gap_m, door_corridor_lobby_gap_m, door_lobby_outside_x1_gap_m) <= layout_tolerance_m` | PASS |  |
| `doors_fit_ok` | `min(door_outside_x1_high_bay_spare_m, door_high_bay_corridor_spare_m, door_corridor_data_hall_spare_m, door_hall_far_end_spare_m, door_mechanical_electrical_spare_m, door_electrical_outside_y0_spare_m, door_high_bay_mechanical_spare_m, door_electrical_ups_battery_spare_m, door_ups_battery_outside_x0_spare_m, door_corridor_telecom_spare_m, door_corridor_storage_spare_m, door_corridor_janitor_spare_m, door_corridor_restrooms_spare_m, door_corridor_kitchen_spare_m, door_corridor_office_1_spare_m, door_corridor_office_2_spare_m, door_corridor_control_spare_m, door_corridor_lobby_spare_m, door_lobby_outside_x1_spare_m) >= -layout_tolerance_m` | PASS |  |
| `doors_side_ok` | `min(door_outside_x1_high_bay_side_m, door_high_bay_corridor_side_m, door_corridor_data_hall_side_m, door_hall_far_end_side_m, door_mechanical_electrical_side_m, door_electrical_outside_y0_side_m, door_high_bay_mechanical_side_m, door_electrical_ups_battery_side_m, door_ups_battery_outside_x0_side_m, door_corridor_telecom_side_m, door_corridor_storage_side_m, door_corridor_janitor_side_m, door_corridor_restrooms_side_m, door_corridor_kitchen_side_m, door_corridor_office_1_side_m, door_corridor_office_2_side_m, door_corridor_control_side_m, door_corridor_lobby_side_m, door_lobby_outside_x1_side_m) >= door_side_margin_m - layout_tolerance_m` | PASS |  |
| `doors_swing_ok` | `min(door_high_bay_corridor_swing_spare_m, door_corridor_data_hall_swing_spare_m, door_hall_far_end_swing_spare_m, door_mechanical_electrical_swing_spare_m, door_high_bay_mechanical_swing_spare_m, door_electrical_ups_battery_swing_spare_m, door_corridor_telecom_swing_spare_m, door_corridor_storage_swing_spare_m, door_corridor_janitor_swing_spare_m, door_corridor_restrooms_swing_spare_m, door_corridor_kitchen_swing_spare_m, door_corridor_office_1_swing_spare_m, door_corridor_office_2_swing_spare_m, door_corridor_control_swing_spare_m, door_corridor_lobby_swing_spare_m, door_corridor_data_hall_swing_to_door_hall_far_end_m) >= -layout_tolerance_m` | PASS |  |
| `rooms_way_out_ok` | `rooms_without_way_out < 1` | PASS |  |
| `data_hall_exits_ok` | `data_hall_exits >= data_hall_exits_min` | PASS |  |
| `data_hall_exits_apart_ok` | `data_hall_exits_apart_m >= data_hall_exits_apart_fraction * sqrt(data_hall_length_m ** 2 + data_hall_width_m ** 2)` | PASS |  |
| `electrical_exits_ok` | `electrical_exits >= electrical_exits_min` | PASS |  |
| `route_racks_fits_ok` | `route_racks_spare_m >= -layout_tolerance_m` | PASS |  |
| `route_racks_turns_ok` | `route_racks_turn_m >= -layout_tolerance_m` | PASS |  |
| `route_electrical_gear_fits_ok` | `route_electrical_gear_spare_m >= -layout_tolerance_m` | PASS |  |
| `route_electrical_gear_turns_ok` | `route_electrical_gear_turn_m >= -layout_tolerance_m` | PASS |  |
| `route_ups_gear_fits_ok` | `route_ups_gear_spare_m >= -layout_tolerance_m` | PASS |  |
| `route_ups_gear_turns_ok` | `route_ups_gear_turn_m >= -layout_tolerance_m` | PASS |  |
| `windows_join_ok` | `max(window_kitchen_outside_x1_gap_m, window_office_1_outside_x1_gap_m, window_office_2_outside_x1_gap_m, window_lobby_outside_x1_gap_m, window_corridor_outside_y1_gap_m) <= layout_tolerance_m` | PASS |  |
| `windows_fit_ok` | `min(window_kitchen_outside_x1_spare_m, window_office_1_outside_x1_spare_m, window_office_2_outside_x1_spare_m, window_lobby_outside_x1_spare_m, window_corridor_outside_y1_spare_m) >= -layout_tolerance_m` | PASS |  |
| `windows_side_ok` | `min(window_kitchen_outside_x1_side_m, window_office_1_outside_x1_side_m, window_office_2_outside_x1_side_m, window_lobby_outside_x1_side_m, window_corridor_outside_y1_side_m) >= window_side_margin_m - layout_tolerance_m` | PASS |  |
| `openings_apart_ok` | `min(door_corridor_data_hall_clear_of_door_hall_far_end_m, door_lobby_outside_x1_clear_of_window_lobby_outside_x1_m) >= -layout_tolerance_m` | PASS |  |
| `slab_ok` | `floor_load_kpa <= slab_capacity_kpa` | PASS |  |
| `slab_bar_spacing_ok` | `max(slab_bar_pitch_x_m, slab_bar_pitch_y_m) <= max_bar_spacing_m` | PASS |  |
| `slab_bar_cover_ok` | `slab_bar_depth_m - slab_bar_dia_m >= slab_cover_m` | PASS |  |
| `footing_frost_ok` | `footing_depth_m >= frost_depth_m` | PASS |  |
| `corner_detail_ok` | `corner_detail == 1 or corner_detail == 2 or corner_detail == 3` | PASS |  |
| `corner_tie_type_ok` | `(corner_tie_type == 1 or corner_tie_type == 2 or corner_tie_type == 3) and (corner_tie_levels == 1 or corner_tie_levels == 2) and (corner_tie_on_top_flag == 0 or corner_tie_on_top_flag == 1)` | PASS |  |
| `corner_tie_straight_ok` | `corner_tie_type == 1 or footing_bars_bottom >= 2` | PASS |  |
| `corner_ties_clear_of_bars_ok` | `corner_ties_x_inside < 1 or (grid_gap(corner_ties_x_start_m, corner_ties_x_spacing_m, corner_ties_x_inside, footing_bottom_bar_first_m, footing_bottom_bar_pitch_m, footing_bars_bottom) >= (footing_bottom_bar_dia_m + tie_bar_dia_m) / 2 and grid_gap(corner_ties_x_start_m, corner_ties_x_spacing_m, corner_ties_x_inside, footing_top_bar_offset_m, footing_top_bar_pitch_m, footing_bars_top) >= (footing_top_bar_dia_m + tie_bar_dia_m) / 2)` | PASS |  |
| `corner_ties_x_clear_ok` | `corner_ties_x_count <= corner_ties_x_inside or corner_ties_x_first_out_m - footing_width_m >= corner_tie_min_clear_m` | PASS |  |
| `corner_ties_y_clear_ok` | `corner_ties_y_count_used < 1 or corner_ties_y_start_used_m - footing_width_m >= corner_tie_min_clear_m` | PASS |  |
| `corner_ties_start_ok` | `min(corner_ties_x_start_m, corner_ties_y_start_used_m) - tie_bar_dia_m / 2 >= footing_side_cover_m` | PASS |  |
| `footing_top_bar_cover_ok` | `footing_top_bar_depth_used_m - footing_top_bar_dia_m / 2 >= slab_cover_m` | PASS |  |
| `footing_top_bar_offset_ok` | `footing_top_bar_offset_m - footing_top_bar_dia_m / 2 >= footing_side_cover_m and footing_top_bar_offset_m + footing_top_bar_dia_m / 2 <= footing_width_m - footing_side_cover_m` | PASS |  |
| `footing_top_bar_clear_ok` | `footing_bar_layers_clear_m >= footing_bar_layer_min_clear_m` | PASS |  |
| `stock_covers_lap_ok` | `rebar_stock_length_m >= 2 * max(slab_lap_m, footing_bottom_lap_m, footing_top_lap_m)` | PASS |  |
| `row_walk_ok` | `row_length_m / 2 <= row_walk_most_m` | PASS |  |
| `liquid_cooled_share_ok` | `liquid_cooled_share >= 0 and liquid_cooled_share <= 1` | PASS |  |

## Bar list

Pieces to order and bend, by mark. Straight bars are ordered in stock lengths and cut to fit, so this is more steel than the bars in place (`rebar_total_kg`).

| Mark | Size | Shape | Length | Count | Total length | Weight | Note |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S1 | #4 | straight | 20'-0" | 2419 | 48380'-0" | 32,317.84 lb | slab mat, stock lengths; the staggered bars' first pieces are cut short on site |
| F1 | #5 | straight | 20'-0" | 64 | 1280'-0" | 1,335.04 lb | footing bottom runs, stock lengths cut to fit |
| F2 | #5 | straight | 20'-0" | 32 | 640'-0" | 667.52 lb | footing top runs, stock lengths cut to fit |
| C1 | #5 | corner bar: L, or U for the U clamp | 5'-2 1/2" | 4 | 20'-10" | 21.729 lb | bottom layer, per corner_detail |
| C2 | #5 | corner bar: L, or U for the U clamp | 5'-2 1/2" | 4 | 20'-10" | 21.729 lb | top layer, per corner_detail |
| E1 | #5 | turned end | 2'-7 1/4" | 8 | 20'-10" | 21.729 lb | the extra leg bent on a bottom run's end piece at a corner; the piece itself is in F1 |
| T1 | #3 | closed stirrup, two 135° hooks | 7'-9 5/8" | 32 | 249'-9 3/8" | 93.918 lb | corner ties |
| **Total** | | | | 2563 | | **34,479.505 lb** | |

## Rooms

Clear inside sizes, between finished wall faces. x runs along the rack rows and y across them, from the slab's corner to the room's near inside face. A formula shows after a value the engine worked out.

| Room | x | y | Length (x) | Width (y) | To the trusses | False ceiling | Area | Floor load | Assumption | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Data hall (`data_hall`) | 29'-10" = `ups_battery_x_end_m + partition_wall_m` | 30'-6" = `max(electrical_y_end_m + partition_wall_m, mechanical_y_end_m + wall_mechanical_data_hall_m)` | 61'-4 1/2" = `hall_length_m` | 131'-1 3/8" = `hall_width_m` | 16'-0" = `clear_height_m` | 12'-0" = `hall_ceiling_m` | 8,046.729 ft² |  | as big as the rack layout needs; enter a size here and the racks must fit in it | racks and clearances |
| Electrical (`electrical`) | 4" = `exterior_wall_m` | 4" = `exterior_wall_m` | 19'-6" = `electrical_needs_length_m` | 29'-6" = `max(electrical_needs_width_m, mechanical_needs_width_m, high_bay_least_m)` | 16'-0" = `clear_height_m` | open | 575.25 ft² | 200 psf | one depth for electrical, mechanical and the high bay, whichever needs the most | what its equipment needs |
| Mechanical (`mechanical`) | 20'-4" = `electrical_x_end_m + partition_wall_m` | 4" = `exterior_wall_m` | 70'-10 1/2" = `max(data_hall_x_end_m - mechanical_x_m, mechanical_needs_length_m)` | 29'-6" = `electrical_width_m` | 16'-0" = `clear_height_m` | open | 2,090.667 ft² |  | runs from electrical to the far end of the data hall or farther, so all the pumps fit on its inner wall, as deep as electrical; includes the fire riser | what its equipment needs |
| UPS / battery (`ups_battery`) | 4" = `exterior_wall_m` | 30'-4" = `electrical_y_end_m + partition_wall_m` | 29'-0" = `ups_battery_needs_length_m` | 91'-0" = `ups_battery_needs_width_m` | 16'-0" = `clear_height_m` | open | 2,639 ft² | 240 psf | grows along the data hall to its far end, and then by another aisle; beside electrical, for short feeders; two aisles, each with UPS units on one side and their batteries on the other. The heaviest are the battery cabinets: 268 psf where they stand, about 225 psf under their pad, with the pad | what its equipment needs |
| High bay (`high_bay`) | 91'-8 1/2" = `mechanical_x_end_m + partition_wall_m` | 4" = `exterior_wall_m` | 32'-6" = `storage_x_end_m - high_bay_x_m` | 29'-6" = `electrical_width_m` | 20'-0" | open | 958.75 ft² | 250 psf | placeholder; runs from mechanical to the front wall. Truck wheel loads are concentrated and need their own check | TBD: architect |
| Corridor (`corridor`) | 91'-8 1/2" = `data_hall_x_end_m + partition_wall_m` | 30'-4" = `high_bay_y_end_m + partition_wall_m` | 12'-0" | 131'-3 3/8" = `max(data_hall_y_end_m, telecom_y_end_m) - corridor_y_m` | 16'-0" = `clear_height_m` | 10'-0" = `passage_ceiling_m` | 1,575.417 ft² |  | placeholder; runs to the far end of the building | TBD: architect |
| Storage (`storage`) | 104'-2 1/2" = `corridor_x_end_m + partition_wall_m` | 30'-4" = `high_bay_y_end_m + partition_wall_m` | 20'-0" | 8'-0" | 16'-0" = `clear_height_m` | 9'-0" = `finished_ceiling_m` | 160 ft² | 125 psf | placeholder size | TBD: architect |
| Janitor (`janitor`) | 104'-2 1/2" = `storage_x_m` | 38'-10" = `storage_y_end_m + partition_wall_m` | 20'-0" | 4'-0" | 16'-0" = `clear_height_m` | 9'-0" = `finished_ceiling_m` | 80 ft² |  | placeholder size | TBD: architect |
| Restrooms (`restrooms`) | 104'-2 1/2" = `storage_x_m` | 43'-4" = `janitor_y_end_m + partition_wall_m` | 20'-0" | 8'-0" | 16'-0" = `clear_height_m` | 9'-0" = `finished_ceiling_m` | 160 ft² |  | placeholder size | TBD: architect |
| Kitchen (`kitchen`) | 104'-2 1/2" = `storage_x_m` | 51'-10" = `restrooms_y_end_m + partition_wall_m` | 20'-0" | 8'-0" | 16'-0" = `clear_height_m` | 9'-0" = `finished_ceiling_m` | 160 ft² |  | placeholder size | TBD: architect |
| Office 1 (`office_1`) | 104'-2 1/2" = `storage_x_m` | 60'-4" = `kitchen_y_end_m + partition_wall_m` | 20'-0" | 8'-0" | 16'-0" = `clear_height_m` | 9'-0" = `finished_ceiling_m` | 160 ft² |  | placeholder size | TBD: architect |
| Office 2 (`office_2`) | 104'-2 1/2" = `storage_x_m` | 68'-10" = `office_1_y_end_m + partition_wall_m` | 20'-0" | 8'-0" | 16'-0" = `clear_height_m` | 9'-0" = `finished_ceiling_m` | 160 ft² |  | placeholder size | TBD: architect |
| Control room (`control`) | 104'-2 1/2" = `storage_x_m` | 77'-4" = `office_2_y_end_m + partition_wall_m` | 20'-0" | 9'-0" | 16'-0" = `clear_height_m` | 9'-0" = `finished_ceiling_m` | 180 ft² |  | placeholder size | TBD: architect |
| Lobby (`lobby`) | 104'-2 1/2" = `storage_x_m` | 86'-10" = `control_y_end_m + partition_wall_m` | 20'-0" | 9'-0" | 16'-0" = `clear_height_m` | 9'-0" = `finished_ceiling_m` | 180 ft² |  | placeholder size | TBD: architect |
| Telecom (`telecom`) | 104'-2 1/2" = `storage_x_m` | 96'-4" = `lobby_y_end_m + partition_wall_m` | 20'-0" | 40'-6" | 16'-0" = `clear_height_m` | 9'-0" = `finished_ceiling_m` | 810 ft² |  | placeholder size | TBD: architect |

**Slab the rooms need, with their exterior walls:** 124'-6 1/2" x 161'-11 3/8".

**Unassigned floor area** (in no room and no wall): 1,639.454 ft².

**Walls:** 4" exterior and 6" partition, except:

| Wall between | Thickness | Assumption | Source |
| --- | --- | --- | --- |
| Mechanical and Data hall | 8" | placeholder; heavier wall against pump noise, vibration and leaks | TBD: architect |

| Location rule | Distance | Limit | Result | Reason | Source |
| --- | --- | --- | --- | --- | --- |
| Electrical near UPS / battery | 6" | at most 1'-0" | PASS | short feeders | TBD: architect with electrical engineer |
| Storage near Corridor | 6" | at most 1'-0" | PASS | pallets reach the corridor | TBD: architect |
| Restrooms away from Data hall | 13'-0" | at least 8'-0" | PASS | leaks | TBD: architect |
| Kitchen away from Data hall | 13'-0" | at least 8'-0" | PASS | leaks | TBD: architect |
| Janitor away from Data hall | 13'-0" | at least 8'-0" | PASS | leaks | TBD: architect |
| Office 1 away from Electrical | 89'-8 5/8" | at least 8'-0" | PASS | noise and arc flash | TBD: architect with electrical engineer |
| Office 2 away from Electrical | 92'-11 3/8" | at least 8'-0" | PASS | noise and arc flash | TBD: architect with electrical engineer |

## Doors, exits and routes

Clear openings. A swing door wider than 4'-0" is a double door. A door works both ways unless it says one way, which is from the first room to the second. The hand is read from the outside, or from the side nearer the entrance: LH or RH for where the hinges are, R (reverse) when it opens toward you, A for the active leaf of a pair.

| Door | Width | Height | Type | Opens into | Hand | Shared wall | From its near end | Way out | Assumption | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| outside (x1 side) to High bay | 12'-0" | 14'-0" | roll-up |  |  | 29'-6" | 8'-9" | no | placeholder; roll-up truck door, not counted as a way out | TBD: architect |
| High bay to Corridor | 7'-6" | 9'-0" | double | High bay | RHA | 12'-0" | 2'-3" | yes | placeholder | TBD: architect |
| Corridor to Data hall | 7'-6" | 9'-0" | double | Data hall | RHA | 131'-1 3/8" | 6'-0" | yes | placeholder | TBD: architect |
| Data hall to Corridor | 3'-0" | 7'-0" | single, one way | Data hall | RH | 131'-1 3/8" | 122'-1 3/8" | yes | placeholder; out only, for security, at the far end of the hall from the rack door | TBD: architect |
| Mechanical to Electrical | 7'-6" | 9'-0" | double | Electrical | RHA | 29'-6" | 11'-0" | yes | placeholder | TBD: architect |
| Electrical to outside (y0 side) | 3'-0" | 7'-0" | single | outside (y0 side) | RHR | 19'-6" | 9'-0" | yes | placeholder | TBD: architect |
| High bay to Mechanical | 7'-6" | 9'-0" | double | Mechanical | RHA | 29'-6" | 11'-0" | yes | placeholder | TBD: architect |
| Electrical to UPS / battery | 7'-6" | 9'-0" | double | UPS / battery | RHA | 19'-6" | 6'-0" | yes | placeholder | TBD: architect |
| UPS / battery to outside (x0 side) | 3'-0" | 7'-0" | single | outside (x0 side) | LHR | 91'-0" | 87'-0" | yes | placeholder | TBD: architect |
| Corridor to Telecom | 3'-0" | 7'-0" | single | Telecom | RH | 40'-6" | 18'-9" | yes | placeholder | TBD: architect |
| Corridor to Storage | 3'-0" | 7'-0" | single | Storage | RH | 8'-0" | 2'-6" | yes | placeholder | TBD: architect |
| Corridor to Janitor | 2'-8" | 7'-0" | single | Janitor | RH | 4'-0" | 8" | yes | placeholder | TBD: architect |
| Corridor to Restrooms | 3'-0" | 7'-0" | single | Restrooms | RH | 8'-0" | 2'-6" | yes | placeholder | TBD: architect |
| Corridor to Kitchen | 3'-0" | 7'-0" | single | Kitchen | RH | 8'-0" | 2'-6" | yes | placeholder | TBD: architect |
| Corridor to Office 1 | 3'-0" | 7'-0" | single | Office 1 | RH | 8'-0" | 2'-6" | yes | placeholder | TBD: architect |
| Corridor to Office 2 | 3'-0" | 7'-0" | single | Office 2 | RH | 8'-0" | 2'-6" | yes | placeholder | TBD: architect |
| Corridor to Control room | 3'-0" | 7'-0" | single | Control room | RH | 9'-0" | 3'-0" | yes | placeholder | TBD: architect |
| Corridor to Lobby | 3'-0" | 7'-0" | single | Corridor | LH | 9'-0" | 3'-0" | yes | placeholder | TBD: architect |
| Lobby to outside (x1 side) | 3'-0" | 7'-0" | single | outside (x1 side) | LHR | 9'-0" | 5'-0" | yes | placeholder | TBD: architect |

**Ways out.** A door counts when it leads outside, directly or through other rooms, without coming back through the room. A PASS means the entered numbers are met, not that the building meets a code.

| Room | Doors that count | Needed | Result | Farthest apart | Needed (of the diagonal) | Result | Assumption | Source |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Data hall | 2: Corridor to Data hall; Data hall to Corridor | 2 | PASS | 113'-10 3/8" | 0.5 | PASS | placeholder; spacing as a fraction of the room's diagonal | TBD: architect, per the building code |
| Electrical | 3: Mechanical to Electrical; Electrical to outside (y0 side); Electrical to UPS / battery | 2 | PASS |  |  |  | placeholder | TBD: electrical engineer, per NEC 110.26 |

**Delivery routes.** The load must pass every door and room height. Where it turns, the room must be wide enough to spin it, which is safe but stricter than a careful crew needs.

| Route | Load (width x length x height) | Through | Fits | Turns | Assumption | Source |
| --- | --- | --- | --- | --- | --- | --- |
| Racks | 2'-11 5/8" x 4'-11 1/4" x 8'-2 5/8" | outside (x1 side), High bay, Corridor, Data hall | PASS | PASS | one crated rack at a time | TBD: architect with rack vendor |
| Electrical gear | 4'-0" x 10'-0" x 8'-0" | outside (x1 side), High bay, Mechanical, Electrical | PASS | PASS | placeholder | TBD: electrical engineer |
| UPS gear | 4'-0" x 10'-0" x 8'-0" | outside (x1 side), High bay, Mechanical, Electrical, UPS / battery | PASS | PASS | placeholder | TBD: electrical engineer |

## Windows

Types in use. catalog/windows.yaml has every size there is to choose from.

| Type | Width | Height | How many | Source |
| --- | --- | --- | --- | --- |
| W2 | 2'-0" | 4'-0" | 1 | TBD: window manufacturer (placeholder sizes) |
| W4 | 3'-0" | 4'-0" | 2 | TBD: window manufacturer (placeholder sizes) |
| W6 | 5'-0" | 4'-0" | 2 | TBD: window manufacturer (placeholder sizes) |

| Window | Type | Sill | Shared wall | From its near end | Assumption | Source |
| --- | --- | --- | --- | --- | --- | --- |
| Kitchen to outside (x1 side) | W4 | 3'-0" | 8'-0" | 2'-6" | placeholder | TBD: architect |
| Office 1 to outside (x1 side) | W6 | 3'-0" | 8'-0" | 1'-6" | placeholder | TBD: architect |
| Office 2 to outside (x1 side) | W6 | 3'-0" | 8'-0" | 1'-6" | placeholder | TBD: architect |
| Lobby to outside (x1 side) | W2 | 3'-0" | 9'-0" | 1'-6" | placeholder; beside the outside door | TBD: architect |
| Corridor to outside (y1 side) | W4 | 3'-0" | 12'-0" | 4'-6" |  | studio table, not confirmed |
