"""Canonical schema contract for normalized football event data.

This module holds *only* the contract: column names, dtypes, and pitch bounds.
It deliberately contains no transformation logic so that the contract can be
imported by loaders, the normalizer, and the test suite without circular
dependencies.
"""

from __future__ import annotations

from typing import Final, TypeAlias

import polars as pl
from polars.datatypes import DataTypeClass

#: Polars accepts both dtype classes (``pl.Utf8``) and instances
#: (``pl.List(pl.Utf8)``) in a schema, so the contract is typed as either.
PolarsDtype: TypeAlias = DataTypeClass | pl.DataType

# --- Pitch bounds -----------------------------------------------------------
# Every coordinate leaving the ingestion layer lives on a uniform 0-100 plane
# with a bottom-left origin, with the action-executing team attacking +x.
PITCH_MIN: Final[float] = 0.0
PITCH_MAX: Final[float] = 100.0
PITCH_MIDLINE: Final[float] = 50.0

# --- Canonical schema -------------------------------------------------------
CANONICAL_SCHEMA: Final[dict[str, PolarsDtype]] = {
    "match_id": pl.Utf8,
    "period": pl.Int8,
    "timestamp": pl.Float64,
    "team_id": pl.Utf8,
    "player_id": pl.Utf8,
    "event_type": pl.Utf8,
    "x": pl.Float64,
    "y": pl.Float64,
    "end_x": pl.Float64,
    "end_y": pl.Float64,
    "qualifiers": pl.List(pl.Utf8),
    "freeze_frame": pl.Utf8,
}

CANONICAL_COLUMNS: Final[tuple[str, ...]] = tuple(CANONICAL_SCHEMA)

#: Columns constrained to the 0-100 pitch plane.
COORDINATE_COLUMNS: Final[tuple[str, ...]] = ("x", "y", "end_x", "end_y")

#: Event types whose x-coordinate must exceed the midline under
#: ACTION_EXECUTING_TEAM orientation.
ATTACKING_HALF_EVENT_TYPES: Final[frozenset[str]] = frozenset({"SHOT"})

# --- Out-of-play exemption --------------------------------------------------
# Verified against the bundled Opta sample: BALL_OUT events carry coordinates
# marginally outside the touchline (y = 101.8 and y = -1.8), because that is
# where the ball physically was when it left the pitch. Those rows are correct
# provider data, not a broken transform, and clamping them would be exactly the
# silent coercion the project conventions forbid. The range assertion therefore
# exempts these event types, while still bounding them so a genuinely broken
# transform (y in the thousands) continues to fail loudly.
OUT_OF_PLAY_EVENT_TYPES: Final[frozenset[str]] = frozenset({"BALL_OUT"})

#: How far beyond the pitch plane an out-of-play coordinate may legitimately
#: sit. The ball crosses the line; it does not teleport into the car park.
OUT_OF_PLAY_TOLERANCE: Final[float] = 5.0
