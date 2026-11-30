"""Strict, configuration-based personalization schema.

Only enumerated tokens are accepted. Arbitrary CSS, URLs or scripts are
rejected via ``extra='forbid'`` and Literal/enum fields.
"""

from __future__ import annotations

import enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ThemeMode(enum.StrEnum):
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


class CardStyle(enum.StrEnum):
    CLASSIC = "classic"
    COMPACT = "compact"
    VIVID = "vivid"
    MINIMAL = "minimal"


class ColorToken(enum.StrEnum):
    INDIGO = "indigo"
    VIOLET = "violet"
    EMERALD = "emerald"
    AMBER = "amber"
    ROSE = "rose"
    SKY = "sky"
    SLATE = "slate"


CalendarDensity = Literal["comfortable", "compact"]
DashboardLayout = Literal["overview", "focus", "agenda"]


class PersonalizationPreferences(BaseModel):
    """Complete user-selected UI preferences (safe defaults applied)."""

    model_config = ConfigDict(extra="forbid")

    theme: ThemeMode = ThemeMode.SYSTEM
    card_style: CardStyle = CardStyle.CLASSIC
    category_colors: dict[str, ColorToken] = Field(
        default_factory=lambda: {
            "event": ColorToken.INDIGO,
            "assignment": ColorToken.VIOLET,
            "exam": ColorToken.ROSE,
            "task": ColorToken.EMERALD,
        }
    )
    calendar_density: CalendarDensity = "comfortable"
    dashboard_layout: DashboardLayout = "overview"
    show_attachment_indicators: bool = True
    reduce_motion: bool = False
    high_contrast: bool = False
    larger_text: bool = False

    @field_validator("category_colors")
    @classmethod
    def _validate_categories(cls, value: dict[str, ColorToken]) -> dict[str, ColorToken]:
        allowed = {"event", "assignment", "exam", "task"}
        for key in value:
            if key not in allowed:
                raise ValueError(f"Unsupported category: {key}")
        return value


class PreferencesUpdate(BaseModel):
    """Partial update; unknown keys are rejected."""

    model_config = ConfigDict(extra="forbid")

    theme: ThemeMode | None = None
    card_style: CardStyle | None = None
    category_colors: dict[str, ColorToken] | None = None
    calendar_density: CalendarDensity | None = None
    dashboard_layout: DashboardLayout | None = None
    show_attachment_indicators: bool | None = None
    reduce_motion: bool | None = None
    high_contrast: bool | None = None
    larger_text: bool | None = None

    @field_validator("category_colors")
    @classmethod
    def _validate_categories(
        cls,
        value: dict[str, ColorToken] | None,
    ) -> dict[str, ColorToken] | None:
        if value is None:
            return None
        allowed = {"event", "assignment", "exam", "task"}
        for key in value:
            if key not in allowed:
                raise ValueError(f"Unsupported category: {key}")
        return value
