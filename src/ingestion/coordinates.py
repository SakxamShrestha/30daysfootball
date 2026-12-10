"""The single canonical coordinate system and orientation for this project.

Verified against kloppy 3.19.1. Importing these constants is the *only*
sanctioned way to express the target geometry; no module may build its own.
"""

from __future__ import annotations

from typing import Final

from kloppy.domain import (
    CustomCoordinateSystem,
    Dimension,
    NormalizedPitchDimensions,
    Orientation,
    Origin,
    VerticalOrientation,
)

from ingestion.schema import PITCH_MAX, PITCH_MIN

# Physical reference pitch. kloppy needs real lengths to keep the aspect ratio
# honest when it standardizes a 0-100 plane across providers.
REFERENCE_PITCH_LENGTH_M: Final[float] = 105.0
REFERENCE_PITCH_WIDTH_M: Final[float] = 68.0

#: Events: the team performing the action always attacks toward +x.
TARGET_ORIENTATION: Final[Orientation] = Orientation.ACTION_EXECUTING_TEAM

#: Tracking frames have no single executing team, so they use the ball-owning
#: team instead. See CLAUDE.md boundary rule 1.
TARGET_TRACKING_ORIENTATION: Final[Orientation] = Orientation.BALL_OWNING_TEAM

TARGET_COORDINATE_SYSTEM: Final[CustomCoordinateSystem] = CustomCoordinateSystem(
    origin=Origin.BOTTOM_LEFT,
    vertical_orientation=VerticalOrientation.BOTTOM_TO_TOP,
    pitch_dimensions=NormalizedPitchDimensions(
        x_dim=Dimension(PITCH_MIN, PITCH_MAX),
        y_dim=Dimension(PITCH_MIN, PITCH_MAX),
        pitch_length=REFERENCE_PITCH_LENGTH_M,
        pitch_width=REFERENCE_PITCH_WIDTH_M,
        standardized=True,
    ),
)
