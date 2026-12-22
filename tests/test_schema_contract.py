"""Day 2: the normalizer honours the canonical schema contract.

These tests are deliberately provider-parametrized. The entire point of the
normalizer is that a StatsBomb frame and an Opta frame become
indistinguishable at the schema level, so every assertion that can run
against both, does.

Boundary assertions that belong to the wider mandatory suite (coordinate
range, shot half, period mirroring) live in ``tests/test_boundaries.py``.
What is asserted here is narrower: columns, order, dtypes, and the handful
of per-field invariants the normalizer itself is responsible for.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import polars as pl
import pytest
from kloppy.domain import EventDataset

from ingestion.coordinates import TARGET_COORDINATE_SYSTEM, TARGET_ORIENTATION
from ingestion.loaders import load_metrica_tracking, load_opta, load_sportec, load_statsbomb
from ingestion.normalizer import NormalizationError, normalize_events
from ingestion.schema import (
    CANONICAL_COLUMNS,
    CANONICAL_SCHEMA,
    COORDINATE_COLUMNS,
    OUT_OF_PLAY_EVENT_TYPES,
    OUT_OF_PLAY_TOLERANCE,
    PITCH_MAX,
    PITCH_MIN,
)

STATSBOMB_MATCH_ID = "3788741"
OPTA_MATCH_ID = "1059956"

#: Events are timestamped within their period, so every period's earliest
#: event must land inside the opening minute.
FIRST_EVENT_MAX_SECONDS = 60.0


def _numeric(value: object) -> float:
    """Narrow a Polars aggregate to a float.

    ``Series.min()`` is typed as a union spanning dates, strings, and None
    because it is generic over every dtype. The columns asserted on here are
    Float64 by contract, so narrowing is safe — and the assertion makes a
    contract regression fail here rather than as a confusing operator error.
    """
    assert isinstance(value, (int, float)), f"expected a numeric aggregate, got {value!r}"
    return float(value)


@pytest.fixture(scope="module")
def statsbomb_frame(statsbomb_paths: tuple[Path, Path, Path]) -> pl.DataFrame:
    """Canonical frame for one StatsBomb match, including 360 freeze frames."""
    event_path, lineup_path, three_sixty_path = statsbomb_paths
    dataset = load_statsbomb(event_path, lineup_path, three_sixty_path)
    return normalize_events(dataset, match_id=STATSBOMB_MATCH_ID)


@pytest.fixture(scope="module")
def opta_frame(opta_paths: tuple[Path, Path]) -> pl.DataFrame:
    """Canonical frame for one Opta match."""
    f7_path, f24_path = opta_paths
    dataset = load_opta(f7_path, f24_path)
    return normalize_events(dataset, match_id=OPTA_MATCH_ID)


@pytest.fixture(params=["statsbomb", "opta"])
def canonical_frame(
    request: pytest.FixtureRequest,
    statsbomb_frame: pl.DataFrame,
    opta_frame: pl.DataFrame,
) -> pl.DataFrame:
    """Each provider's canonical frame, so every test runs against both."""
    frames = {"statsbomb": statsbomb_frame, "opta": opta_frame}
    return frames[str(request.param)]


# --- Schema integrity -------------------------------------------------------


def test_column_names_and_order_match_the_contract(canonical_frame: pl.DataFrame) -> None:
    columns = tuple(canonical_frame.columns)

    assert columns[: len(CANONICAL_COLUMNS)] == CANONICAL_COLUMNS


def test_dtypes_match_the_contract(canonical_frame: pl.DataFrame) -> None:
    # Arrange
    expected = {
        name: pl.datatypes.parse_into_dtype(dtype) for name, dtype in CANONICAL_SCHEMA.items()
    }

    # Act
    actual = dict(canonical_frame.schema)

    # Assert
    for name, dtype in expected.items():
        assert actual[name] == dtype, f"{name}: expected {dtype}, got {actual[name]}"


def test_providers_produce_identical_schemas(
    statsbomb_frame: pl.DataFrame, opta_frame: pl.DataFrame
) -> None:
    """The headline Day-2 claim: two dialects, one schema."""
    assert dict(statsbomb_frame.schema) == dict(opta_frame.schema)


def test_frame_is_not_empty(canonical_frame: pl.DataFrame) -> None:
    assert canonical_frame.height > 0


# --- Per-field invariants ---------------------------------------------------


def test_match_id_is_constant_and_matches_the_argument(
    statsbomb_frame: pl.DataFrame,
) -> None:
    assert statsbomb_frame["match_id"].unique().to_list() == [STATSBOMB_MATCH_ID]


def test_periods_are_positive_and_contiguous(canonical_frame: pl.DataFrame) -> None:
    periods = sorted(canonical_frame["period"].unique().to_list())

    assert periods == list(range(1, len(periods) + 1))


def test_timestamps_are_non_negative_seconds(canonical_frame: pl.DataFrame) -> None:
    assert _numeric(canonical_frame["timestamp"].min()) >= 0.0


def test_timestamps_restart_each_period(statsbomb_frame: pl.DataFrame) -> None:
    """``timestamp`` is seconds *within* the period, not since kickoff."""
    per_period_min = statsbomb_frame.group_by("period").agg(pl.col("timestamp").min())

    assert _numeric(per_period_min["timestamp"].max()) < FIRST_EVENT_MAX_SECONDS


def test_team_id_is_never_null(canonical_frame: pl.DataFrame) -> None:
    assert canonical_frame["team_id"].null_count() == 0


def test_event_type_is_uppercase(canonical_frame: pl.DataFrame) -> None:
    event_types = canonical_frame["event_type"].unique().to_list()

    assert all(name == name.upper() for name in event_types)


def test_coordinates_are_on_the_canonical_plane(canonical_frame: pl.DataFrame) -> None:
    """In-play events sit strictly on the 0-100 plane."""
    in_play = canonical_frame.filter(~pl.col("event_type").is_in(list(OUT_OF_PLAY_EVENT_TYPES)))

    for column in COORDINATE_COLUMNS:
        values = in_play[column].drop_nulls()
        if values.is_empty():
            continue
        assert _numeric(values.min()) >= PITCH_MIN, f"{column} below {PITCH_MIN}"
        assert _numeric(values.max()) <= PITCH_MAX, f"{column} above {PITCH_MAX}"


def test_out_of_play_events_stay_within_tolerance(canonical_frame: pl.DataFrame) -> None:
    """BALL_OUT may cross the line, but only just.

    Opta records the ball's real position when it leaves the pitch, so these
    rows are legitimately outside 0-100. Bounding them still catches a broken
    transform, which overshoots by orders of magnitude rather than metres.
    """
    out_of_play = canonical_frame.filter(pl.col("event_type").is_in(list(OUT_OF_PLAY_EVENT_TYPES)))
    if out_of_play.is_empty():
        pytest.skip("this provider's sample holds no out-of-play events")

    for column in COORDINATE_COLUMNS:
        values = out_of_play[column].drop_nulls()
        if values.is_empty():
            continue
        floor = PITCH_MIN - OUT_OF_PLAY_TOLERANCE
        ceiling = PITCH_MAX + OUT_OF_PLAY_TOLERANCE
        assert _numeric(values.min()) >= floor, f"{column} far below pitch"
        assert _numeric(values.max()) <= ceiling, f"{column} far above pitch"


def test_passes_carry_an_end_location(canonical_frame: pl.DataFrame) -> None:
    passes = canonical_frame.filter(pl.col("event_type") == "PASS")

    assert passes.height > 0
    assert passes["end_x"].null_count() < passes.height


def test_qualifiers_are_uppercase_string_lists(canonical_frame: pl.DataFrame) -> None:
    exploded = canonical_frame["qualifiers"].explode().drop_nulls().unique().to_list()

    assert exploded, "expected at least one qualifier across a full match"
    assert all(name == name.upper() for name in exploded)


def test_freeze_frame_is_parseable_json_when_present(
    statsbomb_frame: pl.DataFrame,
) -> None:
    present = statsbomb_frame["freeze_frame"].drop_nulls().to_list()
    assert present, "the StatsBomb 360 payload should yield freeze frames"

    decoded = json.loads(present[0])

    assert isinstance(decoded, list)
    assert {"player_id", "team_id", "x", "y"} <= set(decoded[0])


def test_freeze_frame_coordinates_are_normalized(statsbomb_frame: pl.DataFrame) -> None:
    """Freeze-frame players ride the same transform as the event itself."""
    present = statsbomb_frame["freeze_frame"].drop_nulls().to_list()
    players = json.loads(present[0])

    for player in players:
        assert PITCH_MIN <= player["x"] <= PITCH_MAX
        assert PITCH_MIN <= player["y"] <= PITCH_MAX


# --- Immutability -----------------------------------------------------------


def test_normalizing_does_not_mutate_the_source_dataset(
    statsbomb_paths: tuple[Path, Path, Path],
) -> None:
    """Boundary rule: transforms return new objects, never mutate in place."""
    # Arrange
    event_path, lineup_path, _ = statsbomb_paths
    dataset = load_statsbomb(event_path, lineup_path)
    original_system = dataset.metadata.coordinate_system
    original_first_point = dataset.events[0].coordinates

    # Act
    normalize_events(dataset, match_id=STATSBOMB_MATCH_ID)

    # Assert
    assert dataset.metadata.coordinate_system is original_system
    assert dataset.events[0].coordinates == original_first_point


def test_repeated_normalization_is_deterministic(
    statsbomb_paths: tuple[Path, Path, Path],
) -> None:
    event_path, lineup_path, _ = statsbomb_paths
    dataset = load_statsbomb(event_path, lineup_path)

    first = normalize_events(dataset, match_id=STATSBOMB_MATCH_ID)
    second = normalize_events(dataset, match_id=STATSBOMB_MATCH_ID)

    assert first.equals(second)


# --- Boundary validation ----------------------------------------------------


def test_blank_match_id_raises(statsbomb_paths: tuple[Path, Path, Path]) -> None:
    event_path, lineup_path, _ = statsbomb_paths
    dataset = load_statsbomb(event_path, lineup_path)

    with pytest.raises(NormalizationError, match="match_id"):
        normalize_events(dataset, match_id="   ")


def test_absent_match_id_with_no_provider_id_raises(
    statsbomb_paths: tuple[Path, Path, Path],
) -> None:
    """StatsBomb metadata carries no game_id, so the caller must supply one."""
    event_path, lineup_path, _ = statsbomb_paths
    dataset = load_statsbomb(event_path, lineup_path)
    assert dataset.metadata.game_id is None

    with pytest.raises(NormalizationError, match="match_id"):
        normalize_events(dataset)


def test_match_id_falls_back_to_provider_game_id(
    sportec_paths: tuple[Path, Path],
) -> None:
    """Sportec metadata does carry a stable game_id, so no argument is needed."""
    event_path, meta_path = sportec_paths
    dataset = load_sportec(event_path, meta_path)

    frame = normalize_events(dataset, drop_teamless_events=True)

    assert frame["match_id"].unique().to_list() == [dataset.metadata.game_id]


def test_teamless_events_are_refused_by_default(
    sportec_paths: tuple[Path, Path],
) -> None:
    """Rows are never dropped silently; the caller must opt in."""
    event_path, meta_path = sportec_paths
    dataset = load_sportec(event_path, meta_path)

    with pytest.raises(NormalizationError, match="carry no team"):
        normalize_events(dataset)


def test_dropping_teamless_events_removes_exactly_those_rows(
    sportec_paths: tuple[Path, Path],
) -> None:
    event_path, meta_path = sportec_paths
    dataset = load_sportec(event_path, meta_path)
    teamless_count = sum(1 for event in dataset.events if event.team is None)
    assert teamless_count > 0, "the Sportec sample is expected to hold team-less events"

    frame = normalize_events(dataset, drop_teamless_events=True)

    assert frame.height == len(dataset.events) - teamless_count


def test_wrong_dataset_type_raises(
    metrica_tracking_paths: tuple[Path, Path],
) -> None:
    """Tracking needs BALL_OWNING_TEAM, so it cannot use this entrypoint."""
    home_path, away_path = metrica_tracking_paths
    dataset = load_metrica_tracking(home_path, away_path, limit=10)

    with pytest.raises(NormalizationError, match="EventDataset"):
        normalize_events(dataset, match_id="metrica-1")


# --- The single transform ---------------------------------------------------


def test_normalizer_applies_exactly_one_transform(
    monkeypatch: pytest.MonkeyPatch, statsbomb_paths: tuple[Path, Path, Path]
) -> None:
    """Boundary rule 1: one transform() call, in one place, with both targets."""
    # Arrange
    event_path, lineup_path, _ = statsbomb_paths
    dataset = load_statsbomb(event_path, lineup_path)
    calls: list[dict[str, object]] = []
    original: Callable[..., EventDataset] = EventDataset.transform

    def spy(self: EventDataset, **kwargs: object) -> EventDataset:
        calls.append(kwargs)
        return original(self, **kwargs)

    monkeypatch.setattr(EventDataset, "transform", spy)

    # Act
    normalize_events(dataset, match_id=STATSBOMB_MATCH_ID)

    # Assert
    assert len(calls) == 1
    assert calls[0]["to_coordinate_system"] is TARGET_COORDINATE_SYSTEM
    assert calls[0]["to_orientation"] is TARGET_ORIENTATION
