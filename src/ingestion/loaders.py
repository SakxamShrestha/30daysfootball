"""Thin provider loaders.

Each function wraps exactly one kloppy deserializer and returns the raw
dataset in the provider's own coordinate space. Loaders deliberately do no
coordinate work: the single sanctioned ``transform()`` call lives in the
normalizer (see boundary rule 1 in CLAUDE.md). Keeping loaders dumb means a
coordinate bug has exactly one place to hide.

Verified against kloppy 3.19.1: omitting ``coordinates`` makes kloppy
silently rebase every provider onto its own 0-1 top-left plane at load time.
That is a coordinate transform, so each loader passes its provider code
explicitly and the raw space survives to the normalizer intact.

The only logic here is boundary validation: every path is checked before
kloppy touches it, and every provider failure is re-raised as
``ProviderLoadError`` with the provider name and the offending path in the
message.
"""

from __future__ import annotations

from collections.abc import Callable
from os import PathLike
from pathlib import Path
from typing import TypeVar

from kloppy import metrica, opta, sportec, statsbomb
from kloppy.domain import Dataset, EventDataset, Provider, TrackingDataset

#: Anything accepted as a filesystem location by these loaders.
PathLikeStr = str | PathLike[str]

DatasetT = TypeVar("DatasetT", bound=Dataset)

#: Passed to every kloppy deserializer to suppress its implicit normalization.
_RAW_COORDINATES: dict[str, str] = {
    "StatsBomb": Provider.STATSBOMB.value,
    "Opta": Provider.OPTA.value,
    "Metrica": Provider.METRICA.value,
    "Sportec": Provider.SPORTEC.value,
}


class ProviderLoadError(RuntimeError):
    """Raised when a provider payload cannot be located, read, or parsed."""


def _validate_path(path: PathLikeStr, *, provider: str, role: str) -> Path:
    """Return ``path`` as a readable file, or raise with an actionable message."""
    resolved = Path(path)

    if not resolved.exists():
        raise ProviderLoadError(
            f"{provider}: {role} payload not found at {resolved}. "
            f"Check the path, or download the payload into data/raw/."
        )
    if not resolved.is_file():
        raise ProviderLoadError(
            f"{provider}: {role} payload at {resolved} is a directory, not a file. "
            f"Point at the payload itself."
        )
    if resolved.stat().st_size == 0:
        raise ProviderLoadError(
            f"{provider}: {role} payload at {resolved} is empty (0 bytes). "
            f"The download most likely failed."
        )
    return resolved


def _load(
    deserialize: Callable[[], DatasetT],
    *,
    provider: str,
    paths: tuple[Path, ...],
) -> DatasetT:
    """Run a kloppy deserializer, converting any failure into ProviderLoadError."""
    listed = ", ".join(str(path) for path in paths)

    try:
        dataset = deserialize()
    except ProviderLoadError:
        raise
    except Exception as error:  # kloppy raises many unrelated parser types
        raise ProviderLoadError(
            f"{provider}: failed to parse payload(s) {listed}: {error}"
        ) from error

    if not dataset.records:
        raise ProviderLoadError(
            f"{provider}: payload(s) {listed} parsed but produced zero records. "
            f"The file is readable but holds no match data."
        )
    return dataset


def load_statsbomb(
    event_data: PathLikeStr,
    lineup_data: PathLikeStr,
    three_sixty_data: PathLikeStr | None = None,
) -> EventDataset:
    """Load one StatsBomb match in its native 120x80 top-left-origin space."""
    provider = "StatsBomb"
    event_path = _validate_path(event_data, provider=provider, role="event")
    lineup_path = _validate_path(lineup_data, provider=provider, role="lineup")

    paths: tuple[Path, ...] = (event_path, lineup_path)
    three_sixty_path: Path | None = None
    if three_sixty_data is not None:
        three_sixty_path = _validate_path(
            three_sixty_data, provider=provider, role="360 freeze-frame"
        )
        paths = (*paths, three_sixty_path)

    return _load(
        lambda: statsbomb.load(
            event_data=event_path,
            lineup_data=lineup_path,
            three_sixty_data=three_sixty_path,
            coordinates=_RAW_COORDINATES[provider],
        ),
        provider=provider,
        paths=paths,
    )


def load_opta(f7_data: PathLikeStr, f24_data: PathLikeStr) -> EventDataset:
    """Load one Opta match in its native 0-100 space."""
    provider = "Opta"
    f7_path = _validate_path(f7_data, provider=provider, role="F7 metadata")
    f24_path = _validate_path(f24_data, provider=provider, role="F24 event")

    return _load(
        lambda: opta.load(
            f7_data=f7_path,
            f24_data=f24_path,
            coordinates=_RAW_COORDINATES[provider],
        ),
        provider=provider,
        paths=(f7_path, f24_path),
    )


def load_metrica_tracking(
    home_data: PathLikeStr,
    away_data: PathLikeStr,
    sample_rate: float | None = None,
    limit: int | None = None,
) -> TrackingDataset:
    """Load one Metrica match's tracking frames in their native 0-1 space."""
    provider = "Metrica"
    home_path = _validate_path(home_data, provider=provider, role="home tracking")
    away_path = _validate_path(away_data, provider=provider, role="away tracking")

    return _load(
        lambda: metrica.load_tracking_csv(
            home_data=home_path,
            away_data=away_path,
            sample_rate=sample_rate,
            limit=limit,
            coordinates=_RAW_COORDINATES[provider],
        ),
        provider=provider,
        paths=(home_path, away_path),
    )


def load_sportec(event_data: PathLikeStr, meta_data: PathLikeStr) -> EventDataset:
    """Load one Sportec match in its native metric space.

    Verified against kloppy 3.19.1: Sportec *event* data is bottom-left origin
    in metres (0-105 by 0-68), not centre-origin. Sportec *tracking* is the
    centre-origin feed. Getting this backwards silently shifts every event by
    half a pitch, so the distinction is recorded here rather than assumed.
    """
    provider = "Sportec"
    event_path = _validate_path(event_data, provider=provider, role="event")
    meta_path = _validate_path(meta_data, provider=provider, role="metadata")

    return _load(
        lambda: sportec.load_event(
            event_data=event_path,
            meta_data=meta_path,
            coordinates=_RAW_COORDINATES[provider],
        ),
        provider=provider,
        paths=(event_path, meta_path),
    )
