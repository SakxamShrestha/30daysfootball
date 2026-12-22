# CLAUDE.md — 30 Day Football Analytics Engineering

## Project Goal

Build Stats Perform-grade football data pipelines: ingest heterogeneous event and
tracking feeds (StatsBomb, Opta, Sportec, Metrica, SkillCorner), normalize them to a
single canonical representation, and analyze them with Polars.

## Stack

- Python >= 3.11
- `kloppy` — provider-agnostic loading and coordinate/orientation transforms
- `polars` + `pyarrow` — canonical dataframes and Parquet persistence
- `mplsoccer` — pitch visualization
- `pytest` — verification
- `ruff` + `mypy --strict` — lint and type enforcement

Layout:

```
src/ingestion/   # loaders, normalizer, schema contract
tests/           # pytest boundary + schema assertions
notebooks/       # exploration only, never a source of truth
scripts/         # runnable entrypoints
data/raw/        # provider payloads (gitignored)
data/processed/  # canonical Parquet (gitignored)
```

## BOUNDARY RULES (non-negotiable)

### 1. Coordinate and orientation normalization

Every dataset leaving an ingestion module MUST be transformed to:

- **Pitch dimensions:** a uniform `0.0`–`100.0` plane on both axes. `x` runs along the
  length of the pitch, `y` across the width. Origin is bottom-left, `y` increases
  upward.
- **Orientation:** `Orientation.ACTION_EXECUTING_TEAM`. The team performing the action
  always attacks left-to-right, so `x` increases toward the goal being attacked.

**Tracking exception (verified):** a tracking frame has no action-executing
team, so `ACTION_EXECUTING_TEAM` raises
`ValueError: You must provide the action executing team to determine the
attacking direction`. Tracking datasets use `Orientation.BALL_OWNING_TEAM`
instead, via `TARGET_TRACKING_ORIENTATION`. Pitch dimensions are identical.

This transform is applied once, inside the normalizer, via a single `kloppy`
`transform()` call. Downstream code never flips, scales, or mirrors coordinates again.
Raw provider coordinate systems must not leak past the ingestion layer. Verified
against kloppy 3.19.1:

| provider          | x range       | y range     | origin      | y direction | unit |
| ----------------- | ------------- | ----------- | ----------- | ----------- | ---- |
| StatsBomb         | 0–120         | 0–80        | top-left    | downward    | yards |
| Opta              | 0–100         | 0–100       | bottom-left | upward      | normed |
| Wyscout           | 0–100         | 0–100       | top-left    | downward    | normed |
| Metrica           | 0–1           | 0–1         | top-left    | downward    | normed |
| Sportec (events)  | 0–105         | 0–68        | bottom-left | upward      | metres |
| SkillCorner       | −52.5–52.5    | −34–34      | centre      | upward      | metres |
| Tracab            | −5250–5250    | −3400–3400  | centre      | upward      | centimetres |

Note Sportec **event** data is bottom-left metres; only its tracking feed is
centre-origin.

### 2. Canonical Polars schema

Ingestion returns a `polars.DataFrame` with these columns, in this order, with stable
dtypes:

| column       | dtype     | notes                                              |
| ------------ | --------- | -------------------------------------------------- |
| `match_id`   | `Utf8`    | provider-stable match identifier                   |
| `period`     | `Int8`    | 1-indexed period id                                |
| `timestamp`  | `Float64` | seconds elapsed within the period                  |
| `team_id`    | `Utf8`    | team performing the action                         |
| `player_id`  | `Utf8`    | nullable (e.g. period start/end records)           |
| `event_type` | `Utf8`    | uppercase kloppy event type name                   |
| `x`          | `Float64` | 0-100, nullable when the event has no location     |
| `y`          | `Float64` | 0-100, nullable                                    |
| `end_x`      | `Float64` | 0-100, nullable (passes, carries, shots)           |
| `end_y`      | `Float64` | 0-100, nullable                                    |
| `qualifiers` | `List[Utf8]` | flattened qualifier names, uppercase            |
| `freeze_frame` | `Utf8` | JSON-encoded freeze-frame players, null when absent |

Additional provider-specific fields are permitted only as extra columns appended
after the canonical block, never as replacements or reorderings.

### 3. Mandatory test assertions

Every ingestion module ships with `pytest` coverage asserting, on non-null rows:

- `0 <= x <= 100` and `0 <= y <= 100` (same for `end_x` / `end_y`)
- Shots satisfy `x > 50` — under `ACTION_EXECUTING_TEAM` the shooting team always
  attacks toward the right-hand goal, so a shot in the defensive half signals a broken
  orientation transform.
- Schema integrity: canonical column names, order, and dtypes match the contract.
- Orientation consistency across periods: second-half coordinates must not mirror the
  first half for the same team.

Coverage floor is 80%.

**Two verified provider exceptions**, both discovered on Day 2 against kloppy's bundled
samples. Neither may be fixed by coercing the data:

1. **Out-of-play events leave the plane.** Opta records `BALL_OUT` at the ball's real
   position, which is past the touchline (`y = 101.8` and `y = -1.8` in the sample). The
   range assertion exempts `OUT_OF_PLAY_EVENT_TYPES` and bounds them by
   `OUT_OF_PLAY_TOLERANCE` instead, so a genuinely broken transform still fails.
2. **Some events carry no team.** Sportec emits 4 of 29 sample events with `team = None`,
   one of them with coordinates. `ACTION_EXECUTING_TEAM` cannot derive an attacking
   direction for those, so `transform()` raises. `normalize_events()` refuses such a
   dataset by default and names the offending count and event types; dropping them
   requires the explicit `drop_teamless_events=True` opt-in.

## Conventions

- Strict type hints on every function; `mypy --strict` must pass.
- Validate inputs explicitly at module boundaries and raise with actionable messages.
  Never silently coerce or swallow provider inconsistencies.
- Small, focused, pure functions. No monolithic scripts. No in-place mutation of
  dataframes or kloppy datasets — transforms return new objects.
- Notebooks are scratch space. Any logic that matters gets extracted into
  `src/ingestion/` with a test.

## Commands

```bash
pytest                       # tests
pytest --cov=src --cov-report=term-missing
ruff check . && ruff format .
mypy src tests
```
