# 30 Days of Football Data Engineering

Ingest heterogeneous football event and tracking feeds, normalize them to a single
canonical representation, and analyze them with Polars.

The hard part of football analytics is not the modelling. It is that every data provider
describes the pitch differently, and nothing downstream can be trusted until that is
fixed in exactly one place.

**Status:** day 2 of 30. Ingestion and normalization are complete and tested; modelling
begins at day 8. See [`docs/30-day-plan.md`](docs/30-day-plan.md) for the full schedule.

---

## The problem

A provider file says an event happened at `(50, 20)`. That is meaningless on its own,
because every provider measures the pitch from a different corner, in different units.
These are the real coordinate spaces, read directly from `kloppy`'s own definitions:

| Provider         | x range      | y range      | Origin      | y direction | Unit        |
| ---------------- | ------------ | ------------ | ----------- | ----------- | ----------- |
| StatsBomb        | 0 – 120      | 0 – 80       | top-left    | downward    | yards       |
| Opta             | 0 – 100      | 0 – 100      | bottom-left | upward      | normed      |
| Wyscout          | 0 – 100      | 0 – 100      | top-left    | downward    | normed      |
| Metrica          | 0 – 1        | 0 – 1        | top-left    | downward    | normed      |
| Sportec (events) | 0 – 105      | 0 – 68       | bottom-left | upward      | metres      |
| SkillCorner      | −52.5 – 52.5 | −34 – 34     | centre      | upward      | metres      |
| Tracab           | −5250 – 5250 | −3400 – 3400 | centre      | upward      | centimetres |

No two agree completely. Opta and Wyscout share a 0–100 scale but invert the y axis
relative to each other.

There is a second, subtler problem. Raw feeds record where the ball was on the camera's
pitch, so a team attacks left-to-right in one half and right-to-left in the other.
Without correcting that, a shot map comes out as two clusters at opposite ends.

## The contract

Every dataset leaving the ingestion layer is transformed to:

- **Pitch:** a uniform `0.0`–`100.0` plane on both axes, origin bottom-left, `y`
  increasing upward.
- **Orientation:** `ACTION_EXECUTING_TEAM` — the team performing the action always
  attacks toward `+x`, so `x > 50` means "in the opponent's half" in both halves, for
  both teams. Tracking frames have no action-executing team and use `BALL_OWNING_TEAM`
  instead.

This happens in a single `kloppy` `transform()` call inside `src/ingestion/normalizer.py`.
Loaders stay deliberately dumb and return raw provider space; nothing downstream ever
flips, scales, or mirrors a coordinate again. A coordinate bug therefore has exactly one
place to hide — and a test asserts that the call happens exactly once.

Ingestion returns a `polars.DataFrame` with a fixed column block:

| Column           | Type         | Notes                                               |
| ---------------- | ------------ | --------------------------------------------------- |
| `match_id`       | `Utf8`       | provider-stable match identifier                    |
| `period`         | `Int8`       | 1-indexed period id                                 |
| `timestamp`      | `Float64`    | seconds elapsed **within** the period               |
| `team_id`        | `Utf8`       | team performing the action                          |
| `player_id`      | `Utf8`       | nullable (period start/end records)                 |
| `event_type`     | `Utf8`       | uppercase kloppy event type name                    |
| `x`, `y`         | `Float64`    | 0–100, nullable when the event has no location      |
| `end_x`, `end_y` | `Float64`    | 0–100, nullable (passes, carries, shots)            |
| `qualifiers`     | `List[Utf8]` | flattened qualifier names, uppercase                |
| `freeze_frame`   | `Utf8`       | JSON-encoded freeze-frame players, null when absent |

## Quickstart

Requires Python 3.11 or newer.

```bash
git clone https://github.com/SakxamShrestha/30daysfootball.git
cd 30daysfootball
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

The test suite runs entirely offline against sample payloads bundled with `kloppy`, so no
data download or API key is needed to verify the pipeline.

```python
import polars as pl

from ingestion.loaders import load_statsbomb
from ingestion.normalizer import normalize_events

dataset = load_statsbomb(event_data=..., lineup_data=..., three_sixty_data=...)
frame = normalize_events(dataset, match_id="3788741")

frame.filter(pl.col("event_type") == "SHOT").select("x", "y", "qualifiers")
```

## Provider quirks found so far

Both were caught by tests rather than documentation, and neither is resolved by adjusting
the numbers — silently coercing provider data is how a pipeline starts lying.

**Out-of-play events leave the pitch.** Opta records `BALL_OUT` at the ball's genuine
position, past the touchline: `y = 101.8` and `y = -1.8` in the sample match. That is
correct data on a scale that nominally stops at 100. The range assertion exempts
out-of-play event types within a bounded tolerance, so a genuinely broken transform —
which overshoots by orders of magnitude — still fails loudly.

**Some events belong to no team.** Sportec emits 4 of 29 sample events with no team
attached, one of them carrying coordinates. `ACTION_EXECUTING_TEAM` cannot derive an
attacking direction for those, so `transform()` raises. `normalize_events()` refuses such
a dataset by default and reports the count and event types; discarding them requires an
explicit `drop_teamless_events=True`. Rows never disappear silently.

## Layout

```
src/ingestion/   # loaders, normalizer, schema contract, coordinate targets
tests/           # boundary and schema-contract assertions
scripts/         # runnable entrypoints
docs/            # the 30-day plan and architecture notes
notebooks/       # exploration only, never a source of truth
data/raw/        # provider payloads (gitignored)
data/processed/  # canonical Parquet (gitignored)
```

## Commands

```bash
pytest                                        # tests
pytest --cov=src --cov-report=term-missing    # coverage, floor is 80%
ruff check . && ruff format .                 # lint and format
mypy src tests                                # strict type checking
```

Current state: 53 tests passing, 98% coverage, `mypy --strict` and `ruff` clean.

## Stack

[`kloppy`](https://github.com/PySport/kloppy) for provider-agnostic loading and
coordinate transforms · [`polars`](https://pola.rs) and `pyarrow` for canonical frames
and Parquet · [`mplsoccer`](https://github.com/andrewRowlinson/mplsoccer) for pitch
visualization · `pytest`, `ruff`, and `mypy --strict` for verification.
