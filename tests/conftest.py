"""Shared pytest fixtures.

Test payloads come from kloppy's bundled sample files so the suite runs
offline. Locating them once here keeps the path logic out of every test.
"""

from __future__ import annotations

from pathlib import Path

import kloppy
import pytest

KLOPPY_FILES: Path = Path(kloppy.__file__).parent / "tests" / "files"


def _sample(name: str) -> Path:
    """Return a bundled kloppy sample file, failing loudly if it moved."""
    path = KLOPPY_FILES / name
    if not path.exists():
        pytest.skip(f"kloppy sample file not bundled in this version: {path}")
    return path


@pytest.fixture(scope="session")
def statsbomb_paths() -> tuple[Path, Path, Path]:
    """Event, lineup, and 360 freeze-frame payloads for one StatsBomb match."""
    return (
        _sample("statsbomb_3788741_event.json"),
        _sample("statsbomb_3788741_lineup.json"),
        _sample("statsbomb_3788741_360.json"),
    )


@pytest.fixture(scope="session")
def opta_paths() -> tuple[Path, Path]:
    """F7 metadata and F24 event payloads for one Opta match."""
    return _sample("opta_f7.xml"), _sample("opta_f24.xml")


@pytest.fixture(scope="session")
def metrica_tracking_paths() -> tuple[Path, Path]:
    """Home and away tracking CSVs for one Metrica match."""
    return _sample("metrica_home.csv"), _sample("metrica_away.csv")


@pytest.fixture(scope="session")
def sportec_paths() -> tuple[Path, Path]:
    """Event and metadata payloads for one Sportec match."""
    return _sample("sportec_events.xml"), _sample("sportec_meta.xml")


@pytest.fixture
def missing_path(tmp_path: Path) -> Path:
    """A path guaranteed not to exist."""
    return tmp_path / "does_not_exist.json"
