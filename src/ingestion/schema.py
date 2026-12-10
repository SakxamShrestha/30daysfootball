"""Canonical schema contract for normalized football event data.

This module holds *only* the contract: column names, dtypes, and pitch bounds.
It deliberately contains no transformation logic so that the contract can be
imported by loaders, the normalizer, and the test suite without circular
dependencies.
"""

from __future__ import annotations

from typing import Final

import polars as pl

# --- Pitch bounds -----------------------------------------------------------
# Every coordinate leaving the ingestion layer lives on a uniform 0-100 plane
# with a bottom-left origin, with the action-executing team attacking +x.
PITCH_MIN: Final[float] = 0.0
PITCH_MAX: Final[float] = 100.0
PITCH_MIDLINE: Final[float] = 50.0

# --- Canonical schema -------------------------------------------------------
CANONICAL_SCHEMA: Final[dict[str, pl.DataType]] = {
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
