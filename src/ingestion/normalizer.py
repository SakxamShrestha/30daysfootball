"""The single sanctioned coordinate transform, and the canonical frame.

This module is the one place in the repository allowed to call kloppy's
``transform()``. Everything upstream (loaders) keeps the provider's raw
space intact; everything downstream consumes the canonical Polars frame and
never flips, scales, or mirrors a coordinate again. Boundary rule 1 in
CLAUDE.md exists because a coordinate bug that can hide in three places is
a coordinate bug you will ship.

Flow:

1. validate the dataset and resolve a stable ``match_id``
2. one ``transform()`` call carrying both the target coordinate system and
   the target orientation
3. flatten the transformed events into ``CANONICAL_SCHEMA`` order

Step 2 returns a new dataset; the caller's dataset is never mutated.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any, Final

import polars as pl
from kloppy.domain import Event, EventDataset, Frame, Point, Point3D

from ingestion.coordinates import TARGET_COORDINATE_SYSTEM, TARGET_ORIENTATION
from ingestion.schema import CANONICAL_COLUMNS, CANONICAL_SCHEMA

#: Event attributes that hold a destination, in priority order. kloppy names
#: the end point differently per event class (passes receive, carries end,
#: shots result), so the normalizer checks each rather than branching on type.
_END_POINT_ATTRIBUTES: Final[tuple[str, ...]] = (
    "receiver_coordinates",
    "end_coordinates",
    "result_coordinates",
)


class NormalizationError(ValueError):
    """Raised when a dataset cannot be normalized to the canonical contract."""


def _teamless_events(dataset: EventDataset) -> list[Event]:
    """Return events with no team, which ACTION_EXECUTING_TEAM cannot orient.

    Verified against the bundled Sportec sample: 4 of 29 events arrive with
    ``team is None``, one of which carries coordinates. kloppy cannot derive an
    attacking direction for those, so ``transform()`` raises mid-flight with no
    indication of which record was at fault.
    """
    return [event for event in dataset.events if event.team is None]


def _without_teamless_events(dataset: EventDataset, teamless: list[Event]) -> EventDataset:
    """Return a new dataset with team-less events removed.

    ``dataset.filter()`` returns a new object, so the caller's dataset is
    untouched.
    """
    excluded = {id(event) for event in teamless}
    return dataset.filter(lambda event: id(event) not in excluded)


def _resolve_match_id(dataset: EventDataset, match_id: str | None) -> str:
    """Return a non-empty match identifier, or raise with an actionable message."""
    if match_id is not None:
        stripped = match_id.strip()
        if not stripped:
            raise NormalizationError(
                "match_id was blank. Pass the provider's match identifier, "
                "or omit the argument when the provider supplies one."
            )
        return stripped

    provider_id = dataset.metadata.game_id
    if provider_id is None:
        raise NormalizationError(
            f"{dataset.metadata.provider}: metadata carries no game_id, so "
            f"match_id must be passed explicitly to normalize_events()."
        )
    return str(provider_id)


def _seconds(value: timedelta | float | None) -> float | None:
    """Return elapsed seconds within the period as a plain float."""
    if value is None:
        return None
    if isinstance(value, timedelta):
        return value.total_seconds()
    return float(value)


def _point(value: object) -> tuple[float | None, float | None]:
    """Return ``(x, y)`` for a kloppy point, or ``(None, None)`` when absent."""
    if isinstance(value, (Point, Point3D)):
        return float(value.x), float(value.y)
    return None, None


def _end_point(event: Event) -> tuple[float | None, float | None]:
    """Return the event's destination coordinates, or nulls when it has none."""
    for attribute in _END_POINT_ATTRIBUTES:
        x, y = _point(getattr(event, attribute, None))
        if x is not None:
            return x, y
    return None, None


def _qualifier_names(event: Event) -> list[str]:
    """Return the event's qualifiers as a flat list of uppercase names."""
    qualifiers = getattr(event, "qualifiers", None)
    if not qualifiers:
        return []

    names: list[str] = []
    for qualifier in qualifiers:
        value = getattr(qualifier, "value", None)
        name = getattr(value, "name", None) or str(value)
        names.append(str(name).upper())
    return names


def _freeze_frame_json(event: Event) -> str | None:
    """Return the freeze frame as JSON, or ``None`` when the event has none.

    The frame rides the same ``transform()`` as its parent event, so these
    coordinates are already on the canonical plane.
    """
    frame = getattr(event, "freeze_frame", None)
    if not isinstance(frame, Frame) or not frame.players_coordinates:
        return None

    players: list[dict[str, Any]] = []
    for player, point in frame.players_coordinates.items():
        x, y = _point(point)
        players.append(
            {
                "player_id": str(player.player_id),
                "team_id": str(player.team.team_id) if player.team else None,
                "x": x,
                "y": y,
            }
        )
    return json.dumps(players, separators=(",", ":"))


def _row(event: Event, match_id: str) -> dict[str, Any]:
    """Flatten one transformed kloppy event into one canonical record."""
    x, y = _point(event.coordinates)
    end_x, end_y = _end_point(event)
    player = event.player

    return {
        "match_id": match_id,
        "period": event.period.id if event.period else None,
        "timestamp": _seconds(event.timestamp),
        "team_id": str(event.team.team_id) if event.team else None,
        "player_id": str(player.player_id) if player else None,
        "event_type": event.event_type.name.upper(),
        "x": x,
        "y": y,
        "end_x": end_x,
        "end_y": end_y,
        "qualifiers": _qualifier_names(event),
        "freeze_frame": _freeze_frame_json(event),
    }


def normalize_events(
    dataset: EventDataset,
    *,
    match_id: str | None = None,
    drop_teamless_events: bool = False,
) -> pl.DataFrame:
    """Transform a provider event dataset into the canonical Polars frame.

    Args:
        dataset: A raw kloppy ``EventDataset`` in its provider coordinate space.
        match_id: Provider-stable match identifier. Optional only when the
            provider's metadata carries a ``game_id`` (Sportec does;
            StatsBomb and Opta do not).
        drop_teamless_events: Opt in to discarding events with no team. Some
            providers emit them (Sportec does) and no attacking direction can
            be derived for such an event, so the default is to refuse the
            dataset rather than quietly lose rows. Set this only once you have
            read the error and accepted what is being dropped.

    Returns:
        A new ``polars.DataFrame`` matching ``CANONICAL_SCHEMA`` exactly, on a
        0-100 plane with the action-executing team attacking +x.

    Raises:
        NormalizationError: The dataset is the wrong type, holds no events, no
            stable match identifier could be resolved, or it contains team-less
            events and ``drop_teamless_events`` is False.
    """
    if not isinstance(dataset, EventDataset):
        raise NormalizationError(
            f"normalize_events() takes an EventDataset, got "
            f"{type(dataset).__name__}. Tracking frames have no "
            f"action-executing team; use the tracking normalizer instead."
        )
    if not dataset.events:
        raise NormalizationError(
            f"{dataset.metadata.provider}: dataset holds zero events, so there "
            f"is nothing to normalize."
        )

    resolved_match_id = _resolve_match_id(dataset, match_id)

    orientable = dataset
    teamless = _teamless_events(dataset)
    if teamless:
        if not drop_teamless_events:
            breakdown = sorted({event.event_type.name for event in teamless})
            raise NormalizationError(
                f"{dataset.metadata.provider}: {len(teamless)} of "
                f"{len(dataset.events)} events carry no team "
                f"({', '.join(breakdown)}), so no attacking direction can be "
                f"derived for them under {TARGET_ORIENTATION}. Pass "
                f"drop_teamless_events=True to exclude them deliberately."
            )
        orientable = _without_teamless_events(dataset, teamless)

    # The one transform. Both targets travel together so a caller can never
    # normalize the plane while leaving the orientation provider-native.
    transformed = orientable.transform(
        to_coordinate_system=TARGET_COORDINATE_SYSTEM,
        to_orientation=TARGET_ORIENTATION,
    )

    rows = [_row(event, resolved_match_id) for event in transformed.events]

    return pl.DataFrame(rows, schema=CANONICAL_SCHEMA).select(CANONICAL_COLUMNS)
