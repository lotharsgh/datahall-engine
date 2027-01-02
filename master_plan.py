"""The Master Plan: what the owner wants built, in which buildings and in what order.

It is the `master_plan` part of a project's project.yaml. It gives the compute of each phase and the building it is in,
and how long the site must run on its own fuel. It doesn't choose racks or equipment: each discipline does that for its
own part. A phase gives its compute, or says which earlier phase it is a duplicate of. Nothing is assumed.
"""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from units import amount, in_mw


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Phase(Strict):
    """One phase: a part of the campus that runs on its own once it and the phases before it are built."""
    name: Annotated[str, Field(min_length=1, max_length=40)]
    building: int = Field(ge=1, le=50)
    compute: amount("power") | None = Field(default=None, gt=0)
    duplicate_of: str | None = None                  # an earlier phase this is an exact copy of
    ready: Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")] | None = None        # year and month, once someone knows


class MasterPlan(Strict):
    """What the owner wants.

    Attributes:
        source: Who says so.
        utility_side: The side of the site the utility comes from.
        fuel_hours: How long the generators must run on the fuel kept on site.
        fuel_tank_wall: "double" or "single", when the owner insists on one; None leaves it to the electrical engineer.
        phases: In the order they are built.
    """
    source: str = Field(min_length=1)
    utility_side: Literal["north", "south", "east", "west"]
    fuel_hours: float = Field(gt=0, le=1000)
    fuel_tank_wall: Literal["double", "single"] | None = None
    phases: list[Phase] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _adds_up(self):
        """Each phase is named once, says how big it is in one way only, and copies an earlier one."""
        before = {}
        for p in self.phases:
            if p.name in before:
                raise ValueError(f"'{p.name}' is there twice")
            if (p.compute is None) == (p.duplicate_of is None):
                raise ValueError(f"{p.name}: give compute, or duplicate_of with an earlier phase, and not both")
            if p.duplicate_of and p.duplicate_of not in before:
                raise ValueError(f"{p.name}: '{p.duplicate_of}' is not a phase before it")
            before[p.name] = p
        built = list(dict.fromkeys(p.building for p in self.phases))
        if built != list(range(1, len(built) + 1)):
            raise ValueError("number the buildings 1, 2, 3 in the order they are started")
        return self

    def load(self, phase):
        """A phase's compute in kW: its own, or the phase's it is a copy of."""
        return phase.compute if phase.compute is not None else self.load(next(p for p in self.phases if p.name == phase.duplicate_of))

    @property
    def total(self):
        """Every phase's compute together, in kW."""
        return sum(self.load(p) for p in self.phases)

    @property
    def drawn(self):
        """The phase the platform designs today: the first one."""
        return self.phases[0]

    def not_drawn(self, load):
        """What the drawing leaves out of the plan, in words; "" for nothing.

        Args:
            load: The compute that is drawn, in kW.
        """
        rest, first = self.phases[1:], self.load(self.drawn)
        if not rest and abs(load - first) < 0.5:
            return ""
        said = f"the Master Plan asks for {in_mw(self.total)} of compute in {len(self.phases)} phase{'s' * (len(self.phases) > 1)}, and {in_mw(load)} is drawn"
        if abs(load - first) >= 0.5:
            said += f", in place of the {in_mw(first)} of {self.drawn.name}"
        return said + (f". Not drawn yet: {', '.join(f'{p.name} ({in_mw(self.load(p))}, building {p.building})' for p in rest)}" if rest else "")
