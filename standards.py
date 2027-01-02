"""Load the drawing standard from standards/drawing.yaml.

The standard says how each layer of the design is drawn: colour, opacity,
outline, and which check turns it red. scene() reads it and the three.js
viewer draws what scene() gives it, so a colour changes in one place.
"""
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from units import read_yaml

DRAWING_FILE = Path(__file__).parent / "standards" / "drawing.yaml"

Color = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]     # "#RRGGBB"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")       # a misspelled field is an error


class Outline(Strict):
    color: Color
    width: float = Field(gt=0)


class Layer(Strict):
    kind: Literal["boxes", "lines"] = "boxes"     # solid boxes, or line segments such as rebar
    label: str = Field(min_length=1)
    color: Color
    opacity: float = Field(default=1.0, ge=0, le=1)
    outline: Outline | None = None
    thickness_m: float | None = Field(default=None, gt=0)
    check: str | None = None                       # a check node in rules/
    group: str = Field(min_length=1)               # its section in the viewer's layer panel


class Equipment(Strict):
    """How one kind of item or run in a discipline's design is drawn."""
    label: str = Field(min_length=1)
    color: Color
    symbol: Literal["fans", "pump", "generator", "transformer"] | None = None      # see symbols.py


class FailStyle(Strict):
    color: Color
    label_suffix: str


class LaterStyle(Strict):
    """What is put in the ground now for a later phase."""
    color: Color = "#A3A3A0"
    opacity: float = Field(default=0.45, gt=0, le=1)
    label_suffix: str = " (future)"


class DimensionStyle(Strict):
    color: Color
    text_px: int = Field(gt=0)                     # label size on screen
    offset_m: float = Field(gt=0)                  # spacing of the dimension tiers outside the slab
    extension_gap_m: float = Field(ge=0)           # gap between a feature and its extension line
    extension_overshoot_m: float = Field(ge=0)     # extension line runs this far past the dimension line
    min_extension_m: float = Field(ge=0)           # shorter extension lines are left out
    label_gap_px: float = Field(ge=0)              # clear space around dimension text, on screen
    label_offset_px: float = Field(ge=0)           # text distance from its dimension line
    label_placement: list[Literal["parallel", "perpendicular", "stagger", "outside"]] = Field(min_length=1)

    @field_validator("label_placement")
    @classmethod
    def _each_once(cls, order):
        """Each placement is tried once."""
        if len(set(order)) != len(order):
            raise ValueError(f"label_placement lists a placement twice: {order}")
        return order


class Grid(Strict):
    color: Color
    spacing_m: float = Field(gt=0)                 # ground grid spacing
    clear_m: float = Field(ge=0)                   # no grid this far past the outer dimension tier
    extent_m: float = Field(gt=0)                  # grid reaches this far past the hall


class Bloom(Strict):
    strength: float = Field(ge=0)                  # how strongly bright edges glow
    radius: float = Field(ge=0)
    threshold: float = Field(ge=0, le=1)           # only lines brighter than this glow (keeps the grid flat)


class Wireframe(Strict):
    """A dark look with glowing edges: changes how the design is drawn, never what it is."""
    background: Color
    text: Color                                    # titles, legend, buttons
    panel: Color                                   # legend and button backgrounds
    edges: Color                                   # box edges
    accent: Color                                  # the building outline
    fill_opacity: float = Field(ge=0, le=1)        # box faces; floor markings keep their colour
    dimension_color: Color
    label_background: Color                        # opaque tags, so nothing shows through text
    label_border: Color
    grid: Grid
    bloom: Bloom


class Rebar(Strict):
    """How bars are drawn: solid round bars at true size, or thin lines."""
    draw: Literal["tubes", "lines"]
    min_px: float = Field(ge=0)                    # a bar thinner than this on screen is drawn as a line
    radial_segments: int = Field(ge=3)             # sides of each drawn bar
    bend_segments: int = Field(ge=1)               # straight pieces per quarter-circle bend
    lap_sleeve: float = Field(ge=1)                # laps drawn this much fatter, so they show over the bar


class Drawing(Strict):
    standard: Literal["drawing"]
    source: str = Field(min_length=1)
    groups: list[str] = Field(min_length=1)        # the layer panel's sections, in order
    layers: dict[str, Layer]                       # YAML order = draw order
    equipment: dict[str, Equipment] = {}           # kind of item or run -> its style
    dimensions: DimensionStyle
    fail: FailStyle
    later: LaterStyle = LaterStyle()
    rebar: Rebar | None = None                     # none: rebar as lines only
    wireframe: Wireframe | None = None             # optional dark theme, switched in the viewer
    default_theme: Literal["drawing", "wireframe"] = "drawing"

    @model_validator(mode="after")
    def _groups(self):
        """Every layer is in a listed group, and every group has a layer."""
        if len(set(self.groups)) != len(self.groups):
            raise ValueError("groups: a group is listed twice")
        for name, layer in self.layers.items():
            if layer.group not in self.groups:
                raise ValueError(f"{name}: group '{layer.group}' isn't in groups ({', '.join(self.groups)})")
        empty = [g for g in self.groups if not any(l.group == g for l in self.layers.values())]
        if empty:
            raise ValueError(f"groups: {', '.join(empty)} has no layers")
        return self


def load_drawing(path=DRAWING_FILE):
    """Read and validate the drawing standard."""
    data = read_yaml(path) or {}
    try:
        return Drawing.model_validate(data)
    except ValidationError as e:
        raise ValueError(f"{Path(path).name}: invalid drawing standard\n{e}") from e
