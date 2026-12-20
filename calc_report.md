# Data hall calculation report

Generated 2026-12-20 by graph_engine.py.

## Inputs

| Name | Value | Internal value | Assumption | Category | Source |
| --- | --- | --- | --- | --- | --- |
| `g_accel` | 32.185 ft/s² | 9.81 m/s² |  | constant | Gravity, standard |
| `newtons_per_kilonewton` | 1,000 N/kN | 1,000 N/kN | named, so no bare 1000 hides a unit conversion inside a formula | constant | SI definition |
| `bend_diameters` | 6 bar diameters | 6 bar diameters | inside diameter of a bend, as a multiple of the bar diameter (corners of footing bars) | criterion | TBD: structural engineer, per the governing concrete code (6 is typical for #3 to #8) |
| `clear_height_m` | 13'-9 3/8" | 4.2 m | finished floor to ceiling | criterion | TBD: architect |
| `cold_aisle_m` | 3'-11 1/4" | 1.2 m |  | criterion | TBD: OCP Open Data Center Spec |
| `corner_detail` | 1 | 1 | 1 = long bars continue around the corners, bent on site (bars swap inner and outer at each corner); 2 = pre-bent corner bars lapped onto straight bars | criterion | TBD: structural engineer |
| `end_clearance_m` | 4'-11" | 1.5 m |  | criterion | TBD: OCP Open Data Center Spec |
| `footing_bars_bottom` | 2 bars | 2 bars | continuous bars near the bottom, spread across the footing width | criterion | TBD: structural engineer |
| `footing_bars_top` | 1 bars | 1 bars | continuous bar near the top; also what wall anchor bolts hook under | criterion | TBD: structural engineer |
| `footing_bottom_bar_dia_m` | 5/8" | 0.016 m | #5 bar | criterion | TBD: structural engineer; #5 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `footing_bottom_bar_weight_kg_per_m` | 1.043 lb/ft | 1.552 kg/m | #5 bar | criterion | TBD: structural engineer; #5 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `footing_bottom_cover_m` | 3" | 0.076 m | cover to the bottom bars, concrete cast against earth; may be less if cast on rigid insulation | criterion | TBD: structural engineer |
| `footing_depth_m` | 2'-6" | 0.762 m | top of slab to bottom of footing; top of slab at finished grade | criterion | TBD: structural engineer |
| `footing_side_cover_m` | 3" | 0.076 m | cover from the footing's sides, cast against earth; may be less if cast against rigid insulation | criterion | TBD: structural engineer |
| `footing_top_bar_depth_m` | 6" | 0.152 m | from the footing's top surface (the top of the slab) down to the top bar's centre | criterion | TBD: structural engineer |
| `footing_top_bar_dia_m` | 5/8" | 0.016 m | #5 bar | criterion | TBD: structural engineer; #5 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `footing_top_bar_offset_m` | 6" | 0.152 m | from the outer edge of the slab and footing in to the top bar's centre; set by the anchor bolt line in the wall section, so the J-bolts hook under it | criterion | TBD: wall section and anchor bolt layout |
| `footing_top_bar_weight_kg_per_m` | 1.043 lb/ft | 1.552 kg/m | #5 bar | criterion | TBD: structural engineer; #5 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `footing_width_m` | 2'-0" | 0.61 m | width of the thickened edge, measured in from the slab edge | criterion | TBD: structural engineer |
| `frost_depth_m` | 2'-0" | 0.61 m | typical for the area | criterion | TBD: local building department |
| `hot_aisle_m` | 3'-11 1/4" | 1.2 m |  | criterion | TBD: OCP Open Data Center Spec |
| `lap_diameters` | 40 bar diameters | 40 bar diameters | lap splice length as a multiple of the bar diameter (default 40) | criterion | TBD: structural engineer, per the governing concrete code |
| `max_bar_spacing_m` | 1'-6" | 0.457 m | largest spacing allowed | criterion | TBD: structural engineer, per the governing concrete code |
| `max_racks_per_row` | 20 racks | 20 racks |  | criterion | TBD: OCP Open Data Center Spec |
| `pue` | 1.3 | 1.3 | design PUE | criterion | TBD: OCP Open Data Center Spec |
| `rack_depth_m` | 3'-11 1/4" | 1.2 m |  | criterion | TBD: OCP Open Data Center Spec |
| `rack_gap_m` | 0" | 0 m | bayed racks bolt side to side, so no gap | criterion | TBD: rack vendor |
| `rack_height_m` | 7'-2 5/8" | 2.2 m |  | criterion | TBD: OCP Open Data Center Spec |
| `rack_weight_kg` | 2,645.547 lb | 1,200 kg | loaded rack weight | criterion | TBD: OCP Open Data Center Spec |
| `rack_width_m` | 1'-11 5/8" | 0.6 m |  | criterion | TBD: OCP Open Data Center Spec |
| `rebar_stock_length_m` | 20'-0" | 6.096 m | stock bar length | criterion | TBD: rebar supplier |
| `side_clearance_m` | 4'-11" | 1.5 m |  | criterion | TBD: OCP Open Data Center Spec |
| `slab_bar_dia_m` | 1/2" | 0.013 m | #4 bar | criterion | TBD: structural engineer; #4 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `slab_bar_spacing_m` | 1'-0" | 0.305 m | target spacing each way | criterion | TBD: structural engineer |
| `slab_bar_weight_kg_per_m` | 0.668 lb/ft | 0.994 kg/m | #4 bar | criterion | TBD: structural engineer; #4 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `slab_capacity_kpa` | 250.625 psf | 12 kPa | slab rated live load (illustrative) | criterion | TBD: structural engineer |
| `slab_cover_m` | 2" | 0.051 m | concrete cover to the slab bars, from the top surface and the slab edges | criterion | TBD: structural engineer |
| `slab_thickness_m` | 8" | 0.203 m | structural slab thickness (illustrative) | criterion | TBD: structural engineer |
| `slab_tie_fraction` | 0.5 | 0.5 | share of slab bar crossings tied (every other crossing) | criterion | TBD: specification or contractor |
| `density_kw` | 40 kW/rack | 40 kW/rack |  | requirement | project requirement |
| `it_load_kw` | 10,000 kW | 10,000 kW |  | requirement | project requirement |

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

### 5. `row_length_m` = 39'-4 1/2" (12 m)

- **Formula:** `racks_per_row * rack_width_m + (racks_per_row - 1) * rack_gap_m`
- **Inputs:** `racks_per_row` = 20 racks, `rack_width_m` = 1'-11 5/8" (0.6 m), `rack_gap_m` = 0" (0 m)
- **Assumption:** gaps only between racks, none at the row ends

### 6. `hall_length_m` = 49'-2 1/2" (15 m)

- **Formula:** `row_length_m + 2 * end_clearance_m`
- **Inputs:** `row_length_m` = 39'-4 1/2" (12 m), `end_clearance_m` = 4'-11" (1.5 m)

### 7. `hall_width_m` = 116'-1 3/4" (35.4 m)

- **Formula:** `row_pairs * (2 * rack_depth_m + cold_aisle_m) + (row_pairs - 1) * hot_aisle_m + 2 * side_clearance_m`
- **Inputs:** `row_pairs` = 7, `rack_depth_m` = 3'-11 1/4" (1.2 m), `cold_aisle_m` = 3'-11 1/4" (1.2 m), `hot_aisle_m` = 3'-11 1/4" (1.2 m), `side_clearance_m` = 4'-11" (1.5 m)

### 8. `hall_area_m2` = 5,715.636 ft² (531 m²)

- **Formula:** `hall_length_m * hall_width_m`
- **Inputs:** `hall_length_m` = 49'-2 1/2" (15 m), `hall_width_m` = 116'-1 3/4" (35.4 m)

### 9. `facility_kw` = 13,000 kW

- **Formula:** `it_load_kw * pue`
- **Inputs:** `it_load_kw` = 10,000 kW, `pue` = 1.3

### 10. `floor_load_kpa` = 115.755 psf (5.542 kPa)

- **Formula:** `racks * rack_weight_kg * g_accel / newtons_per_kilonewton / hall_area_m2`
- **Inputs:** `racks` = 250 racks, `rack_weight_kg` = 2,645.547 lb (1,200 kg), `g_accel` = 32.185 ft/s² (9.81 m/s²), `newtons_per_kilonewton` = 1,000 N/kN, `hall_area_m2` = 5,715.636 ft² (531 m²)
- **Assumption:** weight spread evenly over the hall floor

### 11. `slab_bars_x` = 117 bars

- **Formula:** `ceil((hall_width_m - 2 * slab_cover_m) / slab_bar_spacing_m) + 1`
- **Inputs:** `hall_width_m` = 116'-1 3/4" (35.4 m), `slab_cover_m` = 2" (0.051 m), `slab_bar_spacing_m` = 1'-0" (0.305 m)
- **Assumption:** bars running along the hall, spread across its width; rounding up keeps spacing at or under the target

### 12. `slab_bars_y` = 50 bars

- **Formula:** `ceil((hall_length_m - 2 * slab_cover_m) / slab_bar_spacing_m) + 1`
- **Inputs:** `hall_length_m` = 49'-2 1/2" (15 m), `slab_cover_m` = 2" (0.051 m), `slab_bar_spacing_m` = 1'-0" (0.305 m)
- **Assumption:** bars running across the hall, spread along its length

### 13. `slab_bar_pitch_x_m` = 1'-0" (0.304 m)

- **Formula:** `(hall_width_m - 2 * slab_cover_m) / (slab_bars_x - 1)`
- **Inputs:** `hall_width_m` = 116'-1 3/4" (35.4 m), `slab_cover_m` = 2" (0.051 m), `slab_bars_x` = 117 bars
- **Assumption:** actual spacing of the bars that run along the hall

### 14. `slab_bar_pitch_y_m` = 1'-0" (0.304 m)

- **Formula:** `(hall_length_m - 2 * slab_cover_m) / (slab_bars_y - 1)`
- **Inputs:** `hall_length_m` = 49'-2 1/2" (15 m), `slab_cover_m` = 2" (0.051 m), `slab_bars_y` = 50 bars
- **Assumption:** actual spacing of the bars that run across the hall

### 15. `slab_bar_depth_m` = 4" (0.102 m)

- **Formula:** `slab_thickness_m / 2`
- **Inputs:** `slab_thickness_m` = 8" (0.203 m)
- **Assumption:** one mat at mid-depth, below the top of the slab

### 16. `slab_rebar_length_m` = 11509'-3 1/2" (3,508.033 m)

- **Formula:** `slab_bars_x * (hall_length_m - 2 * slab_cover_m) + slab_bars_y * (hall_width_m - 2 * slab_cover_m)`
- **Inputs:** `slab_bars_x` = 117 bars, `hall_length_m` = 49'-2 1/2" (15 m), `slab_cover_m` = 2" (0.051 m), `slab_bars_y` = 50 bars, `hall_width_m` = 116'-1 3/4" (35.4 m)
- **Assumption:** straight bars, no laps or hooks

### 17. `footing_concrete_m3` = 43.825 yd³ (33.506 m³)

- **Formula:** `(hall_length_m * hall_width_m - (hall_length_m - 2 * footing_width_m) * (hall_width_m - 2 * footing_width_m)) * (footing_depth_m - slab_thickness_m)`
- **Inputs:** `hall_length_m` = 49'-2 1/2" (15 m), `hall_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m), `footing_depth_m` = 2'-6" (0.762 m), `slab_thickness_m` = 8" (0.203 m)
- **Assumption:** the ring below the slab only; the slab itself is counted separately

### 18. `footing_rebar_length_m` = 968'-1 1/2" (295.085 m)

- **Formula:** `(footing_bars_bottom + footing_bars_top) * 2 * (hall_length_m + hall_width_m - 2 * footing_width_m)`
- **Inputs:** `footing_bars_bottom` = 2 bars, `footing_bars_top` = 1 bars, `hall_length_m` = 49'-2 1/2" (15 m), `hall_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m)
- **Assumption:** bars on the footing centreline, no laps or hooks

### 19. `slab_lap_m` = 1'-8" (0.508 m)

- **Formula:** `lap_diameters * slab_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `slab_bar_dia_m` = 1/2" (0.013 m)

### 20. `footing_bottom_lap_m` = 2'-1" (0.635 m)

- **Formula:** `lap_diameters * footing_bottom_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `footing_bottom_bar_dia_m` = 5/8" (0.016 m)

### 21. `footing_top_lap_m` = 2'-1" (0.635 m)

- **Formula:** `lap_diameters * footing_top_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `footing_top_bar_dia_m` = 5/8" (0.016 m)

### 22. `slab_piece_reach_m` = 18'-4" (5.588 m)

- **Formula:** `rebar_stock_length_m - slab_lap_m`
- **Inputs:** `rebar_stock_length_m` = 20'-0" (6.096 m), `slab_lap_m` = 1'-8" (0.508 m)
- **Assumption:** how far each added stock piece extends a bar, after its lap

### 23. `footing_bottom_piece_reach_m` = 17'-11" (5.461 m)

- **Formula:** `rebar_stock_length_m - footing_bottom_lap_m`
- **Inputs:** `rebar_stock_length_m` = 20'-0" (6.096 m), `footing_bottom_lap_m` = 2'-1" (0.635 m)

### 24. `footing_top_piece_reach_m` = 17'-11" (5.461 m)

- **Formula:** `rebar_stock_length_m - footing_top_lap_m`
- **Inputs:** `rebar_stock_length_m` = 20'-0" (6.096 m), `footing_top_lap_m` = 2'-1" (0.635 m)

### 25. `slab_bar_run_x_m` = 48'-10 1/2" (14.898 m)

- **Formula:** `hall_length_m - 2 * slab_cover_m`
- **Inputs:** `hall_length_m` = 49'-2 1/2" (15 m), `slab_cover_m` = 2" (0.051 m)
- **Assumption:** length of each bar running along the hall

### 26. `slab_bar_run_y_m` = 115'-9 3/4" (35.298 m)

- **Formula:** `hall_width_m - 2 * slab_cover_m`
- **Inputs:** `hall_width_m` = 116'-1 3/4" (35.4 m), `slab_cover_m` = 2" (0.051 m)
- **Assumption:** length of each bar running across the hall

### 27. `slab_pieces_x` = 409 pieces

- **Formula:** `ceil(slab_bars_x / 2) * max(1, ceil((slab_bar_run_x_m - slab_lap_m) / slab_piece_reach_m)) + (slab_bars_x - ceil(slab_bars_x / 2)) * max(1, ceil((slab_bar_run_x_m + slab_piece_reach_m / 2 - slab_lap_m) / slab_piece_reach_m))`
- **Inputs:** `slab_bars_x` = 117 bars, `slab_bar_run_x_m` = 48'-10 1/2" (14.898 m), `slab_lap_m` = 1'-8" (0.508 m), `slab_piece_reach_m` = 18'-4" (5.588 m)
- **Assumption:** every other bar starts half a piece earlier, so neighbouring laps don't line up; its first piece is cut short

### 28. `slab_pieces_y` = 350 pieces

- **Formula:** `ceil(slab_bars_y / 2) * max(1, ceil((slab_bar_run_y_m - slab_lap_m) / slab_piece_reach_m)) + (slab_bars_y - ceil(slab_bars_y / 2)) * max(1, ceil((slab_bar_run_y_m + slab_piece_reach_m / 2 - slab_lap_m) / slab_piece_reach_m))`
- **Inputs:** `slab_bars_y` = 50 bars, `slab_bar_run_y_m` = 115'-9 3/4" (35.298 m), `slab_lap_m` = 1'-8" (0.508 m), `slab_piece_reach_m` = 18'-4" (5.588 m)
- **Assumption:** staggered the same way as slab_pieces_x

### 29. `slab_rebar_ordered_m` = 15180'-0" (4,626.864 m)

- **Formula:** `(slab_pieces_x + slab_pieces_y) * rebar_stock_length_m`
- **Inputs:** `slab_pieces_x` = 409 pieces, `slab_pieces_y` = 350 pieces, `rebar_stock_length_m` = 20'-0" (6.096 m)
- **Assumption:** whole stock pieces; offcuts from shortened pieces are not reused

### 30. `slab_ties` = 2,925 ties

- **Formula:** `ceil(slab_bars_x * slab_bars_y * slab_tie_fraction)`
- **Inputs:** `slab_bars_x` = 117 bars, `slab_bars_y` = 50 bars, `slab_tie_fraction` = 0.5

### 31. `footing_bottom_pieces` = 38 pieces

- **Formula:** `footing_bars_bottom * ((corner_detail == 1) * ceil(2 * (hall_length_m + hall_width_m - 2 * footing_width_m) / footing_bottom_piece_reach_m) + (corner_detail == 2) * (2 * max(1, ceil((hall_length_m - footing_width_m - footing_bottom_lap_m) / footing_bottom_piece_reach_m)) + 2 * max(1, ceil((hall_width_m - footing_width_m - footing_bottom_lap_m) / footing_bottom_piece_reach_m))))`
- **Inputs:** `footing_bars_bottom` = 2 bars, `corner_detail` = 1, `hall_length_m` = 49'-2 1/2" (15 m), `hall_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m), `footing_bottom_piece_reach_m` = 17'-11" (5.461 m), `footing_bottom_lap_m` = 2'-1" (0.635 m)
- **Assumption:** bars on the footing centreline; detail 1 laps each closed loop all the way round, detail 2 laps each side separately between corner bars

### 32. `footing_top_pieces` = 19 pieces

- **Formula:** `footing_bars_top * ((corner_detail == 1) * ceil(2 * (hall_length_m + hall_width_m - 2 * footing_width_m) / footing_top_piece_reach_m) + (corner_detail == 2) * (2 * max(1, ceil((hall_length_m - footing_width_m - footing_top_lap_m) / footing_top_piece_reach_m)) + 2 * max(1, ceil((hall_width_m - footing_width_m - footing_top_lap_m) / footing_top_piece_reach_m))))`
- **Inputs:** `footing_bars_top` = 1 bars, `corner_detail` = 1, `hall_length_m` = 49'-2 1/2" (15 m), `hall_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m), `footing_top_piece_reach_m` = 17'-11" (5.461 m), `footing_top_lap_m` = 2'-1" (0.635 m)
- **Assumption:** as footing_bottom_pieces, for the top bars

### 33. `footing_corner_bars` = 4 bars

- **Formula:** `4 * (footing_bars_bottom + footing_bars_top) * (corner_detail == 2) + 4 * ((footing_bars_bottom >= 2) + (footing_bars_top >= 2)) * (corner_detail == 1)`
- **Inputs:** `footing_bars_bottom` = 2 bars, `footing_bars_top` = 1 bars, `corner_detail` = 1
- **Assumption:** detail 2: one pre-bent L bar per footing bar at each of the four corners; detail 1: where two or more bars swap inner and outer at a corner, the outermost corner position is left empty, so one L bar fills it at each corner; legs one lap long

### 34. `slab_rebar_weight_kg` = 10,140.24 lb (4,599.535 kg)

- **Formula:** `slab_rebar_ordered_m * slab_bar_weight_kg_per_m`
- **Inputs:** `slab_rebar_ordered_m` = 15180'-0" (4,626.864 m), `slab_bar_weight_kg_per_m` = 0.668 lb/ft (0.994 kg/m)
- **Assumption:** whole stock pieces as ordered

### 35. `footing_bottom_rebar_weight_kg` = 673.17 lb (305.345 kg)

- **Formula:** `footing_bars_bottom * 2 * (hall_length_m + hall_width_m - 2 * footing_width_m) * footing_bottom_bar_weight_kg_per_m`
- **Inputs:** `footing_bars_bottom` = 2 bars, `hall_length_m` = 49'-2 1/2" (15 m), `hall_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m), `footing_bottom_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m)
- **Assumption:** bars on the footing centreline, without laps

### 36. `footing_top_rebar_weight_kg` = 336.585 lb (152.672 kg)

- **Formula:** `footing_bars_top * 2 * (hall_length_m + hall_width_m - 2 * footing_width_m) * footing_top_bar_weight_kg_per_m`
- **Inputs:** `footing_bars_top` = 1 bars, `hall_length_m` = 49'-2 1/2" (15 m), `hall_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m), `footing_top_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m)
- **Assumption:** bars on the footing centreline, without laps

### 37. `rebar_total_kg` = 11,149.995 lb (5,057.553 kg)

- **Formula:** `slab_rebar_weight_kg + footing_bottom_rebar_weight_kg + footing_top_rebar_weight_kg`
- **Inputs:** `slab_rebar_weight_kg` = 10,140.24 lb (4,599.535 kg), `footing_bottom_rebar_weight_kg` = 673.17 lb (305.345 kg), `footing_top_rebar_weight_kg` = 336.585 lb (152.672 kg)
- **Assumption:** slab and perimeter footing steel; corner bars and footing laps not yet included

## Checks

| Name | Formula | PASS/FAIL | Message |
| --- | --- | --- | --- |
| `slab_ok` | `floor_load_kpa <= slab_capacity_kpa` | PASS |  |
| `slab_bar_spacing_ok` | `max(slab_bar_pitch_x_m, slab_bar_pitch_y_m) <= max_bar_spacing_m` | PASS |  |
| `slab_bar_cover_ok` | `slab_bar_depth_m - slab_bar_dia_m / 2 >= slab_cover_m` | PASS |  |
| `footing_frost_ok` | `footing_depth_m >= frost_depth_m` | PASS |  |
| `corner_detail_ok` | `corner_detail == 1 or corner_detail == 2` | PASS |  |
| `footing_top_bar_cover_ok` | `footing_top_bar_depth_m - footing_top_bar_dia_m / 2 >= slab_cover_m` | PASS |  |
| `footing_top_bar_offset_ok` | `footing_top_bar_offset_m - footing_top_bar_dia_m / 2 >= footing_side_cover_m and footing_top_bar_offset_m + footing_top_bar_dia_m / 2 <= footing_width_m - footing_side_cover_m` | PASS |  |
| `footing_top_bar_clear_ok` | `footing_depth_m - footing_bottom_cover_m - footing_top_bar_depth_m >= footing_bottom_bar_dia_m + footing_top_bar_dia_m` | PASS |  |
| `stock_covers_lap_ok` | `rebar_stock_length_m >= 2 * max(slab_lap_m, footing_bottom_lap_m, footing_top_lap_m)` | PASS |  |
