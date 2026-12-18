---
name: agentic-reconcile
description: Match deckenmalerei.eu (CbDD) people and buildings that the sync tool lists as missing from Wikidata against existing Wikidata items, and optionally prepare new items for the ones that have none. A dataset skill for the wikibase-ingest skill (required), which runs the generic pipeline - candidate generation, verification, triage, preflight checks, QuickStatements batches, Como games. This skill adds what only CbDD knows - the ingest file built from the CbDD dump with the sync tool's statement mapping, the classes and occupations of new items, lifetime against the CbDD works, lobid GND links, street addresses, monument components, CbDD duplicate checks - and the review rules. Writes a QuickStatements batch adding the deckenmalerei.eu ID (P10626) to matched items, a curator batch with missing GND/Bildindex IDs, repairs (deprecations, removals) and CREATE blocks with --create, and a Markdown evidence report. Use when asked to reconcile, match, link or create items for entries of missing/missing_people.csv or missing/missing_buildings.csv.
---

# Agentic reconciliation of CbDD entities

The sync tool (`uv run sync.py`) lists CbDD entities without a Wikidata item
carrying their deckenmalerei.eu ID (P10626) in `missing/missing_<type>.csv`.
Many of them **do** have an item, just without the ID. Find that item, prove
it is the same entity, and line up the edit that adds the ID. With
`--create`, entities that turn out to have no item get a new one, with
statements from the sync tool's mapping.

Supported: **people** (`missing/missing_people.csv`, sType `ACTOR_PERSON`) and
**buildings** (`missing/missing_buildings.csv`, sType `OBJECT_BUILDING`).

## Division of labour

**wikibase-ingest** owns the pipeline and every generic step: the ingest
file, candidate generators, `verify`, `triage` and how a policy works,
`preflight`, `decide`, batches (`next`/`resolve`), Como games, the intake
questions, and the rules for deprecating or removing values. Its docs ship
with the installed command: `$WI skill SKILL.md` first, then the reference
each stage names (`reference/reconciliation.md`, `evidence.md`,
`options.md`, `adapters.md`, `ingest-file.md`, `glossary.md`). When this
skill and wikibase-ingest disagree, follow
`reference/dataset-skills.md`, "When both skills are active".

This skill adds only what CbDD knows, declared in [adapter.toml](adapter.toml):

| Stage | CbDD part | File |
|---|---|---|
| 0 Intake | the answers that don't change: link property, references, auto-match rules | `adapter.toml` `[options]` |
| 1 Extraction | CbDD dump → ingest file: names and spelling variants, attributes (GND, Bildindex, life dates, coordinates), the P10626/GND/Bildindex claims, `link_values` | `scripts/cbdd_ingest.py` |
| 2 Item creation | class from the CbDD functions, occupation from the CbDD roles, description pattern, the sync tool's statements (`--create`, `src/config.py` `STATEMENT_CHECKS`), the CbDD reference | `scripts/cbdd_ingest.py` |
| 3 Validation | evidence only CbDD gives: lobid GND links, lifetime against the CbDD works, gender, street address, monument components, already linked | `scripts/cbdd_hints.py` (evidence hook) |
| 3 Validation | duplicate records in CbDD | `scripts/cbdd_preflight.py` (preflight hook) |
| 4 Triage | when a match is safe; what is never a candidate | `policy/people.json`, `policy/buildings.json` |
| 4 Review | the evidence dossier, corpus-wide passages from the Deckenmalerei-Lab wiki, the CbDD review rules | `scripts/cbdd_context.py`, `scripts/cbdd_lab.py`, [references/review.md](references/review.md) |
| 5 Upload, feedback | preflight + batches + the CbDD evidence report | `scripts/finish.py` |

This skill is not packaged or copied anywhere: it lives and runs in this
repository. Don't reimplement generic steps here; if one is missing, extend
wikibase-ingest (`reference/dataset-skills.md`, "When the generic part is
missing something").

### Installing wikibase-ingest

It is a uv tool, installed straight from its repository:

```bash
uv tool install "git+https://gitlab.wikimedia.org/kristbaum/wikibase-ingest.git#subdirectory=pipeline"
uv tool upgrade wikibase-ingest   # pick up a newer version
```

`agentic-reconcile/scripts/wikibase-ingest` runs `$WIKIBASE_INGEST` if set
(e.g. a development checkout), else `wikibase-ingest` from PATH, else from
`uv tool dir --bin`; if it finds none, it prints the install command: ask
the user before running it.

All commands run from the repository root. Below,
`WI=agentic-reconcile/scripts/wikibase-ingest`, `A=agentic-reconcile`,
`S=agentic-reconcile/scripts`, `T` is `people` or `buildings`, and `I` the
run's `ingest.json`.

## Options

`adapter.toml` `[options]` settles the intake questions
(`reference/options.md`). Ask the user only about the two that change per
run, if the request doesn't say:

- **Create items** for entities without a match (`--create`)? Default: no,
  link only. Recommend it only for buildings and for people with works in
  CbDD; the curator batch holds the CREATE blocks for review either way.
- **Unclear cases**: decide them yourself (default) or prepare a Como game
  (step 6)?

## Inputs

- The entities: a `missing_<type>.csv` (column `ID`), a slice of it, or CbDD
  IDs given by the user. Default **50** per run; a whole table is fine (the
  generators query in bulk, everything is cached), but your review is the
  bottleneck, so do it in blocks.
- `sources/entities.json`, `sources/relations.json`, `sources/query.csv`. If
  they are missing, tell the user to run `uv run setup.py` and `uv run sync.py`.
- Wikidata (public API and WDQS; no token needed), lobid.org for GND records.

## A run

One folder per run, `agentic-reconcile/to_match/<type>_<YYYY-MM-DD>[_n]/`:

| File | Written by | Holds |
|---|---|---|
| `ingest.json` | `cbdd_ingest.py`, then wikibase-ingest (and you, for repairs) | source entities `_:cbdd:<UUID>` with candidates and evidence; claims `<UUID>:P10626` (direct), `<UUID>:P227`/`:P2092` (curator), with `--create` `<UUID>:new:*` (curator, only if created); repairs (curator) |
| `ingest.state.json` | wikibase-ingest | decisions, batches, uploads, games |
| `link_values.txt` | `cbdd_ingest.py` | every CbDD ID still in the dump (adapter `link_values`) |
| `notes.json` | you | what would settle uncertain cases, CbDD corrections, notes (format in `finish.py`) |
| `batches/direct_NNN.qs` | `next` | `Q…⇥P10626⇥"<UUID>"`, one line per match |
| `batches/curator_NNN.qs` + `.md` | `next` | GND/Bildindex the matched item lacks; deprecations and removals; CREATE blocks of new items; review sheet |
| `report.md` | `finish.py` | every entity and its evidence, new items, repairs, CbDD corrections, notes |

The flat `*.qs`/`*.md` files in `to_match/` are runs from before the pipeline;
`--skip-done` skips their IDs too. Runs before 2026-12 also have a
`removals.qs`; new runs put repairs into the curator batch. Never edit
`missing/` or `existing/` (regenerated by `sync.py`). Never commit, push or
upload unless the user asks.

## Workflow

### 1. Build the ingest file

```bash
uv run python $S/cbdd_ingest.py --csv missing/missing_$T.csv --limit 50 --skip-done [--create]
# or explicit IDs: uv run python $S/cbdd_ingest.py <UUID> <UUID> … [--create]
```

It prints the ingest file path. Entities already linked in `query.csv` are
left out. People get their CbDD name in natural order as label, the CbDD
alternative names as aliases, and spelling variants (first given name only,
"von" forms, Joseph/Josef …) as `search_names`; life dates written into a
name ("Kopp, Gottfried (1652–1723)") become P569/P570 attributes.

With `--create`, each entity also gets the statements of a new item, marked
`only_if_created`, all with the CbDD reference: P31 (human; for buildings a
class from the CbDD functions, e.g. `CHURCHES_BUILDINGS` → church building,
else building), the sync tool's statements (`STATEMENT_CHECKS`: gender;
inception, postal code, coordinates), P106 for artists (painter, plasterer,
architect, master builder, sculptor), and P569/P570 when the CbDD name
carries life dates.

### 2. Candidates, CbDD evidence, verify, triage

```bash
$WI run $A $T $I
```

runs the adapter's pipeline (`reference/adapters.md`, "The loop with an
adapter"): candidates (people: identifier, label; buildings: identifier,
label with the street address as search name, geo within 300 m),
`cbdd_hints.py`, `verify`, `triage` with `policy/$T.json`, `check`. For a
building whose CbDD point is far off (Duttenstein points 6.5 km away at
Schloss Taxis), add `$WI candidates $I --method label --entity <id> --write`
and repeat `--step evidence --step verify`. `$WI status $I` shows the
counts. Never `triage --force` (undo an automatic match with `decide`).

`cbdd_hints.py` adds, as verified evidence:

- **already linked**: a candidate carrying this CbDD ID (query.csv is older)
  → the entity becomes a match at once;
- people: the item the **CbDD GND record links to** (lobid `sameAs`) as a
  candidate, also when it lacks P227 (the curator batch adds it);
  **lifetime vs. works** (`date`, P569: ✓ fits, ✗ contradicts most works with
  their own dating, ~ fits most); **gender** differs (✗);
- buildings: **street address** equals the item's P6375 or label (✓);
  numbered **monument component** ("… (D-1-81-122-26#1)") ✗, and its monument
  (P361) added as a candidate;
- the entity's `hint`: what the CbDD GND record names
  (`GND 4821135-7 (lobid): 'Sankt Jakobus der Ältere (Mammendorf)'`).

The policies, and why they are stricter than the defaults:

| | people | buildings |
|---|---|---|
| automatic match | CbDD GND on a human | identifier (GND, Bildindex) + within 300 m + building type |
| candidate hidden | other GND or other CbDD ID, lifetime contradicts, not human, gender differs, name < 60 % similar | other GND/Bildindex or CbDD ID, not a building type (Stolperstein, street, Bodendenkmal, …), monument component |

A matching street address is evidence (✓), never an automatic match: parts
of a complex share their parent's address (a garden pavilion, a chapel
inside a mill or palace, a friary church next to the friary wing), and so do
museum institutions and rooms. In the full 2026-11 test 10 of 12
address-only matches were wrong in scope. Buildings don't hide on a date
contradiction: CbDD datings list a building's whole history.

### 3. Review

Read [references/review.md](references/review.md) before deciding: the
CbDD evidence rules for people and buildings, the patterns seen in earlier
runs, and the bar for a decision.

**Spot-check automatic matches first**: read 10 random ones (`route_reason`,
the candidate's evidence) against the dossier. A wrong kind of match means a
policy rule is too loose: fix `policy/<type>.json` and the matches with
`decide`, and tell the user. With `--create`, check every `create` entity
too: absence on Wikidata is often a search that missed (another name, an
offset point).

Then decide every entity still `reconcile`. Build dossiers in blocks:

```bash
uv run python $S/cbdd_context.py <UUID> [<UUID> …]
uv run python $S/cbdd_lab.py <UUID> [<UUID> …]             # or --csv missing/missing_people.csv
uv run python $S/cbdd_lab.py --query 'insource:"<UUID>"'   # the lab page of a record
```

The dossier quotes only texts CbDD links to the entity's own works, one
snippet each; `cbdd_lab.py` searches the whole Deckenmalerei-Lab corpus
(CbDD and the printed CBD). Read each entity's candidates in the ingest
file, **hidden ones with their reason** too: a candidate hidden for "other
GND" or a lifetime ✗ is often still the right one (`references/review.md`).
Record each verdict with `decide` (`reference/reconciliation.md`):

| Your verdict | Record it |
|---|---|
| **high** | `$WI decide $I _:cbdd:<UUID>=Q… --reason "<the evidence, one line>"` |
| **no match**, link only | `$WI decide $I _:cbdd:<UUID>=drop --reason "searched …; candidates Q… (why not)"` |
| **no match**, `--create` | `$WI decide $I _:cbdd:<UUID>=create --reason "searched …"` |
| **medium** | leave it `reconcile`; put what would settle it into `notes.json` → `uncertain` |
| automatic match or creation is wrong | `$WI decide $I _:cbdd:<UUID>=reconcile` (or `=Q…` for the right item) |

Write the reason as evidence, not opinion: "GND 118… on item; painter; works
1776–1790 fit 1757–1805; text: 'einer Gammertinger Malerfamilie'". It goes
into the report. Line up repairs as you go (below) and collect Wikidata
duplicates and CbDD errors in `notes.json`.

### 4. Finish

```bash
uv run python $S/finish.py $I
```

It runs `$WI preflight --adapter $A --pipeline $T --write` and stops
(writes nothing) on an error. Besides the generic errors, CbDD hits these:

- one GND or Bildindex value going onto two items: CbDD gives a parish's
  GND to several buildings; `decide <UUID>:P227=reject` the wrong ones;
- CbDD has a second record with the matched entity's GND (the CbDD hook):
  a CbDD duplicate ("Bys" and "Byss"); undo the match or name the other
  UUID in `cbdd_corrections`.

A stale CbDD ID on a matched item (a deleted or re-created record, not in
`link_values.txt`) gets a deprecation as withdrawn identifier, a malformed
one (`"cbdd10059"`) a removal: preflight adds both to the ingest file as
curator claims. Then `finish.py` runs `next` and writes `report.md`.

### 5. Hand over

Summarise for the user: matched (automatic / yours), new items, uncertain,
no match, repairs, and the file paths. Don't upload; the user uploads
`batches/direct_NNN.qs`, then `batches/curator_NNN.qs` after reading its
review sheet, and runs `$WI resolve $I batch-<id>-report.csv` for each
(`reference/ingest-file.md`, "The loop").

### 6. Optional: a Como game for the uncertain ones

When many entities stay medium with 2–4 plausible candidates, players can
pick the right one; the game writes P10626 itself:

```bash
$WI como $I --link-property P10626   # como/reconcile_person.json or reconcile_building.json
```

Then follow wikibase-ingest (`reference/game-config.md`, `validate-game`,
`como-sync`). With `--create`, "none of these" makes the entity a new item,
which the next `finish.py` puts into the curator batch.

## Repairs and corrections

Fixes on Wikidata are claims in the ingest file, routed `curator`, so `next`
writes them into the curator batch and `resolve` records them. Deprecate
or remove following wikibase-ingest (`reference/ingest-file.md`, "Edits",
"Deprecate or remove?"): **deprecate** a value a source states or that once
was right, **remove** only what never was a valid value. Add the claim to
the `claims` list of `ingest.json`, then `$WI check $I`:

```json
{"id": "repair:Q123:P131:deprecate", "subject": "Q123", "property": "P131", "value": "Q456",
 "rank": "deprecated", "qualifiers": [{"property": "P2241", "value": "Q41755623"}],
 "route": "curator", "route_reason": "<the evidence: what CbDD and the item say>",
 "hint": "<the CbDD URL or passage the curator checks it against>"}
```

(a removal: `"action": "remove"` instead of `rank` and `qualifiers`). List
`P2241` in the ingest file's `properties` if it isn't there
(`{"label": "reason for deprecated rank", "datatype": "wikibase-item"}`).
Preflight skips a repair that has nothing left to change.

| Found | Where it goes |
|---|---|
| Matched item lacks the CbDD GND / Bildindex | nothing to do: the `<UUID>:P227`/`:P2092` claims go into the curator batch with the CbDD reference; values already present are skipped. If the GND names something else (lobid hint), `$WI decide $I <UUID>:P227=reject --reason …` and add a CbDD correction |
| Stale CbDD ID (not in the dump) or malformed one (`"cbdd10059"`) on a matched item | nothing to do: preflight lines up the deprecation (withdrawn identifier) or removal |
| A statement CbDD shows to be wrong (identifier of another building, wrong P131) | deprecation with `P2241` `Q41755623` incorrect value (plus the correct value as its own claim, with the CbDD reference, if known) |
| A value that never was valid (typo, wrong property, exact duplicate statement) | removal |
| Two Wikidata items for the same building/person | `notes`: the user merges via Special:MergeItems |
| Item already carries another CbDD ID that is still in the dump (CbDD duplicate) | `cbdd_corrections` |
| Wrong or malformed GND/Bildindex in CbDD, offset coordinates, wrong address, two CbDD records for one entity | `cbdd_corrections` |

Repairs touch only statements you verified; when in doubt, put the case in
`notes`.
