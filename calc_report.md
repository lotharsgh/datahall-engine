# Data hall calculation report

Generated 2026-12-23 by graph_engine.py.

## Inputs

| Name | Value | Internal value | Assumption | Category | Source |
| --- | --- | --- | --- | --- | --- |
| `g_accel` | 32.185 ft/s² | 9.81 m/s² |  | constant | Gravity, standard |
| `newtons_per_kilonewton` | 1,000 N/kN | 1,000 N/kN | named, so no bare 1000 hides a unit conversion inside a formula | constant | SI definition |
| `pi` | 3.142 | 3.142 | for bend arcs | constant | mathematics |
| `bend_diameters` | 6 bar diameters | 6 bar diameters | inside diameter of a bend, as a multiple of the bar diameter (corners of footing bars) | criterion | TBD: structural engineer, per the governing concrete code (6 is typical for #3 to #8) |
| `clear_height_m` | 13'-9 3/8" | 4.2 m | finished floor to ceiling | criterion | TBD: architect |
| `cold_aisle_m` | 3'-11 1/4" | 1.2 m |  | criterion | TBD: OCP Open Data Center Spec |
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
| `end_clearance_m` | 4'-11" | 1.5 m |  | criterion | TBD: OCP Open Data Center Spec |
| `footing_bar_layer_min_clear_m` | 1" | 0.025 m | least clear space between the footing's bottom and top layers of steel, so concrete flows between them | criterion | TBD: structural engineer, per the governing concrete code (1 in is the usual least clear spacing between layers) |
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
| `tie_bar_dia_m` | 3/8" | 0.01 m | #3 bar | criterion | TBD: structural engineer; #3 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `tie_bar_weight_kg_per_m` | 0.376 lb/ft | 0.56 kg/m | #3 bar | criterion | TBD: structural engineer; #3 per catalog/rebar_us.yaml (ASTM A615 nominal) |
| `tie_bend_diameters` | 4 bar diameters | 4 bar diameters | inside diameter of tie and stirrup bends and hooks, as a multiple of the tie bar diameter | criterion | TBD: structural engineer, per the governing concrete code (4 is typical for #3 to #5 ties) |
| `tie_hook_diameters` | 6 bar diameters | 6 bar diameters | straight extension past the bend of a tie hook (90 or 135 degrees), as a multiple of the tie bar diameter | criterion | TBD: structural engineer, per the governing concrete code (6 is typical for #3 to #5 ties) |
| `tie_hook_min_m` | 3" | 0.076 m | least straight extension of a 135 degree tie hook | criterion | TBD: structural engineer, per the governing concrete code |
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

### 8. `slab_length_m` = 49'-2 1/2" (15 m)

- **Formula:** `hall_length_m`
- **Inputs:** `hall_length_m` = 49'-2 1/2" (15 m)
- **Assumption:** slab edge to slab edge along the rows; the same as the hall until walls and other rooms are added

### 9. `slab_width_m` = 116'-1 3/4" (35.4 m)

- **Formula:** `hall_width_m`
- **Inputs:** `hall_width_m` = 116'-1 3/4" (35.4 m)
- **Assumption:** slab edge to slab edge across the rows; the same as the hall until walls and other rooms are added

### 10. `hall_area_m2` = 5,715.636 ft² (531 m²)

- **Formula:** `hall_length_m * hall_width_m`
- **Inputs:** `hall_length_m` = 49'-2 1/2" (15 m), `hall_width_m` = 116'-1 3/4" (35.4 m)

### 11. `facility_kw` = 13,000 kW

- **Formula:** `it_load_kw * pue`
- **Inputs:** `it_load_kw` = 10,000 kW, `pue` = 1.3

### 12. `floor_load_kpa` = 115.755 psf (5.542 kPa)

- **Formula:** `racks * rack_weight_kg * g_accel / newtons_per_kilonewton / hall_area_m2`
- **Inputs:** `racks` = 250 racks, `rack_weight_kg` = 2,645.547 lb (1,200 kg), `g_accel` = 32.185 ft/s² (9.81 m/s²), `newtons_per_kilonewton` = 1,000 N/kN, `hall_area_m2` = 5,715.636 ft² (531 m²)
- **Assumption:** weight spread evenly over the hall floor

### 13. `slab_bars_x` = 117 bars

- **Formula:** `ceil((slab_width_m - 2 * slab_cover_m) / slab_bar_spacing_m) + 1`
- **Inputs:** `slab_width_m` = 116'-1 3/4" (35.4 m), `slab_cover_m` = 2" (0.051 m), `slab_bar_spacing_m` = 1'-0" (0.305 m)
- **Assumption:** bars running along the slab, spread across its width; rounding up keeps spacing at or under the target

### 14. `slab_bars_y` = 50 bars

- **Formula:** `ceil((slab_length_m - 2 * slab_cover_m) / slab_bar_spacing_m) + 1`
- **Inputs:** `slab_length_m` = 49'-2 1/2" (15 m), `slab_cover_m` = 2" (0.051 m), `slab_bar_spacing_m` = 1'-0" (0.305 m)
- **Assumption:** bars running across the slab, spread along its length

### 15. `slab_bar_pitch_x_m` = 1'-0" (0.304 m)

- **Formula:** `(slab_width_m - 2 * slab_cover_m) / (slab_bars_x - 1)`
- **Inputs:** `slab_width_m` = 116'-1 3/4" (35.4 m), `slab_cover_m` = 2" (0.051 m), `slab_bars_x` = 117 bars
- **Assumption:** actual spacing of the bars that run along the slab

### 16. `slab_bar_pitch_y_m` = 1'-0" (0.304 m)

- **Formula:** `(slab_length_m - 2 * slab_cover_m) / (slab_bars_y - 1)`
- **Inputs:** `slab_length_m` = 49'-2 1/2" (15 m), `slab_cover_m` = 2" (0.051 m), `slab_bars_y` = 50 bars
- **Assumption:** actual spacing of the bars that run across the slab

### 17. `slab_bar_depth_m` = 4" (0.102 m)

- **Formula:** `slab_thickness_m / 2`
- **Inputs:** `slab_thickness_m` = 8" (0.203 m)
- **Assumption:** one mat at mid-depth, below the top of the slab: the line where its two layers meet, the upper bars (along x) resting on the lower ones (along y)

### 18. `slab_rebar_length_m` = 11509'-3 1/2" (3,508.033 m)

- **Formula:** `slab_bars_x * (slab_length_m - 2 * slab_cover_m) + slab_bars_y * (slab_width_m - 2 * slab_cover_m)`
- **Inputs:** `slab_bars_x` = 117 bars, `slab_length_m` = 49'-2 1/2" (15 m), `slab_cover_m` = 2" (0.051 m), `slab_bars_y` = 50 bars, `slab_width_m` = 116'-1 3/4" (35.4 m)
- **Assumption:** straight bars, no laps or hooks

### 19. `footing_concrete_m3` = 43.825 yd³ (33.506 m³)

- **Formula:** `(slab_length_m * slab_width_m - (slab_length_m - 2 * footing_width_m) * (slab_width_m - 2 * footing_width_m)) * (footing_depth_m - slab_thickness_m)`
- **Inputs:** `slab_length_m` = 49'-2 1/2" (15 m), `slab_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m), `footing_depth_m` = 2'-6" (0.762 m), `slab_thickness_m` = 8" (0.203 m)
- **Assumption:** the ring below the slab only; the slab itself is counted separately

### 20. `footing_rebar_length_m` = 968'-1 1/2" (295.085 m)

- **Formula:** `(footing_bars_bottom + footing_bars_top) * 2 * (slab_length_m + slab_width_m - 2 * footing_width_m)`
- **Inputs:** `footing_bars_bottom` = 2 bars, `footing_bars_top` = 1 bars, `slab_length_m` = 49'-2 1/2" (15 m), `slab_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m)
- **Assumption:** bars on the footing centreline, no laps or hooks

### 21. `slab_lap_m` = 1'-8" (0.508 m)

- **Formula:** `lap_diameters * slab_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `slab_bar_dia_m` = 1/2" (0.013 m)

### 22. `footing_bottom_lap_m` = 2'-1" (0.635 m)

- **Formula:** `lap_diameters * footing_bottom_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `footing_bottom_bar_dia_m` = 5/8" (0.016 m)

### 23. `footing_top_lap_m` = 2'-1" (0.635 m)

- **Formula:** `lap_diameters * footing_top_bar_dia_m`
- **Inputs:** `lap_diameters` = 40 bar diameters, `footing_top_bar_dia_m` = 5/8" (0.016 m)

### 24. `slab_piece_reach_m` = 18'-4" (5.588 m)

- **Formula:** `rebar_stock_length_m - slab_lap_m`
- **Inputs:** `rebar_stock_length_m` = 20'-0" (6.096 m), `slab_lap_m` = 1'-8" (0.508 m)
- **Assumption:** how far each added stock piece extends a bar, after its lap

### 25. `footing_bottom_piece_reach_m` = 17'-11" (5.461 m)

- **Formula:** `rebar_stock_length_m - footing_bottom_lap_m`
- **Inputs:** `rebar_stock_length_m` = 20'-0" (6.096 m), `footing_bottom_lap_m` = 2'-1" (0.635 m)

### 26. `footing_top_piece_reach_m` = 17'-11" (5.461 m)

- **Formula:** `rebar_stock_length_m - footing_top_lap_m`
- **Inputs:** `rebar_stock_length_m` = 20'-0" (6.096 m), `footing_top_lap_m` = 2'-1" (0.635 m)

### 27. `slab_bar_run_x_m` = 48'-10 1/2" (14.898 m)

- **Formula:** `slab_length_m - 2 * slab_cover_m`
- **Inputs:** `slab_length_m` = 49'-2 1/2" (15 m), `slab_cover_m` = 2" (0.051 m)
- **Assumption:** length of each bar running along the slab

### 28. `slab_bar_run_y_m` = 115'-9 3/4" (35.298 m)

- **Formula:** `slab_width_m - 2 * slab_cover_m`
- **Inputs:** `slab_width_m` = 116'-1 3/4" (35.4 m), `slab_cover_m` = 2" (0.051 m)
- **Assumption:** length of each bar running across the slab

### 29. `slab_pieces_x` = 409 pieces

- **Formula:** `ceil(slab_bars_x / 2) * max(1, ceil((slab_bar_run_x_m - slab_lap_m) / slab_piece_reach_m)) + (slab_bars_x - ceil(slab_bars_x / 2)) * max(1, ceil((slab_bar_run_x_m + slab_piece_reach_m / 2 - slab_lap_m) / slab_piece_reach_m))`
- **Inputs:** `slab_bars_x` = 117 bars, `slab_bar_run_x_m` = 48'-10 1/2" (14.898 m), `slab_lap_m` = 1'-8" (0.508 m), `slab_piece_reach_m` = 18'-4" (5.588 m)
- **Assumption:** every other bar starts half a piece earlier, so neighbouring laps don't line up; its first piece is cut short

### 30. `slab_pieces_y` = 350 pieces

- **Formula:** `ceil(slab_bars_y / 2) * max(1, ceil((slab_bar_run_y_m - slab_lap_m) / slab_piece_reach_m)) + (slab_bars_y - ceil(slab_bars_y / 2)) * max(1, ceil((slab_bar_run_y_m + slab_piece_reach_m / 2 - slab_lap_m) / slab_piece_reach_m))`
- **Inputs:** `slab_bars_y` = 50 bars, `slab_bar_run_y_m` = 115'-9 3/4" (35.298 m), `slab_lap_m` = 1'-8" (0.508 m), `slab_piece_reach_m` = 18'-4" (5.588 m)
- **Assumption:** staggered the same way as slab_pieces_x

### 31. `slab_rebar_ordered_m` = 15180'-0" (4,626.864 m)

- **Formula:** `(slab_pieces_x + slab_pieces_y) * rebar_stock_length_m`
- **Inputs:** `slab_pieces_x` = 409 pieces, `slab_pieces_y` = 350 pieces, `rebar_stock_length_m` = 20'-0" (6.096 m)
- **Assumption:** whole stock pieces; offcuts from shortened pieces are not reused

### 32. `slab_ties` = 2,925 ties

- **Formula:** `ceil(slab_bars_x * slab_bars_y * slab_tie_fraction)`
- **Inputs:** `slab_bars_x` = 117 bars, `slab_bars_y` = 50 bars, `slab_tie_fraction` = 0.5

### 33. `footing_bottom_pieces` = 40 pieces

- **Formula:** `footing_bars_bottom * (2 * max(1, ceil((slab_length_m - footing_width_m - footing_bottom_lap_m) / footing_bottom_piece_reach_m)) + 2 * max(1, ceil((slab_width_m - footing_width_m - footing_bottom_lap_m) / footing_bottom_piece_reach_m)))`
- **Inputs:** `footing_bars_bottom` = 2 bars, `slab_length_m` = 49'-2 1/2" (15 m), `footing_width_m` = 2'-0" (0.61 m), `footing_bottom_lap_m` = 2'-1" (0.635 m), `footing_bottom_piece_reach_m` = 17'-11" (5.461 m), `slab_width_m` = 116'-1 3/4" (35.4 m)
- **Assumption:** bars on the footing centreline; each side's bar is lapped separately along its run, the corners being made by the corner detail

### 34. `footing_top_pieces` = 20 pieces

- **Formula:** `footing_bars_top * (2 * max(1, ceil((slab_length_m - footing_width_m - footing_top_lap_m) / footing_top_piece_reach_m)) + 2 * max(1, ceil((slab_width_m - footing_width_m - footing_top_lap_m) / footing_top_piece_reach_m)))`
- **Inputs:** `footing_bars_top` = 1 bars, `slab_length_m` = 49'-2 1/2" (15 m), `footing_width_m` = 2'-0" (0.61 m), `footing_top_lap_m` = 2'-1" (0.635 m), `footing_top_piece_reach_m` = 17'-11" (5.461 m), `slab_width_m` = 116'-1 3/4" (35.4 m)
- **Assumption:** as footing_bottom_pieces, for the top bars

### 35. `footing_bottom_corner_lap_m` = 2'-7 1/4" (0.794 m)

- **Formula:** `corner_lap_diameters * footing_bottom_bar_dia_m`
- **Inputs:** `corner_lap_diameters` = 50 bar diameters, `footing_bottom_bar_dia_m` = 5/8" (0.016 m)

### 36. `footing_top_corner_lap_m` = 2'-7 1/4" (0.794 m)

- **Formula:** `corner_lap_diameters * footing_top_bar_dia_m`
- **Inputs:** `corner_lap_diameters` = 50 bar diameters, `footing_top_bar_dia_m` = 5/8" (0.016 m)

### 37. `footing_bottom_corner_bars` = 4 bars

- **Formula:** `4 * ((corner_detail == 1) * (footing_bars_bottom >= 1) + (corner_detail == 3) * (2 * (footing_bars_bottom >= 2) + (footing_bars_bottom == 1)))`
- **Inputs:** `corner_detail` = 1, `footing_bars_bottom` = 2 bars
- **Assumption:** bars added at the four corners for the bottom layer: L clamp, one L bar; overlap clamp, none (the bars themselves turn); U clamp, two U bars, or an L bar for a single bar

### 38. `footing_top_corner_bars` = 4 bars

- **Formula:** `4 * ((corner_detail == 1) * (footing_bars_top >= 1) + (corner_detail == 3) * (2 * (footing_bars_top >= 2) + (footing_bars_top == 1)))`
- **Inputs:** `corner_detail` = 1, `footing_bars_top` = 1 bars
- **Assumption:** as footing_bottom_corner_bars, for the top layer

### 39. `footing_corner_bars` = 8 bars

- **Formula:** `footing_bottom_corner_bars + footing_top_corner_bars`
- **Inputs:** `footing_bottom_corner_bars` = 4 bars, `footing_top_corner_bars` = 4 bars

### 40. `footing_bottom_corner_bar_m` = 5'-2 1/2" (1.587 m)

- **Formula:** `2 * footing_bottom_corner_lap_m + (corner_detail == 3) * (footing_bars_bottom >= 2) * (footing_width_m - 2 * footing_side_cover_m)`
- **Inputs:** `footing_bottom_corner_lap_m` = 2'-7 1/4" (0.794 m), `corner_detail` = 1, `footing_bars_bottom` = 2 bars, `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m)
- **Assumption:** one added corner bar: an L bar's two legs, one corner lap each; a U bar's two legs plus its closed end across the footing between the side covers

### 41. `footing_top_corner_bar_m` = 5'-2 1/2" (1.587 m)

- **Formula:** `2 * footing_top_corner_lap_m + (corner_detail == 3) * (footing_bars_top >= 2) * (footing_width_m - 2 * footing_side_cover_m)`
- **Inputs:** `footing_top_corner_lap_m` = 2'-7 1/4" (0.794 m), `corner_detail` = 1, `footing_bars_top` = 1 bars, `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m)
- **Assumption:** as footing_bottom_corner_bar_m, for the top layer

### 42. `footing_bottom_turned_ends` = 8 bars

- **Formula:** `4 * ((corner_detail == 1) * 2 * max(0, footing_bars_bottom - 1) + (corner_detail == 2) * max(0, 2 * footing_bars_bottom - 1))`
- **Inputs:** `corner_detail` = 1, `footing_bars_bottom` = 2 bars
- **Assumption:** run ends turned round a corner to lap the other side's bars, a corner lap long: L clamp, each inner bar on both sides; overlap clamp, one outer bar plus each inner bar on both sides; U clamp, none

### 43. `footing_top_turned_ends` = 0 bars

- **Formula:** `4 * ((corner_detail == 1) * 2 * max(0, footing_bars_top - 1) + (corner_detail == 2) * max(0, 2 * footing_bars_top - 1))`
- **Inputs:** `corner_detail` = 1, `footing_bars_top` = 1 bars
- **Assumption:** as footing_bottom_turned_ends, for the top layer

### 44. `footing_bottom_corner_steel_m` = 41'-8" (12.7 m)

- **Formula:** `footing_bottom_corner_bars * footing_bottom_corner_bar_m + footing_bottom_turned_ends * footing_bottom_corner_lap_m`
- **Inputs:** `footing_bottom_corner_bars` = 4 bars, `footing_bottom_corner_bar_m` = 5'-2 1/2" (1.587 m), `footing_bottom_turned_ends` = 8 bars, `footing_bottom_corner_lap_m` = 2'-7 1/4" (0.794 m)
- **Assumption:** steel added at the corners for the bottom layer; straight runs are counted on the centreline elsewhere

### 45. `footing_top_corner_steel_m` = 20'-10" (6.35 m)

- **Formula:** `footing_top_corner_bars * footing_top_corner_bar_m + footing_top_turned_ends * footing_top_corner_lap_m`
- **Inputs:** `footing_top_corner_bars` = 4 bars, `footing_top_corner_bar_m` = 5'-2 1/2" (1.587 m), `footing_top_turned_ends` = 0 bars, `footing_top_corner_lap_m` = 2'-7 1/4" (0.794 m)
- **Assumption:** as footing_bottom_corner_steel_m, for the top layer

### 46. `footing_corner_steel_kg` = 65.188 lb (29.569 kg)

- **Formula:** `footing_bottom_corner_steel_m * footing_bottom_bar_weight_kg_per_m + footing_top_corner_steel_m * footing_top_bar_weight_kg_per_m`
- **Inputs:** `footing_bottom_corner_steel_m` = 41'-8" (12.7 m), `footing_bottom_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m), `footing_top_corner_steel_m` = 20'-10" (6.35 m), `footing_top_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m)

### 47. `corner_ties_x_inside` = 2 ties

- **Formula:** `min(corner_ties_x_count, max(0, ceil((footing_width_m - corner_ties_x_start_m) / corner_ties_x_spacing_m)))`
- **Inputs:** `corner_ties_x_count` = 5 ties, `footing_width_m` = 2'-0" (0.61 m), `corner_ties_x_start_m` = 4" (0.102 m), `corner_ties_x_spacing_m` = 11" (0.279 m)
- **Assumption:** x-side ties that fall inside the corner square (nearer the outer edge than the footing width)

### 48. `corner_ties_x_first_out_m` = 2'-2" (0.66 m)

- **Formula:** `corner_ties_x_start_m + corner_ties_x_inside * corner_ties_x_spacing_m`
- **Inputs:** `corner_ties_x_start_m` = 4" (0.102 m), `corner_ties_x_inside` = 2 ties, `corner_ties_x_spacing_m` = 11" (0.279 m)
- **Assumption:** from the outer edge to the first x-side tie beyond the corner square

### 49. `corner_ties_y_start_used_m` = 2'-2" (0.66 m)

- **Formula:** `corner_ties_y_mirror_flag * corner_ties_x_first_out_m + (1 - corner_ties_y_mirror_flag) * corner_ties_y_start_m`
- **Inputs:** `corner_ties_y_mirror_flag` = 1, `corner_ties_x_first_out_m` = 2'-2" (0.66 m), `corner_ties_y_start_m` = 2'-2" (0.66 m)
- **Assumption:** the y sides' first tie; mirrors the x sides' first tie past the corner square unless the y sides have their own

### 50. `corner_ties_y_spacing_used_m` = 11" (0.279 m)

- **Formula:** `corner_ties_y_mirror_flag * corner_ties_x_spacing_m + (1 - corner_ties_y_mirror_flag) * corner_ties_y_spacing_m`
- **Inputs:** `corner_ties_y_mirror_flag` = 1, `corner_ties_x_spacing_m` = 11" (0.279 m), `corner_ties_y_spacing_m` = 10" (0.254 m)

### 51. `corner_ties_y_count_used` = 3 ties

- **Formula:** `corner_ties_y_mirror_flag * (corner_ties_x_count - corner_ties_x_inside) + (1 - corner_ties_y_mirror_flag) * corner_ties_y_count`
- **Inputs:** `corner_ties_y_mirror_flag` = 1, `corner_ties_x_count` = 5 ties, `corner_ties_x_inside` = 2 ties, `corner_ties_y_count` = 3 ties

### 52. `footing_bottom_bar_first_m` = 3" (0.076 m)

- **Formula:** `(footing_bars_bottom >= 2) * footing_side_cover_m + (footing_bars_bottom == 1) * footing_width_m / 2`
- **Inputs:** `footing_bars_bottom` = 2 bars, `footing_side_cover_m` = 3" (0.076 m), `footing_width_m` = 2'-0" (0.61 m)
- **Assumption:** from the footing's outer edge to the first bottom bar's centre; a single bar sits mid-width

### 53. `footing_bottom_bar_pitch_m` = 1'-6" (0.457 m)

- **Formula:** `(footing_width_m - 2 * footing_side_cover_m) / max(1, footing_bars_bottom - 1)`
- **Inputs:** `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m), `footing_bars_bottom` = 2 bars
- **Assumption:** bottom bars spread evenly between the side covers

### 54. `footing_top_bar_pitch_m` = 1'-3" (0.381 m)

- **Formula:** `(footing_width_m - footing_side_cover_m - footing_top_bar_offset_m) / max(1, footing_bars_top - 1)`
- **Inputs:** `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m), `footing_top_bar_offset_m` = 6" (0.152 m), `footing_bars_top` = 1 bars
- **Assumption:** top bars spread evenly from the anchor bolt line to the inner side cover

### 55. `footing_ties` = 32 ties

- **Formula:** `4 * (corner_ties_x_count + corner_ties_y_count_used)`
- **Inputs:** `corner_ties_x_count` = 5 ties, `corner_ties_y_count_used` = 3 ties
- **Assumption:** ties at the four corners only, for now

### 56. `tie_bend_radius_m` = 7/8" (0.024 m)

- **Formula:** `(tie_bend_diameters + 1) * tie_bar_dia_m / 2`
- **Inputs:** `tie_bend_diameters` = 4 bar diameters, `tie_bar_dia_m` = 3/8" (0.01 m)
- **Assumption:** radius of a tie bend to the bar's centreline

### 57. `tie_hook_135_ext_m` = 3" (0.076 m)

- **Formula:** `max(tie_hook_diameters * tie_bar_dia_m, tie_hook_min_m)`
- **Inputs:** `tie_hook_diameters` = 6 bar diameters, `tie_bar_dia_m` = 3/8" (0.01 m), `tie_hook_min_m` = 3" (0.076 m)
- **Assumption:** straight tail of a 135 degree hook, into the core

### 58. `tie_hook_90_ext_m` = 2 1/4" (0.057 m)

- **Formula:** `tie_hook_diameters * tie_bar_dia_m`
- **Inputs:** `tie_hook_diameters` = 6 bar diameters, `tie_bar_dia_m` = 3/8" (0.01 m)
- **Assumption:** straight tail of a 90 degree hook

### 59. `tie_hook_135_m` = 5 1/4" (0.132 m)

- **Formula:** `0.75 * pi * tie_bend_radius_m + tie_hook_135_ext_m`
- **Inputs:** `pi` = 3.142, `tie_bend_radius_m` = 7/8" (0.024 m), `tie_hook_135_ext_m` = 3" (0.076 m)
- **Assumption:** steel in one 135 degree hook past the corner it wraps; the bend on the centreline plus the tail

### 60. `tie_hook_90_m` = 3 3/4" (0.095 m)

- **Formula:** `0.5 * pi * tie_bend_radius_m + tie_hook_90_ext_m`
- **Inputs:** `pi` = 3.142, `tie_bend_radius_m` = 7/8" (0.024 m), `tie_hook_90_ext_m` = 2 1/4" (0.057 m)
- **Assumption:** steel in one 90 degree hook past the corner it wraps

### 61. `footing_tie_width_m` = 1'-7" (0.483 m)

- **Formula:** `footing_width_m - 2 * footing_side_cover_m + max(footing_bottom_bar_dia_m, footing_top_bar_dia_m) + tie_bar_dia_m`
- **Inputs:** `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m), `footing_bottom_bar_dia_m` = 5/8" (0.016 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m)
- **Assumption:** across a loop, U stirrup or cap tie on the tie's centreline, wrapped tight round the outside of the bars (bottom bars at the side covers)

### 62. `corner_tie_levels_used` = 1

- **Formula:** `1 + (corner_tie_levels == 2) * (footing_bars_top >= 2)`
- **Inputs:** `corner_tie_levels` = 2, `footing_bars_top` = 1 bars
- **Assumption:** straight cross bars at the top level only when there are two or more top bars to hold them; across a single top bar a straight tie would pivot on its wire tie and could stick up into the slab

### 63. `corner_tie_over_top_flag` = 1

- **Formula:** `(corner_tie_type == 1) + (corner_tie_type == 3) + (corner_tie_type == 2) * (corner_tie_levels_used == 2) * corner_tie_on_top_flag`
- **Inputs:** `corner_tie_type` = 1, `corner_tie_levels_used` = 1, `corner_tie_on_top_flag` = 1
- **Assumption:** 1 when a corner tie passes over the footing top bars: a loop, a cap tie, or straight ties on top of both levels; 0 otherwise

### 64. `footing_top_bar_depth_used_m` = 6" (0.152 m)

- **Formula:** `max(footing_top_bar_depth_m, slab_bar_depth_m + slab_bar_dia_m + 1.5 * footing_top_bar_dia_m + tie_bar_dia_m * corner_tie_over_top_flag)`
- **Inputs:** `footing_top_bar_depth_m` = 6" (0.152 m), `slab_bar_depth_m` = 4" (0.102 m), `slab_bar_dia_m` = 1/2" (0.013 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m), `corner_tie_over_top_flag` = 1
- **Assumption:** the set depth, or deeper when that is what it takes for the highest footing steel (the y-side top bars, a diameter over the x-side ones, or a tie over them) to sit under the slab mat, touching it as crossing bars do; any bar size then fits without footing steel running through the mat

### 65. `footing_tie_height_m` = 1'-10 5/8" (0.575 m)

- **Formula:** `footing_depth_m - footing_bottom_cover_m - footing_top_bar_depth_used_m + footing_bottom_bar_dia_m / 2 + 1.5 * footing_top_bar_dia_m + tie_bar_dia_m`
- **Inputs:** `footing_depth_m` = 2'-6" (0.762 m), `footing_bottom_cover_m` = 3" (0.076 m), `footing_top_bar_depth_used_m` = 6" (0.152 m), `footing_bottom_bar_dia_m` = 5/8" (0.016 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m)
- **Assumption:** up a loop or U stirrup on the tie's centreline, from under the bottom bars to over the top bars at the depth used (the y-side ones a diameter higher)

### 66. `tie_loop_m` = 7'-9 5/8" (2.379 m)

- **Formula:** `2 * (footing_tie_width_m + footing_tie_height_m) + 2 * tie_hook_135_m`
- **Inputs:** `footing_tie_width_m` = 1'-7" (0.483 m), `footing_tie_height_m` = 1'-10 5/8" (0.575 m), `tie_hook_135_m` = 5 1/4" (0.132 m)
- **Assumption:** one closed stirrup, cut length; sharp-corner centreline plus its two 135 degree hooks, the bends at the other corners not deducted

### 67. `tie_u_m` = 6'-2 5/8" (1.897 m)

- **Formula:** `footing_tie_width_m + 2 * footing_tie_height_m + 2 * tie_hook_135_m`
- **Inputs:** `footing_tie_width_m` = 1'-7" (0.483 m), `footing_tie_height_m` = 1'-10 5/8" (0.575 m), `tie_hook_135_m` = 5 1/4" (0.132 m)
- **Assumption:** one open U stirrup, cut length; bottom and both sides, a 135 degree hook round each top corner bar

### 68. `tie_cap_m` = 2'-3 7/8" (0.709 m)

- **Formula:** `footing_tie_width_m + tie_hook_135_m + tie_hook_90_m`
- **Inputs:** `footing_tie_width_m` = 1'-7" (0.483 m), `tie_hook_135_m` = 5 1/4" (0.132 m), `tie_hook_90_m` = 3 3/4" (0.095 m)
- **Assumption:** one cap tie across the top of a U stirrup, cut length; a 135 degree hook at one end and a 90 degree hook at the other (alternated from tie to tie on site)

### 69. `tie_straight_m` = 1'-6" (0.457 m)

- **Formula:** `footing_width_m - 2 * footing_side_cover_m`
- **Inputs:** `footing_width_m` = 2'-0" (0.61 m), `footing_side_cover_m` = 3" (0.076 m)
- **Assumption:** one straight cross tie between the side covers, without hooks

### 70. `tie_loops` = 32 ties

- **Formula:** `(corner_tie_type == 1) * footing_ties`
- **Inputs:** `corner_tie_type` = 1, `footing_ties` = 32 ties

### 71. `tie_straights` = 0 ties

- **Formula:** `(corner_tie_type == 2) * corner_tie_levels_used * footing_ties`
- **Inputs:** `corner_tie_type` = 1, `corner_tie_levels_used` = 1, `footing_ties` = 32 ties
- **Assumption:** one straight bar per level used at each tie position

### 72. `tie_us` = 0 ties

- **Formula:** `(corner_tie_type == 3) * footing_ties`
- **Inputs:** `corner_tie_type` = 1, `footing_ties` = 32 ties

### 73. `tie_caps` = 0 ties

- **Formula:** `(corner_tie_type == 3) * footing_ties`
- **Inputs:** `corner_tie_type` = 1, `footing_ties` = 32 ties

### 74. `footing_tie_length_m` = 7'-9 5/8" (2.379 m)

- **Formula:** `(corner_tie_type == 1) * tie_loop_m + (corner_tie_type == 2) * corner_tie_levels_used * tie_straight_m + (corner_tie_type == 3) * (tie_u_m + tie_cap_m)`
- **Inputs:** `corner_tie_type` = 1, `tie_loop_m` = 7'-9 5/8" (2.379 m), `corner_tie_levels_used` = 1, `tie_straight_m` = 1'-6" (0.457 m), `tie_u_m` = 6'-2 5/8" (1.897 m), `tie_cap_m` = 2'-3 7/8" (0.709 m)
- **Assumption:** cut length of the steel at one tie position: a closed stirrup, a straight bar at each level used, or a U stirrup plus its cap tie

### 75. `footing_steel_top_depth_m` = 4 5/8" (0.119 m)

- **Formula:** `footing_top_bar_depth_used_m - 1.5 * footing_top_bar_dia_m - tie_bar_dia_m * corner_tie_over_top_flag`
- **Inputs:** `footing_top_bar_depth_used_m` = 6" (0.152 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m), `corner_tie_over_top_flag` = 1
- **Assumption:** depth below the top of the slab to the highest footing steel

### 76. `footing_bar_layers_clear_m` = 1'-7 3/4" (0.502 m)

- **Formula:** `footing_depth_m - footing_bottom_cover_m - footing_top_bar_depth_used_m - 1.5 * footing_bottom_bar_dia_m - footing_top_bar_dia_m / 2 - tie_bar_dia_m * (corner_tie_type == 2) * (corner_tie_on_top_flag + (corner_tie_levels_used == 2) * (1 - corner_tie_on_top_flag))`
- **Inputs:** `footing_depth_m` = 2'-6" (0.762 m), `footing_bottom_cover_m` = 3" (0.076 m), `footing_top_bar_depth_used_m` = 6" (0.152 m), `footing_bottom_bar_dia_m` = 5/8" (0.016 m), `footing_top_bar_dia_m` = 5/8" (0.016 m), `tie_bar_dia_m` = 3/8" (0.01 m), `corner_tie_type` = 1, `corner_tie_on_top_flag` = 1, `corner_tie_levels_used` = 1
- **Assumption:** clear space between the footing's bottom steel (the y-side bottom bars, a diameter over the x-side ones, plus straight ties on top of them) and its top steel (the x-side top bars, plus straight ties under them)

### 77. `slab_pieces` = 759 pieces

- **Formula:** `slab_pieces_x + slab_pieces_y`
- **Inputs:** `slab_pieces_x` = 409 pieces, `slab_pieces_y` = 350 pieces

### 78. `footing_tie_weight_kg` = 93.918 lb (42.6 kg)

- **Formula:** `footing_ties * footing_tie_length_m * tie_bar_weight_kg_per_m`
- **Inputs:** `footing_ties` = 32 ties, `footing_tie_length_m` = 7'-9 5/8" (2.379 m), `tie_bar_weight_kg_per_m` = 0.376 lb/ft (0.56 kg/m)

### 79. `slab_rebar_weight_kg` = 10,140.24 lb (4,599.535 kg)

- **Formula:** `slab_rebar_ordered_m * slab_bar_weight_kg_per_m`
- **Inputs:** `slab_rebar_ordered_m` = 15180'-0" (4,626.864 m), `slab_bar_weight_kg_per_m` = 0.668 lb/ft (0.994 kg/m)
- **Assumption:** whole stock pieces as ordered

### 80. `footing_bottom_rebar_weight_kg` = 673.17 lb (305.345 kg)

- **Formula:** `footing_bars_bottom * 2 * (slab_length_m + slab_width_m - 2 * footing_width_m) * footing_bottom_bar_weight_kg_per_m`
- **Inputs:** `footing_bars_bottom` = 2 bars, `slab_length_m` = 49'-2 1/2" (15 m), `slab_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m), `footing_bottom_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m)
- **Assumption:** bars on the footing centreline, without laps

### 81. `footing_top_rebar_weight_kg` = 336.585 lb (152.672 kg)

- **Formula:** `footing_bars_top * 2 * (slab_length_m + slab_width_m - 2 * footing_width_m) * footing_top_bar_weight_kg_per_m`
- **Inputs:** `footing_bars_top` = 1 bars, `slab_length_m` = 49'-2 1/2" (15 m), `slab_width_m` = 116'-1 3/4" (35.4 m), `footing_width_m` = 2'-0" (0.61 m), `footing_top_bar_weight_kg_per_m` = 1.043 lb/ft (1.552 kg/m)
- **Assumption:** bars on the footing centreline, without laps

### 82. `rebar_total_kg` = 11,309.101 lb (5,129.722 kg)

- **Formula:** `slab_rebar_weight_kg + footing_bottom_rebar_weight_kg + footing_top_rebar_weight_kg + footing_corner_steel_kg + footing_tie_weight_kg`
- **Inputs:** `slab_rebar_weight_kg` = 10,140.24 lb (4,599.535 kg), `footing_bottom_rebar_weight_kg` = 673.17 lb (305.345 kg), `footing_top_rebar_weight_kg` = 336.585 lb (152.672 kg), `footing_corner_steel_kg` = 65.188 lb (29.569 kg), `footing_tie_weight_kg` = 93.918 lb (42.6 kg)
- **Assumption:** slab, perimeter footing, corner steel and corner ties; laps along the footing's straight runs not yet included

## Checks

| Name | Formula | PASS/FAIL | Message |
| --- | --- | --- | --- |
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

## Bar list

Pieces to order and bend, by mark. Straight bars are ordered in stock lengths and cut to fit, so this is more steel than the bars in place (`rebar_total_kg`).

| Mark | Size | Shape | Length | Count | Total length | Weight | Note |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S1 | #4 | straight | 20'-0" | 759 | 15180'-0" | 10,140.24 lb | slab mat, stock lengths; the staggered bars' first pieces are cut short on site |
| F1 | #5 | straight | 20'-0" | 40 | 800'-0" | 834.4 lb | footing bottom runs, stock lengths cut to fit |
| F2 | #5 | straight | 20'-0" | 20 | 400'-0" | 417.2 lb | footing top runs, stock lengths cut to fit |
| C1 | #5 | corner bar: L, or U for the U clamp | 5'-2 1/2" | 4 | 20'-10" | 21.729 lb | bottom layer, per corner_detail |
| C2 | #5 | corner bar: L, or U for the U clamp | 5'-2 1/2" | 4 | 20'-10" | 21.729 lb | top layer, per corner_detail |
| E1 | #5 | turned end | 2'-7 1/4" | 8 | 20'-10" | 21.729 lb | the extra leg bent on a bottom run's end piece at a corner; the piece itself is in F1 |
| T1 | #3 | closed stirrup, two 135° hooks | 7'-9 5/8" | 32 | 249'-9 3/8" | 93.918 lb | corner ties |
| **Total** | | | | 867 | | **11,550.945 lb** | |
