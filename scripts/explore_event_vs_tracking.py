"""Day 1-2 exploration: StatsBomb event data vs Metrica 25 Hz tracking data.

Run:
    conda run -n footy30 python scripts/explore_event_vs_tracking.py

Both loaders stream open data over HTTPS from GitHub, so this needs network
access. Nothing here is production code: it exists to surface the schema,
metadata, and nesting differences that the normalizer must absorb.
"""

from __future__ import annotations

import json
from typing import Any

from kloppy import metrica, statsbomb
from kloppy.domain import Dataset, EventDataset, TrackingDataset

STATSBOMB_MATCH_ID = 15946  # Barcelona vs Deportivo Alaves, La Liga 2018/19
METRICA_MATCH_ID = 1
TRACKING_FRAME_LIMIT = 500  # 500 frames @ 25 Hz = 20 seconds


def describe_metadata(dataset: Dataset) -> dict[str, Any]:
    """Pull the provider-level metadata that drives every later transform."""
    metadata = dataset.metadata
    coordinate_system = metadata.coordinate_system
    return {
        "provider": str(metadata.provider),
        "dataset_type": type(dataset).__name__,
        "record_count": len(dataset.records),
        "orientation": str(metadata.orientation),
        "coordinate_system": type(coordinate_system).__name__,
        "origin": str(getattr(coordinate_system, "origin", "n/a")),
        "vertical_orientation": str(
            getattr(coordinate_system, "vertical_orientation", "n/a")
        ),
        "pitch_x_range": str(metadata.pitch_dimensions.x_dim),
        "pitch_y_range": str(metadata.pitch_dimensions.y_dim),
        "pitch_length": metadata.pitch_dimensions.pitch_length,
        "pitch_width": metadata.pitch_dimensions.pitch_width,
        "frame_rate": metadata.frame_rate,
        "periods": [
            f"period {p.id}: {p.start_timestamp} -> {p.end_timestamp}"
            for p in metadata.periods
        ],
        "teams": [f"{t.team_id}={t.name} ({t.ground})" for t in metadata.teams],
        "player_count": sum(len(t.players) for t in metadata.teams),
    }


def describe_event_nesting(dataset: EventDataset) -> dict[str, Any]:
    """Expose the two nested structures that flat dataframes cannot hold."""
    qualifier_example = next(
        (e for e in dataset.events if getattr(e, "qualifiers", None)), None
    )
    freeze_frame_example = next(
        (e for e in dataset.events if getattr(e, "freeze_frame", None)), None
    )

    event_type_counts: dict[str, int] = {}
    for event in dataset.events:
        name = event.event_type.name
        event_type_counts[name] = event_type_counts.get(name, 0) + 1

    return {
        "event_type_counts": dict(
            sorted(event_type_counts.items(), key=lambda kv: -kv[1])
        ),
        "qualifier_example": {
            "event_type": qualifier_example.event_type.name if qualifier_example else None,
            "qualifiers": [
                f"{type(q).__name__}={q.value}"
                for q in (qualifier_example.qualifiers or [])
            ]
            if qualifier_example
            else [],
        },
        "freeze_frame_example": {
            "event_type": (
                freeze_frame_example.event_type.name if freeze_frame_example else None
            ),
            "player_count": (
                len(freeze_frame_example.freeze_frame.players_data)
                if freeze_frame_example
                else 0
            ),
            "sample_players": (
                [
                    {
                        "player_id": player.player_id,
                        "x": coords.coordinates.x if (coords := data) else None,
                        "y": coords.coordinates.y if coords else None,
                    }
                    for player, data in list(
                        freeze_frame_example.freeze_frame.players_data.items()
                    )[:3]
                ]
                if freeze_frame_example
                else []
            ),
        },
    }


def describe_tracking_shape(dataset: TrackingDataset) -> dict[str, Any]:
    """Tracking data is dense and regular: one row per player per frame."""
    first_frame = dataset.frames[0]
    return {
        "frame_rate_hz": dataset.metadata.frame_rate,
        "frames_loaded": len(dataset.frames),
        "players_in_first_frame": len(first_frame.players_data),
        "ball_coordinates": (
            (first_frame.ball_coordinates.x, first_frame.ball_coordinates.y)
            if first_frame.ball_coordinates
            else None
        ),
        "rows_per_second": dataset.metadata.frame_rate
        * len(first_frame.players_data),
    }


def report(title: str, payload: dict[str, Any]) -> None:
    print(f"\n{'=' * 78}\n{title}\n{'=' * 78}")
    print(json.dumps(payload, indent=2, default=str))


def main() -> None:
    events = statsbomb.load_open_data(match_id=STATSBOMB_MATCH_ID)
    tracking = metrica.load_open_data(
        match_id=METRICA_MATCH_ID, limit=TRACKING_FRAME_LIMIT
    )

    report("STATSBOMB EVENT METADATA", describe_metadata(events))
    report("METRICA TRACKING METADATA", describe_metadata(tracking))
    report("STATSBOMB NESTED STRUCTURES", describe_event_nesting(events))
    report("METRICA TRACKING SHAPE", describe_tracking_shape(tracking))


if __name__ == "__main__":
    main()
