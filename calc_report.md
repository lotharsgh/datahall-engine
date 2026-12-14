# Data hall calculation report

Generated 2026-12-13 by graph_engine.py.

## Inputs

| Name | Value | Units | Assumption | Category | Source |
| --- | --- | --- | --- | --- | --- |
| `g_accel` | 9.81 | m/s² |  | constant | Gravity, standard |
| `clear_height_m` | 4.2 | m | finished floor to ceiling | criterion | TBD: architect |
| `cold_aisle_m` | 1.2 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `end_clearance_m` | 1.5 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `hot_aisle_m` | 1.2 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `max_racks_per_row` | 20 | racks |  | criterion | TBD: OCP Open Data Center Spec |
| `pue` | 1.3 | - | design PUE | criterion | TBD: OCP Open Data Center Spec |
| `rack_depth_m` | 1.2 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `rack_gap_m` | 0 | m | bayed racks bolt side to side, so no gap | criterion | TBD: rack vendor |
| `rack_height_m` | 2.2 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `rack_weight_kg` | 1,200 | kg | loaded rack weight | criterion | TBD: OCP Open Data Center Spec |
| `rack_width_m` | 0.6 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `side_clearance_m` | 1.5 | m |  | criterion | TBD: OCP Open Data Center Spec |
| `slab_capacity_kpa` | 12 | kPa | slab rated live load (illustrative) | criterion | TBD: structural engineer |
| `slab_thickness_m` | 0.2 | m | structural slab thickness (illustrative) | criterion | TBD: structural engineer |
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

## Checks

| Name | Formula | PASS/FAIL | Message |
| --- | --- | --- | --- |
| `slab_ok` | `floor_load_kpa <= slab_capacity_kpa` | PASS |  |
