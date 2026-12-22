# 30-Day Sports Analytics Engineering Plan

Derived from `Stats Perform Portfolio & 30-Day Sports Analytics Roadmap.pdf`, adapted to
this repository's boundary rules in `CLAUDE.md`.

## How to use this plan

- Each day has a **task**, a **deliverable**, and a **done check**. A day is not finished
  until the done check passes — usually `pytest`, `mypy src tests`, and `ruff check .`.
- Every day ends with one commit using the conventional-commit format from the global git
  rules (`feat:`, `test:`, `docs:`, ...).
- The PDF's weekly table is the spine. Where the PDF says "script", this plan says
  "module + test", because the repository's boundary rules forbid notebook logic from
  becoming a source of truth.
- Notebooks under `notebooks/` are scratch space only. Anything that matters gets
  extracted into `src/` with a test the same day.

## Current state (start of Day 1)

Already in the repository from the scaffold commit:

- `src/ingestion/schema.py` — canonical column/dtype contract, pitch bounds.
- `src/ingestion/coordinates.py` — `TARGET_COORDINATE_SYSTEM`, `TARGET_ORIENTATION`,
  `TARGET_TRACKING_ORIENTATION`.
- `scripts/explore_event_vs_tracking.py` — exploration entrypoint.
- `tests/` — package only, no test modules yet.

Missing and therefore the first real work: provider loaders, the normalizer that applies
the single `transform()` call, and the mandatory boundary test suite.

## Deviations from the PDF (deliberate)

1. **Two coordinate targets, not one.** The PDF assumes one normalized plane. Tracking
   frames cannot use `ACTION_EXECUTING_TEAM`, so tracking uses `BALL_OWNING_TEAM` via
   `TARGET_TRACKING_ORIENTATION`. Pitch dimensions stay identical.
2. **SPADL is consumed, not reimplemented.** The PDF's Days 3–4 ask for a transformation
   script; `socceraction` already does this correctly. The work is an adapter from the
   canonical Polars frame to SPADL and back, plus tests proving the round trip.
3. **Tests lead implementation.** The PDF lists deliverables; the testing rules in this
   project require RED-GREEN-REFACTOR and an 80% coverage floor, so each day's test is
   written before the implementation.
4. **Week 3 computer vision is out of scope.** The PDF offers CV as one Pillar-3 option.
   Thirty days is not enough for both a tracking pipeline and a homography pipeline done
   well. This plan commits to tracking + pitch control, and treats CV as a post-30-day
   extension.

---

## Week 1 — Ingestion, normalization, schema architecture

### Day 1 — Provider loaders

Task: write `src/ingestion/loaders.py` with one thin function per provider
(`load_statsbomb`, `load_opta`, `load_metrica_tracking`, `load_sportec`), each returning a
raw `kloppy` dataset and nothing else. No coordinate work here — loaders stay dumb.
Validate inputs explicitly: missing file, unreadable payload, and empty dataset each raise
with an actionable message naming the path and provider.

Deliverable: `src/ingestion/loaders.py`, plus `tests/test_loaders.py` asserting each loader
raises a typed error on a missing path and returns a non-empty dataset on kloppy's bundled
open data.

Done check: `pytest tests/test_loaders.py` green, `mypy src tests` clean.

### Day 2 — The normalizer

Task: write `src/ingestion/normalizer.py`. One public function applies exactly one
`dataset.transform(to_coordinate_system=..., to_orientation=...)` call and then flattens to
the canonical Polars frame. Qualifiers flatten to `List[Utf8]`, freeze frames to a JSON
string. Column order comes from `CANONICAL_COLUMNS` — never retyped by hand.

Deliverable: `src/ingestion/normalizer.py` + `tests/test_schema_contract.py` asserting
exact column names, order, and dtypes against `CANONICAL_SCHEMA`.

Done check: the same StatsBomb and Opta match both produce frames that compare equal on
schema. This is the PDF's Days 1–2 deliverable.

### Day 3 — Boundary test suite

Task: implement the four mandatory assertions from `CLAUDE.md` as
`tests/test_boundaries.py`: coordinate range on non-null rows, shots satisfying `x > 50`,
schema integrity, and no first-half/second-half mirroring for the same team.

Deliverable: a test module that fails loudly if any provider's transform regresses.

Done check: all four assertions pass for at least two providers. Expect the mirroring test
to catch a real bug — that is the point of writing it.

### Day 4 — SPADL adapter

Task: add `socceraction` as a dependency. Write `src/representation/spadl.py` converting the
canonical frame to SPADL actions and back. The round trip must preserve `match_id`,
`period`, action order, and coordinates within floating-point tolerance.

Deliverable: adapter module + round-trip property test.

Done check: `to_spadl(from_spadl(x)) == x` on a full match.

### Day 5 — Persistence layer

Task: write `src/storage/parquet.py` — write and read the canonical frame to
`data/processed/` with Hive-style partitioning on `competition/season/match_id`. Enforce
the schema on read, do not infer it.

Deliverable: storage module + a test proving a write/read round trip preserves dtypes
exactly (`List[Utf8]` is the one that usually breaks).

Done check: dtypes identical before and after; partition paths match the documented layout.

### Day 6 — Batch ingestion pipeline

Task: write `scripts/ingest_competition.py` taking a competition and season, looping over
matches, and writing partitioned Parquet. Per-match failures are logged with full context
and skipped; the run returns a summary of succeeded/failed match IDs. Never swallow an
error silently.

Deliverable: runnable entrypoint + an integration test over three matches, one of which is
deliberately corrupt.

Done check: the corrupt match is reported, the other two land on disk.

### Day 7 — Data quality checks and Week 1 close

Task: write `src/quality/checks.py` with the sports-specific anomaly checks the PDF's
Pillar 2 names: coordinate jump discontinuities, out-of-bounds artifacts, missing periods,
duplicate event IDs, and timestamps that run backwards within a period. Each check returns
a structured result, not a bare boolean.

Then: run coverage, fix gaps, write `docs/week-1-architecture.md` with a diagram of
raw payload to loader to normalizer to Parquet.

Deliverable: quality module + coverage at or above 80% + architecture note.

Done check: `pytest --cov=src --cov-report=term-missing` meets the floor.

---

## Week 2 — Expected metrics, action valuation, player profiling

### Day 8 — xG feature engineering

Task: write `src/models/features/shots.py` extracting geometric features from the canonical
frame: distance to goal centre, visible goal angle, body part, assist type, pattern of play,
and defender counts within the shot cone from the freeze frame.

Deliverable: feature module + tests pinning known geometry (a penalty-spot shot has a known
distance and angle — assert the exact number).

Done check: features computed on a full competition without nulls in required columns.

### Day 9 — xG model and calibration

Task: train LightGBM or XGBoost on the Day-8 features with grouped splits by match, never
random row splits. Report ROC-AUC, Brier score, and a reliability curve. An uncalibrated
model is not finished — apply isotonic or Platt scaling and show the before/after curves.

Deliverable: `src/models/xg.py`, a persisted model artifact, and a calibration plot in
`docs/figures/`.

Done check: Brier score beats the naive base-rate baseline, and the reliability curve sits
near the diagonal.

### Day 10 — xG interpretability

Task: add SHAP summary and dependence plots. Write a short interpretation note on what the
model learned, including at least one finding that contradicts intuition.

Deliverable: `docs/xg-model.md` with plots and a baseline comparison table (base rate,
logistic regression, gradient boosting).

Done check: the table contains three rows and real numbers, not placeholders.

### Day 11 — Expected Threat

Task: implement grid-based xT from first principles: build the move and shot transition
matrices from your own canonical data, then iterate to convergence. Do not import a
pre-computed grid — building it is the learning.

Deliverable: `src/models/xt.py` + a test asserting the value surface increases monotonically
toward the attacking goal and that iteration converges.

Done check: your grid correlates strongly with the published Karun Singh grid. A large
divergence means a bug, usually an orientation bug.

### Day 12 — VAEP

Task: run `socceraction` VAEP over the Day-4 SPADL tables. Compare VAEP and xT rankings for
the same players and write up where they disagree and why — that comparison is the
interesting output, not the leaderboard.

Deliverable: `src/models/vaep.py` wrapper + `docs/xt-vs-vaep.md`.

Done check: a per-90 leaderboard with both metrics side by side, plus commentary on three
specific players who rank very differently.

### Day 13 — Player aggregation

Task: write `src/profiling/aggregate.py` producing per-90 metrics adjusted for possession
volume. Enforce a minimum-minutes threshold as a named constant, not a magic number.

Deliverable: aggregation module + tests covering the substitute edge case (a player with
eight minutes must not reach the leaderboard).

Done check: totals reconcile against raw event counts.

### Day 14 — Role embeddings and similarity

Task: PCA then UMAP over the standardized per-90 matrix. Cluster, label the clusters by
inspection, and build a similarity lookup returning the nearest players to a target.

Deliverable: `src/profiling/similarity.py` + a radar-chart generator using `mplsoccer`.

Done check: the similarity engine returns a defensible answer for a well-known player. If
the nearest neighbour to a deep-lying playmaker is a centre-forward, the features are wrong.

---

## Week 3 — Tracking data, kinematics, pitch control

### Day 15 — Tracking ingestion

Task: extend the normalizer to tracking frames using `TARGET_TRACKING_ORIENTATION`. The
output is a long frame: one row per player per frame, with `frame_id`, `timestamp`,
`player_id`, `x`, `y`, and a ball flag.

Deliverable: `src/ingestion/tracking.py` + a boundary test on the 0-100 range at 25 Hz.

Done check: a full Metrica match ingests and the frame count matches the source file.

### Day 16 — Kinematics

Task: write `src/tracking/kinematics.py` — Butterworth-filtered positions, then velocity and
acceleration by finite differences. Filter order and cutoff are named constants with a cited
justification in the docstring.

Deliverable: kinematics module + a test using a synthetic constant-velocity trajectory where
the correct answer is known analytically.

Done check: the synthetic test recovers the exact velocity; real-match top speeds land in a
plausible range (roughly 9–10 m/s for a sprinting winger).

### Day 17 — Physical load

Task: compute sprint counts, high-speed running distance, accelerations above threshold, and
total distance per player per half. All thresholds are named constants.

Deliverable: `src/tracking/physical.py` + a per-player report for one match.

Done check: total distances fall in the 9–12 km range for outfield players. Anything far
outside means the smoothing or the unit conversion is wrong.

### Day 18 — Event/tracking synchronization

Task: write `src/tracking/sync.py` aligning each event to its nearest frame using timestamp
plus ball-position agreement, not timestamp alone. Report the residual distribution.

Deliverable: sync module + a test that a synchronized shot has the ball within a few metres
of the event location.

Done check: median residual under roughly 0.5 s, with outliers listed rather than hidden.

### Day 19 — Pitch control

Task: implement Spearman's potential pitch-control model: time-to-intercept per player from
current position and velocity, a logistic arrival-time model, and the control surface over a
pitch grid. Start from the published formulation, not from a copied implementation.

Deliverable: `src/spatial/pitch_control.py` + a test that control sums to 1.0 per grid cell
and that an isolated player controls the space immediately around them.

Done check: a rendered control surface for a key shot that looks right against the video.

### Day 20 — Paper deep-dive 1

Task: read and deconstruct one milestone paper in full. Suggested: Spearman's "Beyond
Expected Goals" (pitch control as the base), Fernandez and Bornn's "Wide Open Spaces"
(space occupation and generation), or Bauer and Anzer on counter-pressing triggers. Extract
the mathematical formulation into your own notation.

Deliverable: `docs/papers/<paper-slug>.md` with the equations restated and a note on what
data each term requires.

Done check: you can state what the model needs that your pipeline does not yet produce.

### Day 21 — Paper deep-dive 2 and architecture brief

Task: repeat for a second paper, then write the technical architecture brief the PDF asks
for: what you would build to run this in production, including throughput estimates,
storage layout, and the latency budget for live use.

Deliverable: `docs/architecture/flagship-brief.md`.

Done check: the brief names a specific flagship project for Week 4 and justifies the choice.

---

## Week 4 — Flagship project and production packaging

Recommended flagship: **counterfactual pass-selection under pitch control**. It composes
every prior week (ingestion, xT/VAEP, tracking, pitch control), it matches the PDF's
Pillar 1 and Pillar 4 framing, and it produces a visual that reads instantly in an
interview. The press-resistance index is the fallback if Week 3 synchronization is shaky.

### Day 22 — Engine skeleton

Task: define the interfaces first — the input is a game state (frame plus event context),
the output is a ranked set of pass options with expected value per option. Write the
interface and the failing tests before any model code.

Deliverable: `src/flagship/` package with typed interfaces and a failing test suite.

Done check: `mypy --strict` passes on an unimplemented but fully typed package.

### Day 23 — Option generation

Task: for a given frame, enumerate feasible passes: every teammate, plus a grid of space
targets. Score each for completion probability using pitch control along the pass lane and
receiver kinematics.

Deliverable: option generator + tests over hand-checked frames.

Done check: obviously blocked passes score low; the simple square pass scores high.

### Day 24 — Valuation

Task: value each option by combining completion probability with the xT or VAEP gain of the
resulting state. Produce the counterfactual: what the player did versus the best available
option, and the value left on the pitch.

Deliverable: valuation module + a per-match ranking of the largest missed opportunities.

Done check: the top-ranked misses are defensible when you watch them.

### Day 25 — Validation and hardening

Task: validate against observed outcomes — do high-scoring options actually complete more
often? Add the calibration plot. Fix the bugs this surfaces. Raise coverage to the floor
across the whole repository.

Deliverable: `docs/flagship-validation.md` + green coverage.

Done check: `pytest --cov=src` meets 80%, `ruff check .` and `mypy src tests` clean.

### Day 26 — API

Task: FastAPI service with endpoints for match listing, frame retrieval, and pass-option
ranking. Validate every request body with Pydantic. Return the consistent response envelope
from the global patterns rule: status, data, error, metadata.

Deliverable: `src/api/` + endpoint tests via `TestClient`.

Done check: malformed requests return a structured 422, not a traceback.

### Day 27 — Interface

Task: Streamlit or Dash front end over the API: pick a match, scrub to a moment, view the
pitch-control surface with ranked pass options overlaid.

Deliverable: `app/` with the interface.

Done check: a non-technical viewer understands the visual without narration. Test this on
someone.

### Day 28 — Containerization

Task: Dockerfile and compose file covering API plus app. Pin dependencies. Add a GitHub
Actions workflow running ruff, mypy, and pytest with coverage on every push.

Deliverable: working `docker compose up` and a green CI badge.

Done check: a clean clone builds and runs with one command.

### Day 29 — Documentation

Task: write the README the PDF describes — problem statement first in product framing, then
architecture diagram, reproduction instructions, benchmark table, and the tactical insights
found. Title it for the problem, not the technology.

Deliverable: top-level `README.md` with embedded demo GIF or figures.

Done check: a reader understands the problem and the result within thirty seconds.

### Day 30 — Community signal

Task: ship the writeup publicly and make one real open-source contribution — a `kloppy`
adapter fix, a `socceraction` type annotation or test, or a documentation improvement found
while working. Small and merged beats large and ignored.

Deliverable: published writeup plus one open pull request.

Done check: the PR exists and follows the target project's contribution guide.

---

## Repositories to research

### Core libraries (use these, do not reimplement)

| Repository | Why it matters | What to read first |
| --- | --- | --- |
| `PySport/kloppy` | Provider-agnostic loading and the coordinate/orientation transforms this repo is built on. | `kloppy/domain/models/common.py` for the coordinate-system and orientation model. |
| `ML-KULeuven/socceraction` | SPADL, atomic-SPADL, xT, and VAEP reference implementations. | The VAEP feature set in `socceraction/vaep/features.py`. |
| `floodlight-sports/floodlight` | Scientific data structures for tracking: kinematics, physical performance, tactical surfaces. | The `XY` core object and its velocity/acceleration models. |
| `andrewRowlinson/mplsoccer` | Pitch rendering, pass maps, radars. | The `Pitch` and `VerticalPitch` dimension handling — note how it maps provider spaces. |
| `PySport/kloppy-query` | Pattern matching over event sequences; useful for press triggers and transitions. | Its query DSL. |

### Datasets

| Repository | Contents |
| --- | --- |
| `statsbomb/open-data` | Event data with freeze frames across many competitions, including StatsBomb 360. The most complete free event source. |
| `metrica-sports/sample-data` | Synchronized event and 25 Hz tracking for three matches. The standard tracking starting point and what Week 3 assumes. |
| `SkillCorner/opendata` | Broadcast-tracking samples for nine matches. Lower quality than optical, which is realistic. |
| `DFL-Open-Data` / Sportec open data | Bundesliga event plus positional data in metric, centre-origin coordinates — a good stress test for the normalizer. |
| `Friends-of-Tracking-Data-FoTD/LaurieOnTracking` | Laurie Shaw's tracking tutorials; the clearest pitch-control walkthrough available. |

### Reference implementations worth reading closely

| Repository | Why |
| --- | --- |
| `Friends-of-Tracking-Data-FoTD/LaurieOnTracking` | Spearman pitch control, implemented readably. Read before Day 19. |
| `anenglishgoat/Metrica-pitch-control` | A vectorized pitch-control implementation; compare performance against your own. |
| `Dato-Futbol/pitch-control` | A different formulation of the same problem; useful for cross-checking. |
| `soccermatics` (David Sumpter) | Course material pairing the maths with code. Good for Week 2 fundamentals. |
| `JanVanHaaren/soccer-analytics-research` | Curated index of football analytics papers with links to code. |
| `AtomScott/awesome-sports-analytics` | Broad index of datasets, papers, and visualization code bases. |
| `moose-lab/awesome-sports-ai` | Deep learning, computer vision, and reinforcement learning in sports. |
| `SoccerNet/sn-tracking` | The benchmark to study if you extend into computer vision after Day 30. |
| `roboflow/sports` | Modern detection-plus-homography pipeline; the practical CV starting point. |

### People and venues

- **Dr. Patrick Lucey**, Chief Scientist at Stats Perform — spatiotemporal tracking, player
  behavior synthesis. Publications at patricklucey.com and Google Scholar.
- **Luke Bornn**, **Javier Fernandez** — "Wide Open Spaces", "SoccerMap", the space
  occupation and generation line of work.
- **William Spearman** — the pitch-control formulation Day 19 implements.
- **Karun Singh** — the original Expected Threat writeup.
- **Lotte Bransen** and **Jan Van Haaren** (SciSports) — valuation methodology and surveys.
- **Gabriel Anzer** and **Pascal Bauer** (DFL) — xG from tracking, counter-pressing triggers.
- **MIT Sloan Sports Analytics Conference** and the **Opta Pro Forum** — the two venues whose
  accepted papers define the current bar. Reproducing one is the single highest-signal thing
  on this list.

### Contribution targets for Day 30

Ordered by how reachable they are:

1. `kloppy` — deserializer edge cases and documentation. The most active maintainers and the
   most relevant project to this repository's boundary rules.
2. `socceraction` — type annotations and tests. The codebase predates strict typing in
   places, so annotation PRs are genuinely useful and low-risk.
3. `mplsoccer` — visualization examples. The easiest first merge.
4. `floodlight` — smaller community, so a thoughtful issue gets attention quickly.
