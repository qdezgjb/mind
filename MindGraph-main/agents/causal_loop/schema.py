"""
Pydantic v2 data models (CausalLoopIR) for the MindGraph Causal Loop Diagram engine.

Defines the intermediate representation, deterministic validation reports,
and cycle-basis geometric layout structures. Completely isolated from
concept maps, mind maps, and thinking maps.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field, field_validator

VariableRole = Literal["core", "endogenous", "exogenous"]
Polarity = Literal["+", "-"]
DelayType = Literal["none", "physical", "transactional", "informational", "perceptual"]
LoopType = Literal["R", "B"]
LoopDirection = Literal["clockwise", "counterclockwise"]
PolarityDisplayMode = Literal["plus_minus", "same_opposite"]
LoopBadgeStyle = Literal["rb", "plus_minus", "metaphor_icons"]
NodeStylePreset = Literal["kumu_card", "vensim_borderless"]
BotPattern = Literal[
    "exponential_growth",
    "exponential_decay",
    "goal_seeking",
    "oscillation",
    "s_curve",
    "overshoot_collapse",
]


class CldVariable(BaseModel):
    """A neutral, quantifiable state or degree variable in a Causal Loop Diagram."""

    id: str = Field(..., min_length=1, max_length=64)
    label: str = Field(..., min_length=1, max_length=60)
    role: VariableRole = Field(default="endogenous")
    unit_hint: str = Field(default="", max_length=32)
    initial_level: float = Field(default=0.5, ge=0.0, le=1.0)
    user_specified: bool = Field(default=False)

    @field_validator("id", "label", "unit_hint", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> str:
        return str(value or "").strip()


class CldLink(BaseModel):
    """A directed causal link with strict +/- polarity and optional delay metadata."""

    id: str = Field(..., min_length=1, max_length=64)
    source: str = Field(..., min_length=1, max_length=64)
    target: str = Field(..., min_length=1, max_length=64)
    polarity: Polarity = Field(default="+")
    has_delay: bool = Field(default=False)
    delay_type: DelayType = Field(default="none")
    delay_label: str = Field(default="", max_length=40)
    mechanism: str = Field(default="", max_length=240)
    strength: float = Field(default=1.0, ge=0.2, le=2.0)

    @field_validator("id", "source", "target", "delay_label", "mechanism", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> str:
        return str(value or "").strip()

    @field_validator("polarity", mode="before")
    @classmethod
    def _normalize_polarity(cls, value: object) -> str:
        text = str(value or "+").strip().upper()
        if text in ("-", "O", "OPPOSITE", "反", "反向", "负", "−", "–"):
            return "-"
        return "+"


class CldLoop(BaseModel):
    """A closed feedback loop whose R/B type is mathematically locked by negative-edge parity."""

    id: str = Field(..., min_length=1, max_length=32)
    loop_type: LoopType = Field(default="R")
    negative_link_count: int = Field(default=0, ge=0)
    name: str = Field(default="", max_length=48)
    node_ids: list[str] = Field(default_factory=list)
    link_ids: list[str] = Field(default_factory=list)
    direction: LoopDirection = Field(default="clockwise")
    bot_pattern: BotPattern = Field(default="exponential_growth")
    story: str = Field(default="", max_length=280)

    @field_validator("id", "name", "story", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> str:
        return str(value or "").strip()


class CausalLoopIR(BaseModel):
    """Complete structured intermediate representation of a Causal Loop Diagram."""

    schema_version: str = Field(default="1.0")
    diagram_type: Literal["causal_loop_diagram"] = Field(default="causal_loop_diagram")
    dynamic_question: str = Field(..., min_length=1, max_length=240)
    title: str = Field(default="", max_length=120)
    domain: str = Field(default="", max_length=80)
    language: str = Field(default="zh", max_length=16)
    archetype: str = Field(default="", max_length=80)
    polarity_display_mode: PolarityDisplayMode = Field(default="plus_minus")
    loop_badge_style: LoopBadgeStyle = Field(default="rb")
    node_style_preset: NodeStylePreset = Field(default="kumu_card")
    variables: list[CldVariable] = Field(default_factory=list)
    links: list[CldLink] = Field(default_factory=list)
    loops: list[CldLoop] = Field(default_factory=list)

    @field_validator("dynamic_question", "title", "domain", "archetype", mode="before")
    @classmethod
    def _strip_meta(cls, value: object) -> str:
        return str(value or "").strip()


@dataclass(frozen=True)
class CldValidationIssue:
    """Single deterministic validation finding on a CausalLoopIR."""

    code: str
    severity: Literal["error", "warning"]
    message: str
    target_ids: tuple[str, ...] = ()


@dataclass
class CldValidationReport:
    """Result of running deterministic graph-theory & domain discipline checks."""

    is_valid: bool
    issues: list[CldValidationIssue] = field(default_factory=list)
    detected_loops: list[CldLoop] = field(default_factory=list)
    all_elementary_cycle_count: int = 0
    endogenous_ratio: float = 0.0
    reinforcing_count: int = 0
    balancing_count: int = 0
    polluted_variable_ids: list[str] = field(default_factory=list)

    @property
    def error_issues(self) -> list[CldValidationIssue]:
        return [issue for issue in self.issues if issue.severity == "error"]

    @property
    def warning_issues(self) -> list[CldValidationIssue]:
        return [issue for issue in self.issues if issue.severity == "warning"]


@dataclass(frozen=True)
class CldNodeGeometry:
    """Top-left screen position and estimated size of a CLD node."""

    x: float
    y: float
    width: float
    height: float

    @property
    def cx(self) -> float:
        return self.x + self.width / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.height / 2.0


@dataclass(frozen=True)
class CldEdgeGeometry:
    """Quadratic arc offset, port fanning, and collision-free label anchors (flow coords)."""

    curve_offset_x: float
    curve_offset_y: float
    polarity_t: float = 0.50
    polarity_side: float = 1.0
    polarity_dist: float = 17.0
    delay_t: float = 0.50
    delay_side: float = 1.0
    delay_dist: float = 22.0
    source_port_offset: float = 0.0
    target_port_offset: float = 0.0


@dataclass(frozen=True)
class CldLoopBadgeGeometry:
    """Center placement and Shoelace-verified rotation direction of a loop badge."""

    x: float
    y: float
    width: float
    height: float
    direction: LoopDirection


@dataclass
class CldLayoutResult:
    """Full deterministic geometric layout for variables, banner, arcs, and loop badges."""

    banner_geometry: CldNodeGeometry
    variable_geometries: dict[str, CldNodeGeometry]
    edge_geometries: dict[str, CldEdgeGeometry]
    loop_badge_geometries: dict[str, CldLoopBadgeGeometry]
    canvas_width: float
    canvas_height: float
