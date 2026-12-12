# Data hall calculation report

Generated 2026-12-11 by graph_engine.py.

## Inputs

| Name | Value | Units | Assumption | Category | Source |
| --- | --- | --- | --- | --- | --- |
| `g_accel` | 9.81 | m/s² |  | constant | Gravity, standard |
| `area_per_rack_m2` | 3 | m²/rack | including aisles (illustrative) | criterion | Rule of thumb (illustrative) |
| `pue` | 1.3 | - | design PUE | criterion | TBD: OCP Open Data Center Spec |
| `rack_weight_kg` | 1,200 | kg | loaded rack weight | criterion | TBD: OCP Open Data Center Spec |
| `slab_capacity_kpa` | 12 | kPa | slab rated live load (illustrative) | criterion | TBD: structural engineer |
| `density_kw` | 40 | kW/rack |  | requirement | project requirement |
| `it_load_kw` | 10,000 | kW |  | requirement | project requirement |

## Calculations

### 1. `racks` = 250 racks

- **Formula:** `ceil(it_load_kw / density_kw)`
- **Inputs:** `it_load_kw` = 10,000 kW, `density_kw` = 40 kW/rack

### 2. `hall_area_m2` = 750 m²

- **Formula:** `racks * area_per_rack_m2`
- **Inputs:** `racks` = 250 racks, `area_per_rack_m2` = 3 m²/rack

### 3. `facility_kw` = 13,000 kW

- **Formula:** `it_load_kw * pue`
- **Inputs:** `it_load_kw` = 10,000 kW, `pue` = 1.3

### 4. `floor_load_kpa` = 3.924 kPa

- **Formula:** `racks * rack_weight_kg * g_accel / 1000 / hall_area_m2`
- **Inputs:** `racks` = 250 racks, `rack_weight_kg` = 1,200 kg, `g_accel` = 9.81 m/s², `hall_area_m2` = 750 m²
- **Assumption:** weight spread evenly over the hall floor

## Checks

| Name | Formula | PASS/FAIL | Message |
| --- | --- | --- | --- |
| `slab_ok` | `floor_load_kpa <= slab_capacity_kpa` | PASS |  |
