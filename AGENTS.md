# AGENTS.md — CBDDsync

## Project Purpose

CBDDsync synchronizes data between **deckenmalerei.eu** (a German database of baroque ceiling paintings, the "CbDD") and **Wikidata**. It identifies entities and statements present in deckenmalerei.eu that are missing from Wikidata, and produces output files ready for upload via [QuickStatements](https://quickstatements.toolforge.org/).

The Wikidata property linking entities is **P10626** (`deckenmalerei.eu ID`).

---

## Repository Layout

```text
CBDDsync/
├── pyproject.toml              # uv project metadata + ruff/ty/pytest config
├── sync.py                     # Entry point — runs entity_check then statement_check
├── tests/                      # pytest suite for the pure logic (no I/O against sources/)
│   ├── test_utils.py
│   ├── test_entity_check.py
│   ├── test_quickstatements.py
│   ├── test_live_terms.py
│   ├── test_update_queries.py
│   └── test_statement_check.py
├── src/
│   ├── config.py               # All mappings (sType→label, columns, WD property IDs, value maps)
│   ├── entity_check.py         # Compares entities between CbDD and Wikidata; writes missing/existing CSVs
│   ├── statement_check.py      # Generic statement-comparison engine; runs one check per entity type
│   ├── update_queries.py       # Re-runs the Wikidata queries on query-next.wikidata.org → sources/query*.{csv,json}
│   ├── quickstatements.py      # QuickStatements 3 rendering (V1 + QS3 edit commands) and line checker
│   ├── live_terms.py           # Live wbgetentities check: never replace an existing label/description
│   └── utils.py                # Pure helper functions (date parsing, field mapping, bildindex extraction)
├── sources/                    # Input files (not committed — must be supplied before running)
│   ├── query.csv               # Wikidata SPARQL result: item URL + deckenmalerei_eu_ID
│   ├── entities.json           # Full entity export from deckenmalerei.eu
│   ├── relations.json          # Relationship data (PART, PAINTERS, COMMISSIONERS, …)
│   ├── resources.json          # Additional resource metadata
│   ├── query_people_statements.json        # Wikidata SPARQL result: existing people statements
│   ├── query_building_statements.json      # Wikidata SPARQL result: existing building statements
│   ├── query_painting_statements.json      # Wikidata SPARQL result: existing painting statements
│   ├── query_room_statements.json          # Wikidata SPARQL result: existing room statements
│   └── query_room_sequence_statements.json # Wikidata SPARQL result: existing room-sequence statements
├── missing/                    # Generated output: entities/statements absent from Wikidata
│   ├── missing_people.csv
│   ├── missing_buildings.csv
│   ├── missing_paintings.csv
│   ├── missing_rooms.csv
│   ├── missing_room_sequences.csv
│   ├── missing_*_statements.csv  # QuickStatements-ready CSV, one per entity type
│   ├── missing_*_statements.qs   # Same statements as a QuickStatements 3.0 V1 batch
│   └── unmatched_entities.md     # Report excerpts for every still-missing person/building/painting
├── existing/                   # Generated output: entities present in both databases
│   ├── existing_people.csv
│   ├── existing_buildings.csv
│   ├── existing_paintings.csv
│   ├── existing_rooms.csv
│   └── existing_room_sequences.csv
├── agentic-reconcile/          # Dataset skill + adapter for the wikibase-ingest skill
│   ├── SKILL.md                # CbDD workflow and review rules; generic steps live in wikibase-ingest
│   ├── adapter.toml            # wikibase-ingest adapter manifest: pipelines, hooks, policies, options
│   ├── policy/<type>.json      # Triage policies (auto-match rules, hidden candidates)
│   ├── references/review.md    # CbDD review rules: evidence per check, patterns, decision bar
│   ├── scripts/wikibase-ingest # Launcher: runs the uv-tool-installed wikibase-ingest (no copy shipped)
│   ├── scripts/cbdd_ingest.py  # CbDD dump → ingest file; --create reuses src/config.py STATEMENT_CHECKS
│   ├── scripts/cbdd_hints.py   # Evidence hook: lobid, lifetime vs. works, address, monument parts
│   ├── scripts/cbdd_preflight.py # Preflight hook: duplicate records in CbDD
│   ├── scripts/cbdd_context.py # Per-entity evidence dossier from sources/*.json
│   ├── scripts/cbdd_lab.py     # Corpus-wide passages from the Deckenmalerei-Lab wiki (CirrusSearch)
│   ├── scripts/finish.py       # wikibase-ingest preflight + next, report.md
│   ├── scripts/unmatched_report.py # all reports on still-missing entities → missing/unmatched_entities.md
│   └── to_match/<type>_<date>/ # One run: ingest.json, state, link_values.txt, texts/, batches/, notes.json, report.md
└── errors/
    └── duplicates.md           # Known data quality issues (e.g. duplicate buildings)
```

---

## Data Model

### Entity types (`sType`)

| sType                 | Label          | Description                                                       |
| --------------------- | -------------- | ----------------------------------------------------------------- |
| `ACTOR_PERSON`        | people         | Painters, commissioners, and other persons                        |
| `OBJECT_BUILDING`     | buildings      | Churches, palaces, and other structures                           |
| `OBJECT_ROOM`         | rooms          | Named rooms within a building                                     |
| `OBJECT_ROOM_SEQUENCE`| room_sequences | Groups of related rooms (e.g. a suite of representational rooms)  |
| `OBJECT_PAINTING`     | paintings      | Ceiling or wall paintings                                         |

### Key ID fields

- **deckenmalerei.eu ID**: UUID, stored in `ID` field of each entity JSON object and in `sources/query.csv` as `deckenmalerei_eu_ID`.
- **Wikidata QID**: e.g. `Q12345`. Extracted from the `item` URL column in `query.csv`.

### Relationship graph (`relations.json`)

Relations link entities by `ID` (source) → `relTar` (target) with a `relDir` and `sType`:

- `PART` + `->` : parent–child spatial containment (painting → room → building)
- `PAINTERS` + `->` : painting → painter
- `COMMISSIONERS` + `->` : painting → commissioner

`entity_check.py` traverses `PART` relations upward from a painting to find its host building.

---

## Running the Tool

```bash
uv run sync.py
```

This runs both analysis steps sequentially and prints a summary to stdout.
Descriptions (`Den`/`Dde`) are only proposed for items that have none in that
language; `uv run sync.py --overwrite-descriptions` also proposes replacing
existing ones.

To refresh the Wikidata side (`sources/query.csv` and
`sources/query_<type>_statements.json`) without re-downloading the dumps:

```bash
uv run python -m src.update_queries [entities|people|buildings|paintings|rooms|room_sequences ...]
```

`setup.py` downloads the dumps and then calls the same module
(`uv run setup.py --wikidata-only` skips the download). The SPARQL
queries in `src/update_queries.py` are the source of truth (README.md mirrors
them); they run on `https://query-next.wikidata.org/sparql`; declare every prefix
and use no label service so they stay portable to QLever.

### Development commands

The project is managed with [uv](https://docs.astral.sh/uv/); there are no runtime
dependencies, only dev tools (declared in `[dependency-groups]` in `pyproject.toml`).

```bash
uv sync              # create .venv and install dev tools
uv run pytest        # tests (tests/, pure logic only — no network, no sources/)
uv run ruff check .  # lint
uv run ruff format . # format
uv run ty check      # type check
```

All four must pass before a change is considered done.

### Prerequisites

These input files must exist in `sources/` before running:

```text
sources/query.csv
sources/entities.json
sources/relations.json
sources/resources.json
sources/query_<type>_statements.json   # one per entity type, only needed for statement_check
```

`statement_check` runs one check per entity type and skips (with a note) any
type whose `query_<type>_statements.json` is absent, so missing statement-query
files are not fatal. The SPARQL queries to generate `query.csv` and the
`query_<type>_statements.json` files are documented in [README.md](README.md).

---

## Output Formats

### `missing/missing_*.csv` and `existing/existing_*.csv`

Plain CSV files with entity-type-specific columns defined in `src/config.py` (`COLUMNS_MISSING`, `COLUMNS_EXISTING`). The `existing_*` files add a `wikidata_qid` column.

Notable derived/computed columns:

| Column                  | Source                                                                      |
| ----------------------- | --------------------------------------------------------------------------- |
| `url`                   | `https://www.deckenmalerei.eu/{ID}`                                         |
| `wikishootme`           | `https://wikishootme.toolforge.org/#lat=…&lng=…`                            |
| `processedDating`       | Parsed from `verbaleDating` (e.g. `"ca. 1820"` → `"1820"`)                 |
| `productionMethods_wd`  | CbDD technique codes → Wikidata Q IDs                                       |
| `productionMaterials_wd`| CbDD material codes → Wikidata Q IDs                                        |
| `position`              | `ceiling`/`wall` → Wikidata Q IDs                                           |
| `condition`             | `destroyed`/`restored`/… → Wikidata Q IDs                                  |
| `location`              | Wikidata QID of the host building (resolved via PART relations)             |
| `description_en/de`     | `"painting in {building_name}"` / `"Malerei in {building_name}"`           |
| `painter` / `commissioner` | Semicolon-separated Wikidata QIDs from relations                         |
| relation columns        | `src.config.RELATION_COLUMNS`: painting `templateProvider` (TEMPLATE_PROVIDERS, "Vorlagengeber"), `designer`, `plasterer`, `sculptor` (SCULPTORS + IMAGE_CARVERS), `referencePerson` (empty when the Iconclass codes show a coat of arms `46A12*` without a portrait `61B*`); building `commissioner`, `architect`, `builder`, `landscapeArchitect`, `donor` |
| `inscription`           | Painting `signature` cleaned by `utils.extract_inscriptions` (quoted segments, or the whole field without commentary), joined with ` \|\| ` |
| `aliases_de`            | `alternativeNames` via `utils.aliases` (people in natural order; IDs, epithets, uncertain names dropped) |
| `gnd` / `bildindex`     | Building/person `normdata` (GND ID; Bildindex `obj…` digits)                |
| `partOf`                | Rooms and room sequences: QID of the host building (PART relations)         |

### `missing/missing_painting_statements.csv`

QuickStatements CSV format. Columns: `qid` + one column per Wikidata property ID (e.g. `P170`, `P571`). Each row encodes one statement. Values are formatted for QS:

- Q-items: `Q12345`
- Dates: `+1820-00-00T00:00:00Z/9` (year precision)
- Dimensions: `7.1U11573` (metres, as in CbDD)
- Strings: `"value"`
- Descriptions: plain string under `Den` / `Dde` pseudo-columns

### `missing/missing_*_statements.qs`

QuickStatements 3.0 batch, V1 commands: `<QID>\t<PID>\t<value>[\tS248\tQ107174967\tS10626\t"<CbDD ID>"]`,
one per statement, same value formats as the CSV but strings (including
descriptions) always quoted. The reference (stated in CbDD + deckenmalerei.eu
ID, constants `CBDD_SOURCE_QID` / `CBDD_ID_PID` in `src/config.py`) goes on
every statement except labels, descriptions and aliases. No `+` prefix: QuickStatements
merges into an existing statement with the same value, so batches are safe to
re-run, and a line for a statement that is there but lacks a qualifier adds it
(used for P186 supports without `P518 = Q861259`, see `value_qualifiers`).

Labels (`Lde`) and descriptions (`Dde`/`Den`) replace what an item has, so they
are only proposed where the item has none (labels: none in that language and no
`mul` label; people only for plain "Surname, Given" names without a title), and
`src/live_terms.py` re-checks every one against the live API before writing:
query-next is load-balanced over backends that are not always in sync. If that
check fails, no terms are written. Labels are never overwritten;
`--overwrite-descriptions` only affects descriptions. Aliases (`Ade`) are
added, not replaced, so they skip the live check; one that is already a label
or alias of the item in German or `mul` (or the label proposed in the same
batch) is left out.

`src.quickstatements` follows the model of wikibase-ingest's `qs.py`: `qs_line`
supports `+`/`-` prefixes, ranks (`R+`/`R0`/`R-`) and further reference blocks
(`!S…`); `qs_remove_statement`, `qs_switch_value`, `qs_switch_property`,
`qs_remove_qualifier`, `qs_remove_reference`, `qs_merge` render the
QuickStatements 3 edit commands. `write_qs_file` runs `check_qs_lines` and
refuses to write a batch with a line QuickStatements would reject.

---

## Wikidata Property Reference

| Property                             | PID                              | Used for                    |
| ------------------------------------ | -------------------------------- | --------------------------- |
| deckenmalerei.eu ID                  | P10626                           | Primary link between databases |
| creator                              | P170                             | Painter                     |
| commissioned by                      | P88                              | Commissioner                |
| inception                            | P571                             | Dating                      |
| location                             | P276                             | Host building               |
| made from material                   | P186                             | Materials                   |
| fabrication method                   | P2079                            | Techniques                  |
| depicted Iconclass                   | P1257                            | Iconography codes           |
| width / length / height / diameter   | P2049 / P2043 / P2048 / P2386   | Dimensions (m)              |
| Bildindex der Kunst und Architektur ID | P2092                          | Marburg art index object number (`obj…` digits) |
| state of conservation                | P5816                            | Condition                   |
| street address                       | P6375                            | Building address, `de:"Street N, PLZ Ort"` (only if the item has none) |
| postal code                          | P281                             | Building postal code, own statement, not a qualifier |
| applies to part                      | P518                             | Position (ceiling/wall)     |
| after a work by                      | P1877                            | Painting → Vorlagengeber (author of the copied print, emblem book or drawing) |
| object of statement has role         | P3831                            | Role qualifier on P170 (designer Q5322166, plasterer Q15284879, sculptor Q1281618) and P84 (master builder Q1340643, landscape architect Q2815948) |
| architect                            | P84                              | Building architects, builders, landscape architects |
| donated by                           | P1028                            | Building donors             |
| depicts                              | P180                             | Painting → reference person (portraits, not arms-only) |
| inscription                          | P1684                            | Painting inscription, language `und` |
| GND ID                               | P227                             | People and buildings (only if the item has none) |
| part of                              | P361                             | Room / room sequence → building |

---

## Config (`src/config.py`)

All lookup tables live here. When adding new entity types, production methods, materials, positions, or conditions, update the relevant `*_MAP` dict and the `COLUMNS_MISSING`/`COLUMNS_EXISTING` lists.

Statement comparison is driven by the `STATEMENT_CHECKS` dict — one entry per entity type. Each entry wires up an `existing_*.csv` (input), a `query_<type>_statements.json` (cached Wikidata statements), an output `missing_*_statements.csv`, the `column_to_pid` / `wd_query_key_to_pid` mappings, and optional `value_maps` (e.g. `GENDER_MAP`), a `coordinate` helper (combine two lat/lng columns into one P625 value), `only_if_absent`, `column_qualifiers` (fixed qualifiers per column, so several columns can share a property with different P3831 roles; a value also in an unqualified column of that property gets none), `separators` (per-column multi-value separator), `unique_values` (drop an identifier the CbDD gives for more than one item) and `value_qualifiers`; the comment above `STATEMENT_CHECKS` documents each. Relation-derived columns are declared in `RELATION_COLUMNS`. `src/statement_check.py` is a generic engine over this config; to add statements for a type, edit only `STATEMENT_CHECKS` (and add the matching SPARQL query; a `QUERIES` entry may be a tuple of queries whose results are concatenated, used for UNION queries that keep multi-valued properties from multiplying rows). `PAINTING_COLUMN_TO_PID` and `WD_QUERY_KEY_TO_PID` are reused by the `paintings` entry.

---

## Known Issues / Errors

- `errors/duplicates.md` lists deckenmalerei.eu entities that map to the same building (data quality issue in the source database, not a code bug).
- `POSITION_MAP` maps `equipment` to the wall-painting QID as a temporary approximation.
- `CONDITION_MAP` has empty strings for `translocated` and `paintedOver` — no Wikidata Q IDs assigned yet.
- Deliberately not mapped (see the comment at `RELATION_COLUMNS`): painting
  `ARTISTS` (mixed, partly template cases), building `CONSTRUCTION_MANAGERS`,
  `OWNERS`/`RESIDENTS` (no dates in the CbDD), painting `position` as P31,
  `orientation`, preferred rank for `primaryIconography`.
