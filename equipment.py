"""What there is to choose from: equipment catalogs, one file for each kind in catalog/equipment/.

An engine's rules say which catalog each kind of unit comes from. A project may name the unit it wants;
otherwise the smallest one that does the job with a sensible number of units is taken.
"""
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from units import read_yaml, to_internal

FOLDER = Path(__file__).parent / "catalog" / "equipment"
RATED = {"kW": "kw", "kVA": "kva", "A": "a", "m³/s": "flow_m3_per_s"}             # what a catalog rates its units in -> how the rules name it
TINY = 1e-9


class _Listed(BaseModel):
    """One line of a catalog. Its amounts carry units, as in the rule files."""
    model_config = ConfigDict(extra="forbid")
    unit: str = Field(min_length=1)
    maker: str = Field(min_length=1)
    rating: str
    length: str                                      # as it stands: see the catalog's first line
    width: str
    height: str
    weight: str | None = None
    power: str | None = None                         # what it draws at its rating
    minutes: float | None = Field(default=None, gt=0)      # how long it gives its rating, for a battery
    liquid_share: float | None = Field(default=None, ge=0, le=1)      # the part of a rack's heat that liquid takes
    ready_seconds: float | None = Field(default=None, gt=0)           # a generator, from its start signal to taking load
    starts: int | None = Field(default=None, ge=1)                    # how many times it tries
    crank_seconds: float | None = Field(default=None, gt=0)           # each time
    rest_seconds: float | None = Field(default=None, gt=0)            # and between
    fuel_half: str | None = None                                      # what it burns in an hour at half its rating, such as "103 gal"
    fuel_three_quarters: str | None = None
    fuel_full: str | None = None
    coldest_water: float | None = None               # °F: its rating holds for water no colder than this
    assumption: str = ""
    source: str = Field(min_length=1)


class _Catalog(BaseModel):
    """One catalog file."""
    model_config = ConfigDict(extra="forbid")
    catalog: str
    rated_in: str
    units: list[_Listed] = Field(min_length=1)

    @model_validator(mode="after")
    def _sound(self):
        """A rating we know how to read, and each unit once."""
        if self.rated_in not in RATED:
            raise ValueError(f"rated_in: '{self.rated_in}' is not one of {', '.join(RATED)}")
        names = [u.unit for u in self.units]
        twice = next((n for n in names if names.count(n) > 1), None)
        if twice:
            raise ValueError(f"'{twice}' is there twice")
        return self


@dataclass(frozen=True)
class Unit:
    """One unit from a catalog, in the engine's internal units."""
    name: str
    maker: str
    rating: float
    values: dict                                     # {"kw": 1000.0, "length_m": 8.2, ...}, as the rules name them after the kind
    units: dict                                      # the same names -> their units
    source: str
    assumption: str
    coldest_water: float | None = None               # °F

    @property
    def title(self):
        """What to call it: its maker and name."""
        return self.name if self.maker == "TBD" or self.name.startswith(self.maker) else f"{self.maker} {self.name}"


@lru_cache(maxsize=None)
def catalog(name, folder=FOLDER):
    """One catalog's units, smallest rating first.

    Raises:
        ValueError: If there is no such catalog, or it is wrong, naming what.
    """
    path = Path(folder) / f"{name}.yaml"
    if path not in sorted(Path(folder).glob("*.yaml")):
        raise ValueError(f"there is no catalog '{name}' in catalog/equipment/")
    try:
        data = _Catalog.model_validate(read_yaml(path) or {})
        found = [_unit(u, data.rated_in) for u in data.units]
    except (ValidationError, ValueError) as e:
        raise ValueError(f"catalog/equipment/{path.name}: {e}") from e
    return tuple(sorted(found, key=lambda u: u.rating))


def _unit(listed, rated_in):
    """A catalog line as a Unit."""
    amounts = {RATED[rated_in]: (listed.rating, rated_in), "length_m": (listed.length, "m"), "width_m": (listed.width, "m"), "height_m": (listed.height, "m")}
    amounts |= {"weight_kg": (listed.weight, "kg")} if listed.weight else {}
    amounts |= {"power_kw": (listed.power, "kW")} if listed.power else {}
    values = {k: to_internal(text, unit) for k, (text, unit) in amounts.items()}
    if listed.minutes:
        amounts["lasts"], values["lasts"] = (listed.minutes, ""), listed.minutes
    for name in ("liquid_share", "ready_seconds", "starts", "crank_seconds", "rest_seconds"):
        if (said := getattr(listed, name)) is not None:
            key = name.replace("seconds", "time")
            amounts[key], values[key] = (said, ""), float(said)
    for name in ("fuel_half", "fuel_three_quarters", "fuel_full"):
        if said := getattr(listed, name):
            amounts[f"{name}_m3"], values[f"{name}_m3"] = (said, "m³"), to_internal(said, "m³")
    for k, value in values.items():
        if not value > 0:
            raise ValueError(f"{listed.unit}: {k} must be more than 0")
    return Unit(listed.unit, listed.maker, values[RATED[rated_in]], values, {k: unit for k, (_, unit) in amounts.items()}, listed.source, listed.assumption, listed.coldest_water)


def named(name, unit):
    """A unit by its name; ValueError, listing the ones there are, for any other."""
    found = next((u for u in catalog(name) if u.name == unit), None)
    if found is None:
        raise ValueError(f"'{unit}' is not in catalog/equipment/{name}.yaml ({', '.join(u.name for u in catalog(name))})")
    return found


def choose(name, need, most, water=None):
    """The smallest unit that meets a need with at most so many of them; the biggest there is when none does.

    Args:
        name: The catalog.
        need: What all of them together must give, in the catalog's own rating.
        most: How many of them there should be at most, without spares.
        water: The water they must make, in °F; ones rated only for warmer water are left out. None when it doesn't matter.
    """
    units = [u for u in catalog(name) if water is None or (u.coldest_water or water) <= water] or catalog(name)
    return next((u for u in units if math.ceil(need / u.rating - TINY) <= most), units[-1])
