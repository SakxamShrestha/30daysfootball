"""Day 1 boundary tests: provider loaders stay dumb and fail loudly.

Two properties are under test:

1. Every loader validates its inputs and raises ``ProviderLoadError`` with a
   message naming both the provider and the offending path.
2. Every loader returns a non-empty kloppy dataset in the provider's *raw*
   coordinate system. Normalization is the normalizer's job (Day 2); a loader
   that transforms here would hide which provider space the payload came from.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from kloppy.domain import EventDataset, Origin, Provider, TrackingDataset

from ingestion.coordinates import TARGET_COORDINATE_SYSTEM
from ingestion.loaders import (
    ProviderLoadError,
    _load,
    load_metrica_tracking,
    load_opta,
    load_sportec,
    load_statsbomb,
)

# --- Missing input validation ----------------------------------------------


def test_statsbomb_raises_naming_provider_and_path(missing_path: Path) -> None:
    # Arrange / Act / Assert
    with pytest.raises(ProviderLoadError) as excinfo:
        load_statsbomb(event_data=missing_path, lineup_data=missing_path)

    message = str(excinfo.value)
    assert "statsbomb" in message.lower()
    assert str(missing_path) in message


def test_opta_raises_naming_provider_and_path(missing_path: Path) -> None:
    with pytest.raises(ProviderLoadError) as excinfo:
        load_opta(f7_data=missing_path, f24_data=missing_path)

    message = str(excinfo.value)
    assert "opta" in message.lower()
    assert str(missing_path) in message


def test_metrica_raises_naming_provider_and_path(missing_path: Path) -> None:
    with pytest.raises(ProviderLoadError) as excinfo:
        load_metrica_tracking(home_data=missing_path, away_data=missing_path)

    message = str(excinfo.value)
    assert "metrica" in message.lower()
    assert str(missing_path) in message


def test_sportec_raises_naming_provider_and_path(missing_path: Path) -> None:
    with pytest.raises(ProviderLoadError) as excinfo:
        load_sportec(event_data=missing_path, meta_data=missing_path)

    message = str(excinfo.value)
    assert "sportec" in message.lower()
    assert str(missing_path) in message


def test_missing_second_argument_is_reported_not_the_first(
    statsbomb_paths: tuple[Path, Path, Path], missing_path: Path
) -> None:
    """A valid first path must not mask an invalid second one."""
    event_data, _lineup, _360 = statsbomb_paths

    with pytest.raises(ProviderLoadError) as excinfo:
        load_statsbomb(event_data=event_data, lineup_data=missing_path)

    assert str(missing_path) in str(excinfo.value)


def test_unreadable_payload_raises_provider_load_error(tmp_path: Path) -> None:
    """A file that exists but is not valid provider data must raise, not return."""
    corrupt = tmp_path / "corrupt_event.json"
    corrupt.write_text("{ this is not statsbomb json", encoding="utf-8")

    with pytest.raises(ProviderLoadError) as excinfo:
        load_statsbomb(event_data=corrupt, lineup_data=corrupt)

    assert str(corrupt) in str(excinfo.value)


# --- Happy path: non-empty dataset in the raw provider space ----------------


def test_statsbomb_returns_non_empty_raw_dataset(
    statsbomb_paths: tuple[Path, Path, Path],
) -> None:
    event_data, lineup_data, three_sixty_data = statsbomb_paths

    dataset = load_statsbomb(
        event_data=event_data,
        lineup_data=lineup_data,
        three_sixty_data=three_sixty_data,
    )

    assert isinstance(dataset, EventDataset)
    assert len(dataset.records) > 0
    assert dataset.metadata.provider is Provider.STATSBOMB


def test_opta_returns_non_empty_raw_dataset(opta_paths: tuple[Path, Path]) -> None:
    f7_data, f24_data = opta_paths

    dataset = load_opta(f7_data=f7_data, f24_data=f24_data)

    assert isinstance(dataset, EventDataset)
    assert len(dataset.records) > 0
    assert dataset.metadata.provider is Provider.OPTA


def test_metrica_returns_non_empty_tracking_dataset(
    metrica_tracking_paths: tuple[Path, Path],
) -> None:
    home_data, away_data = metrica_tracking_paths

    dataset = load_metrica_tracking(home_data=home_data, away_data=away_data)

    assert isinstance(dataset, TrackingDataset)
    assert len(dataset.records) > 0
    assert dataset.metadata.provider is Provider.METRICA


def test_sportec_returns_non_empty_raw_dataset(sportec_paths: tuple[Path, Path]) -> None:
    event_data, meta_data = sportec_paths

    dataset = load_sportec(event_data=event_data, meta_data=meta_data)

    assert isinstance(dataset, EventDataset)
    assert len(dataset.records) > 0
    assert dataset.metadata.provider is Provider.SPORTEC


# --- Loaders must not normalize --------------------------------------------


def test_loaders_preserve_distinct_raw_coordinate_systems(
    statsbomb_paths: tuple[Path, Path, Path],
    opta_paths: tuple[Path, Path],
) -> None:
    """Each provider keeps its own coordinate space until the normalizer runs."""
    event_data, lineup_data, _360 = statsbomb_paths
    f7_data, f24_data = opta_paths

    statsbomb = load_statsbomb(event_data=event_data, lineup_data=lineup_data)
    opta = load_opta(f7_data=f7_data, f24_data=f24_data)

    statsbomb_system = statsbomb.metadata.coordinate_system
    opta_system = opta.metadata.coordinate_system

    assert statsbomb_system.provider is Provider.STATSBOMB
    assert opta_system.provider is Provider.OPTA
    assert statsbomb_system != opta_system


def test_statsbomb_keeps_its_native_pitch_dimensions(
    statsbomb_paths: tuple[Path, Path, Path],
) -> None:
    """StatsBomb's 120x80 top-left space must survive the loader untouched."""
    event_data, lineup_data, _360 = statsbomb_paths

    dataset = load_statsbomb(event_data=event_data, lineup_data=lineup_data)

    system = dataset.metadata.coordinate_system
    pitch = system.pitch_dimensions
    assert (pitch.x_dim.min, pitch.x_dim.max) == (0.0, 120.0)
    assert (pitch.y_dim.min, pitch.y_dim.max) == (0.0, 80.0)
    assert system.origin is Origin.TOP_LEFT


def test_opta_keeps_its_native_pitch_dimensions(opta_paths: tuple[Path, Path]) -> None:
    """Opta's 0-100 bottom-left space must survive the loader untouched."""
    f7_data, f24_data = opta_paths

    dataset = load_opta(f7_data=f7_data, f24_data=f24_data)

    system = dataset.metadata.coordinate_system
    pitch = system.pitch_dimensions
    assert (pitch.x_dim.min, pitch.x_dim.max) == (0.0, 100.0)
    assert (pitch.y_dim.min, pitch.y_dim.max) == (0.0, 100.0)
    assert system.origin is Origin.BOTTOM_LEFT


def test_no_loader_emits_the_canonical_target_space(
    statsbomb_paths: tuple[Path, Path, Path],
    opta_paths: tuple[Path, Path],
    sportec_paths: tuple[Path, Path],
) -> None:
    """Normalization is the normalizer's job; no loader may do it early.

    kloppy rebases silently onto its own 0-1 plane when ``coordinates`` is
    omitted, which would make every provider look identical here. This test is
    what catches that regression.
    """
    event_data, lineup_data, _360 = statsbomb_paths
    f7_data, f24_data = opta_paths
    sportec_event, sportec_meta = sportec_paths

    datasets = [
        load_statsbomb(event_data=event_data, lineup_data=lineup_data),
        load_opta(f7_data=f7_data, f24_data=f24_data),
        load_sportec(event_data=sportec_event, meta_data=sportec_meta),
    ]

    systems = [dataset.metadata.coordinate_system for dataset in datasets]
    assert all(system != TARGET_COORDINATE_SYSTEM for system in systems)
    assert len({repr(system) for system in systems}) == len(systems)


# --- Remaining validation branches ------------------------------------------


def test_directory_instead_of_file_is_rejected(tmp_path: Path) -> None:
    """Pointing at a folder is a common slip and must be named as such."""
    folder = tmp_path / "statsbomb"
    folder.mkdir()

    with pytest.raises(ProviderLoadError, match="directory, not a file"):
        load_statsbomb(event_data=folder, lineup_data=folder)


def test_empty_payload_is_rejected(tmp_path: Path) -> None:
    """A 0-byte file usually means a failed download, not a match with no events."""
    empty = tmp_path / "opta_f24.xml"
    empty.touch()

    with pytest.raises(ProviderLoadError, match="empty"):
        load_opta(f7_data=empty, f24_data=empty)


def test_parsed_but_record_less_payload_is_rejected() -> None:
    """A readable payload holding zero records is an error, not an empty success."""

    class _RecordLessDataset:
        records: list[object] = []

    with pytest.raises(ProviderLoadError, match="zero records"):
        _load(
            lambda: _RecordLessDataset(),
            provider="StatsBomb",
            paths=(Path("fake.json"),),
        )
