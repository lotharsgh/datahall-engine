# Data hall calculation report

Generated 2026-12-17 by graph_engine.py.

## Inputs

| Name | Value | Units | Assumption | Category | Source |
| --- | --- | --- | --- | --- | --- |
| `g_accel` | 9.81 | m/s² |  | constant | Gravity, standard |
| `clear_height_m` | 4.2 | m | finished floor to ceiling | criterion | TBD: architect |
| `cold_aisle_m` | 1.2 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `corner_detail` | 1 | - | 1 = long bars continue around the corners, bent on site (bars swap inner and outer at each corner); 2 = pre-bent corner bars lapped onto straight bars | criterion | TBD: structural engineer |
| `end_clearance_m` | 1.5 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `footing_bar_dia_m` | 0.016 | m | #5 bar (5/8 in) | criterion | TBD: structural engineer |
| `footing_bars_bottom` | 2 | bars | continuous bars near the bottom, spread across the footing width | criterion | TBD: structural engineer |
| `footing_bars_top` | 1 | bars | continuous bar near the top; also what wall anchor bolts hook under | criterion | TBD: structural engineer |
| `footing_depth_m` | 0.75 | m | top of slab to bottom of footing; top of slab at finished grade | criterion | TBD: structural engineer |
| `footing_top_bar_depth_m` | 0.15 | m | from the footing's top surface (the top of the slab) down to the top bar's centre | criterion | TBD: structural engineer |
| `footing_top_bar_offset_m` | 0.15 | m | from the outer edge of the slab and footing in to the top bar's centre; set by the anchor bolt line in the wall section, so the J-bolts hook under it | criterion | TBD: wall section and anchor bolt layout |
| `footing_width_m` | 0.6 | m | width of the thickened edge, measured in from the slab edge | criterion | TBD: structural engineer |
| `frost_depth_m` | 0.61 | m | 2 ft, typical for the area | criterion | TBD: local building department |
| `hot_aisle_m` | 1.2 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `lap_diameters` | 40 | bar diameters | lap splice length as a multiple of the bar diameter (default 40) | criterion | TBD: structural engineer, per the governing concrete code |
| `max_bar_spacing_m` | 0.45 | m | largest spacing allowed (about 18 in) | criterion | TBD: structural engineer, per the governing concrete code |
| `max_racks_per_row` | 20 | racks |  | criterion | TBD: OCP Open Data Center Spec |
| `pue` | 1.3 | - | design PUE | criterion | TBD: OCP Open Data Center Spec |
| `rack_depth_m` | 1.2 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `rack_gap_m` | 0 | m | bayed racks bolt side to side, so no gap | criterion | TBD: rack vendor |
| `rack_height_m` | 2.2 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `rack_weight_kg` | 1,200 | kg | loaded rack weight | criterion | TBD: OCP Open Data Center Spec |
| `rack_width_m` | 0.6 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `rebar_bar_dia_m` | 0.013 | m | #4 bar (1/2 in), slab and footings alike for now | criterion | TBD: structural engineer |
| `rebar_cover_m` | 0.05 | m | concrete cover to the nearest bar, edges and faces | criterion | TBD: structural engineer |
| `rebar_stock_length_m` | 6.1 | m | 20 ft stock bars | criterion | TBD: rebar supplier |
| `side_clearance_m` | 1.5 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `slab_bar_spacing_m` | 0.3 | m | target spacing each way (about 12 in) | criterion | TBD: structural engineer |
| `slab_capacity_kpa` | 12 | kPa | slab rated live load (illustrative) | criterion | TBD: structural engineer |
| `slab_thickness_m` | 0.2 | m | structural slab thickness (illustrative) | criterion | TBD: structural engineer |
| `slab_tie_fraction` | 0.5 | - | share of slab bar crossings tied (every other crossing) | criterion | TBD: specification or contractor |
| `density_kw` | 40 | kW/rack |  | requirement | project requirement |
| `it_load_kw` | 10,000 | kW |  | requirement | project requirement |

## Calculations

### 1. `racks` = 250 racks

- **Formula:** `ceil(it_load_kw / density_kw)`
- **Inputs:** `it_load_kw` = 10,000 kW, `density_kw` = 40 kW/rack

### 2. `racks_per_row` = 20 racks

- **Formula:** `min(max_racks_per_row, racks)`
- **Inputs:** `max_racks_per_row` = 20 racks, `racks` = 250 racks

### 3. `rows` = 13 

- **Formula:** `ceil(racks / racks_per_row)`
- **Inputs:** `racks` = 250 racks, `racks_per_row` = 20 racks

### 4. `row_pairs` = 7 

- **Formula:** `ceil(rows / 2)`
- **Inputs:** `rows` = 13

### 5. `row_length_m` = 12 m

- **Formula:** `racks_per_row * rack_width_m + (racks_per_row - 1) * rack_gap_m`
- **Inputs:** `racks_per_row` = 20 racks, `rack_width_m` = 0.6 m, `rack_gap_m` = 0 m
- **Assumption:** gaps only between racks, none at the row ends

### 6. `hall_length_m` = 15 m

- **Formula:** `row_length_m + 2 * end_clearance_m`
- **Inputs:** `row_length_m` = 12 m, `end_clearance_m` = 1.5 m

### 7. `hall_width_m` = 35.4 m

- **Formula:** `row_pairs * (2 * rack_depth_m + cold_aisle_m) + (row_pairs - 1) * hot_aisle_m + 2 * side_clearance_m`
- **Inputs:** `row_pairs` = 7, `rack_depth_m` = 1.2 m, `cold_aisle_m` = 1.2 m, `hot_aisle_m` = 1.2 m, `side_clearance_m` = 1.5 m

### 8. `hall_area_m2` = 531 m²

- **Formula:** `hall_length_m * hall_width_m`
- **Inputs:** `hall_length_m` = 15 m, `hall_width_m` = 35.4 m

### 9. `facility_kw` = 13,000 kW

- **Formula:** `it_load_kw * pue`
- **Inputs:** `it_load_kw` = 10,000 kW, `pue` = 1.3

### 10. `floor_load_kpa` = 5.542 kPa

- **Formula:** `racks * rack_weight_kg * g_accel / 1000 / hall_area_m2`
- **Inputs:** `racks` = 250 racks, `rack_weight_kg` = 1,200 kg, `g_accel` = 9.81 m/s², `hall_area_m2` = 531 m²
- **Assumption:** weight spread evenly over the hall floor

### 11. `slab_bars_x` = 119 bars

- **Formula:** `ceil((hall_width_m - 2 * rebar_cover_m) / slab_bar_spacing_m) + 1`
- **Inputs:** `hall_width_m` = 35.4 m, `rebar_cover_m` = 0.05 m, `slab_bar_spacing_m` = 0.3 m
- **Assumption:** bars running along the hall, spread across its width; rounding up keeps spacing at or under the target

### 12. `slab_bars_y` = 51 bars

- **Formula:** `ceil((hall_length_m - 2 * rebar_cover_m) / slab_bar_spacing_m) + 1`
- **Inputs:** `hall_length_m` = 15 m, `rebar_cover_m` = 0.05 m, `slab_bar_spacing_m` = 0.3 m
- **Assumption:** bars running across the hall, spread along its length

### 13. `slab_bar_pitch_x_m` = 0.299 m

- **Formula:** `(hall_width_m - 2 * rebar_cover_m) / (slab_bars_x - 1)`
- **Inputs:** `hall_width_m` = 35.4 m, `rebar_cover_m` = 0.05 m, `slab_bars_x` = 119 bars
- **Assumption:** actual spacing of the bars that run along the hall

### 14. `slab_bar_pitch_y_m` = 0.298 m

- **Formula:** `(hall_length_m - 2 * rebar_cover_m) / (slab_bars_y - 1)`
- **Inputs:** `hall_length_m` = 15 m, `rebar_cover_m` = 0.05 m, `slab_bars_y` = 51 bars
- **Assumption:** actual spacing of the bars that run across the hall

### 15. `slab_bar_depth_m` = 0.1 m

- **Formula:** `slab_thickness_m / 2`
- **Inputs:** `slab_thickness_m` = 0.2 m
- **Assumption:** one mat at mid-depth, below the top of the slab

### 16. `slab_rebar_length_m` = 3,573.4 m

- **Formula:** `slab_bars_x * (hall_length_m - 2 * rebar_cover_m) + slab_bars_y * (hall_width_m - 2 * rebar_cover_m)`
- **Inputs:** `slab_bars_x` = 119 bars, `hall_length_m` = 15 m, `rebar_cover_m` = 0.05 m, `slab_bars_y` = 51 bars, `hall_width_m` = 35.4 m
- **Assumption:** straight bars, no laps or hooks

### 17. `footing_concrete_m3` = 32.472 m³

- **Formula:** `(hall_length_m * hall_width_m - (hall_length_m - 2 * footing_width_m) * (hall_width_m - 2 * footing_width_m)) * (footing_depth_m - slab_thickness_m)`
- **Inputs:** `hall_length_m` = 15 m, `hall_width_m` = 35.4 m, `footing_width_m` = 0.6 m, `footing_depth_m` = 0.75 m, `slab_thickness_m` = 0.2 m
- **Assumption:** the ring below the slab only; the slab itself is counted separately

### 18. `footing_rebar_length_m` = 295.2 m

- **Formula:** `(footing_bars_bottom + footing_bars_top) * 2 * (hall_length_m + hall_width_m - 2 * footing_width_m)`
- **Inputs:** `footing_bars_bottom` = 2 bars, `footing_bars_top` = 1 bars, `hall_length_m` = 15 m, `hall_width_m` = 35.4 m, `footing_width_m` = 0.6 m
- **Assumption:** bars on the footing centreline, no laps or hooks

### 19. `slab_lap_m` = 0.508 m

- **Formula:** `lap_diameters * rebar_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `rebar_bar_dia_m` = 0.013 m

### 20. `footing_lap_m` = 0.636 m

- **Formula:** `lap_diameters * footing_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `footing_bar_dia_m` = 0.016 m

### 21. `slab_piece_reach_m` = 5.592 m

- **Formula:** `rebar_stock_length_m - slab_lap_m`
- **Inputs:** `rebar_stock_length_m` = 6.1 m, `slab_lap_m` = 0.508 m
- **Assumption:** how far each added stock piece extends a bar, after its lap

### 22. `footing_piece_reach_m` = 5.464 m

- **Formula:** `rebar_stock_length_m - footing_lap_m`
- **Inputs:** `rebar_stock_length_m` = 6.1 m, `footing_lap_m` = 0.636 m

### 23. `slab_bar_run_x_m` = 14.9 m

- **Formula:** `hall_length_m - 2 * rebar_cover_m`
- **Inputs:** `hall_length_m` = 15 m, `rebar_cover_m` = 0.05 m
- **Assumption:** length of each bar running along the hall

### 24. `slab_bar_run_y_m` = 35.3 m

- **Formula:** `hall_width_m - 2 * rebar_cover_m`
- **Inputs:** `hall_width_m` = 35.4 m, `rebar_cover_m` = 0.05 m
- **Assumption:** length of each bar running across the hall

### 25. `slab_pieces_x` = 416 pieces

- **Formula:** `ceil(slab_bars_x / 2) * max(1, ceil((slab_bar_run_x_m - slab_lap_m) / slab_piece_reach_m)) + (slab_bars_x - ceil(slab_bars_x / 2)) * max(1, ceil((slab_bar_run_x_m + slab_piece_reach_m / 2 - slab_lap_m) / slab_piece_reach_m))`
- **Inputs:** `slab_bars_x` = 119 bars, `slab_bar_run_x_m` = 14.9 m, `slab_lap_m` = 0.508 m, `slab_piece_reach_m` = 5.592 m
- **Assumption:** every other bar starts half a piece earlier, so neighbouring laps don't line up; its first piece is cut short

### 26. `slab_pieces_y` = 357 pieces

- **Formula:** `ceil(slab_bars_y / 2) * max(1, ceil((slab_bar_run_y_m - slab_lap_m) / slab_piece_reach_m)) + (slab_bars_y - ceil(slab_bars_y / 2)) * max(1, ceil((slab_bar_run_y_m + slab_piece_reach_m / 2 - slab_lap_m) / slab_piece_reach_m))`
- **Inputs:** `slab_bars_y` = 51 bars, `slab_bar_run_y_m` = 35.3 m, `slab_lap_m` = 0.508 m, `slab_piece_reach_m` = 5.592 m
- **Assumption:** staggered the same way as slab_pieces_x

### 27. `slab_rebar_ordered_m` = 4,715.3 m

- **Formula:** `(slab_pieces_x + slab_pieces_y) * rebar_stock_length_m`
- **Inputs:** `slab_pieces_x` = 416 pieces, `slab_pieces_y` = 357 pieces, `rebar_stock_length_m` = 6.1 m
- **Assumption:** whole stock pieces; offcuts from shortened pieces are not reused

### 28. `slab_ties` = 3,035 ties

- **Formula:** `ceil(slab_bars_x * slab_bars_y * slab_tie_fraction)`
- **Inputs:** `slab_bars_x` = 119 bars, `slab_bars_y` = 51 bars, `slab_tie_fraction` = 0.5

### 29. `footing_pieces` = 57 pieces

- **Formula:** `(footing_bars_bottom + footing_bars_top) * ((corner_detail == 1) * ceil(2 * (hall_length_m + hall_width_m - 2 * footing_width_m) / footing_piece_reach_m) + (corner_detail == 2) * (2 * max(1, ceil((hall_length_m - footing_width_m - footing_lap_m) / footing_piece_reach_m)) + 2 * max(1, ceil((hall_width_m - footing_width_m - footing_lap_m) / footing_piece_reach_m))))`
- **Inputs:** `footing_bars_bottom` = 2 bars, `footing_bars_top` = 1 bars, `corner_detail` = 1, `hall_length_m` = 15 m, `hall_width_m` = 35.4 m, `footing_width_m` = 0.6 m, `footing_piece_reach_m` = 5.464 m, `footing_lap_m` = 0.636 m
- **Assumption:** bars on the footing centreline; detail 1 laps each closed loop all the way round, detail 2 laps each side separately between corner bars

### 30. `footing_corner_bars` = 0 bars

- **Formula:** `4 * (footing_bars_bottom + footing_bars_top) * (corner_detail == 2)`
- **Inputs:** `footing_bars_bottom` = 2 bars, `footing_bars_top` = 1 bars, `corner_detail` = 1
- **Assumption:** one pre-bent L bar per footing bar at each of the four corners, legs one lap long

## Checks

| Name | Formula | PASS/FAIL | Message |
| --- | --- | --- | --- |
| `slab_ok` | `floor_load_kpa <= slab_capacity_kpa` | PASS |  |
| `slab_bar_spacing_ok` | `max(slab_bar_pitch_x_m, slab_bar_pitch_y_m) <= max_bar_spacing_m` | PASS |  |
| `slab_bar_cover_ok` | `slab_bar_depth_m - rebar_bar_dia_m / 2 >= rebar_cover_m` | PASS |  |
| `footing_frost_ok` | `footing_depth_m >= frost_depth_m` | PASS |  |
| `corner_detail_ok` | `corner_detail == 1 or corner_detail == 2` | PASS |  |
| `footing_top_bar_cover_ok` | `footing_top_bar_depth_m - footing_bar_dia_m / 2 >= rebar_cover_m` | PASS |  |
| `footing_top_bar_offset_ok` | `footing_top_bar_offset_m - footing_bar_dia_m / 2 >= rebar_cover_m and footing_top_bar_offset_m + footing_bar_dia_m / 2 <= footing_width_m - rebar_cover_m` | PASS |  |
| `footing_top_bar_clear_ok` | `footing_depth_m - rebar_cover_m - footing_top_bar_depth_m >= 2 * footing_bar_dia_m` | PASS |  |
| `stock_covers_lap_ok` | `rebar_stock_length_m >= 2 * max(slab_lap_m, footing_lap_m)` | PASS |  |
