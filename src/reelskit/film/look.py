"""Color look of a clip: a ``.cube`` file and simple corrections. Texts, plates and logos are drawn later."""

from __future__ import annotations

from dataclasses import astuple, dataclass

from reelskit.standards import GRADE_CONTRAST, GRADE_GAIN

LUT_SUFFIX = ".cube"


@dataclass(frozen=True, slots=True)
class Grade:
    """``exposure`` multiplies all colors, ``red`` and ``blue`` balance them, ``contrast`` turns around ``pivot``."""

    exposure: float = 1
    contrast: float = 1
    red: float = 1
    blue: float = 1
    pivot: float = 128

    def __post_init__(self) -> None:
        low, high = GRADE_GAIN
        if not all(low <= value <= high for value in (self.exposure, self.red, self.blue)):
            raise ValueError(f"exposure, red and blue of a grade must be from {low:g} to {high:g}")
        low, high = GRADE_CONTRAST
        if not low <= self.contrast <= high:
            raise ValueError(f"contrast of a grade must be from {low:g} to {high:g}")
        if not 0 <= self.pivot <= 255:
            raise ValueError("pivot of a grade must be from 0 to 255")

    @property
    def is_neutral(self) -> bool:
        return astuple(self)[:4] == (1, 1, 1, 1)

    def gains(self) -> tuple[float, float, float]:
        return self.exposure * self.red, self.exposure, self.exposure * self.blue

    def apply(self, value: float, channel: int) -> float:
        changed = (value * self.gains()[channel] - self.pivot) * self.contrast + self.pivot
        return min(max(changed, 0), 255)

    def filters(self) -> list[str]:
        if self.is_neutral:
            return []
        channels = (
            f"{name}='clip((val*{gain:.4f}-{self.pivot:.2f})*{self.contrast:.4f}+{self.pivot:.2f},0,255)'"
            for name, gain in zip("rgb", self.gains(), strict=True)
        )
        return ["format=gbrp", f"lutrgb={':'.join(channels)}"]


def look_filters(grade: Grade | None, lut_file: str | None) -> list[str]:
    """Correct the clip first and give it the look of the file after that. ``lut_file`` is in the working folder."""
    filters = grade.filters() if grade else []
    if lut_file:
        filters += ["format=gbrp", f"lut3d=file={lut_file}:interp=tetrahedral"]
    return filters
