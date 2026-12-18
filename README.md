# CbDD Sync

Set of tools (Python scripts) to syncronize data from deckenmalerei.eu with Wikidata.

## Projects Stats

Summary of missing entities (not in query.csv):
  people    : 1001
  buildings : 286
  paintings : 1824
  rooms     : 2457
  room_sequences: 310
  total     : 5878

Summary of existing entities (in query.csv):
  people    : 1882
  buildings : 1110
  paintings : 4378
  rooms     : 1
  room_sequences: 1
  total     : 7372

## Script

- **entity_check.py**: Python script that uses the query.csv file to check if an entity exists both in deckenmalerei.eu db and Wikidata. It outputs tables of the entities missing in Wikidata. There should be three tables: people (sType: ACTOR_PERSON), buildings (sType: OBJECT_BUILDING), paintings (sType: OBJECT_PAINTING). The resulting table have the csv format and contain the "appelation" field as well as the ID field.
- **statement_check.py**: Compares potential statements derived from deckenmalerei.eu data against what already exists in Wikidata, and outputs the missing ones in QuickStatements CSV format. It is a generic engine that runs one check per entity type (people, buildings, paintings, rooms, room sequences), driven by the `STATEMENT_CHECKS` config. Each type reads its `existing/existing_<type>.csv` and a cached Wikidata query `sources/query_<type>_statements.json`, and writes `missing/missing_<type>_statements.csv`. Types whose query file is absent are skipped with a note. Alongside each CSV it writes a QuickStatements V1 batch `missing/missing_<type>_statements.qs` (rendered by `src/quickstatements.py`). Statements generated per type: people → sex or gender (P21), German label (only for items without a de/mul label, never overwritten); buildings → inception (P571), street address (P6375, German monolingual text in the full form "Street N, PLZ Ort"), postal code (P281, its own statement; both only for items that have none yet), coordinate location (P625); paintings → creator/inception/materials (supports with P518 painting support)/techniques/dimensions/etc., German label (as for people); rooms & room sequences → inception (P571).

## Helpers

query.csv exists to prevent unnessecary queries to the WD-query service and has the following format:

All queries below run against the Wikidata Query Service at
[query-next.wikidata.org](https://query-next.wikidata.org/)
(`https://query-next.wikidata.org/sparql`), which `src/update_queries.py` (and `setup.py`) uses.
Every prefix used is declared explicitly and labels/descriptions are fetched via
`schema:description` rather than `SERVICE wikibase:label`, so the queries also run
unchanged on endpoints without a prefix registry or label service, such as
[QLever](https://qlever.dev/wikidata).

```sparql
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
PREFIX schema: <http://schema.org/>
```

### Entity Query

Result keys: `item`, `deckenmalerei_eu_ID`. Save as `sources/query.csv` (CSV, not JSON).

```sparql
SELECT ?item ?deckenmalerei_eu_ID WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID.
}
```

```csv
item,deckenmalerei_eu_ID
http://www.wikidata.org/entity/Q167314,3cd82186-8931-4f8c-84de-f831d3fb579e
http://www.wikidata.org/entity/Q113781459,6b7e31d0-c4c3-11e9-8385-59bf93401dce
```

### Paintings Statement Query

Two queries, results concatenated into `sources/query_painting_statements.json`.
Result keys match `src.config.WD_QUERY_KEY_TO_PID`: `itemDescription_en`
(**Den**), `itemDescription_de` (**Dde**), `inception` (**P571**), `iconclass`
(**P1257**), `method` (**P2079**), `material` (**P186**), `painter` (**P170**, any
role), `commissioner` (**P88**), `width` (**P2049**), `length` (**P2043**),
`height` (**P2048**), `diameter` (**P2386**), `location` (**P276**), `condition`
(**P5816**), `bildindex` (**P2092**), `itemLabel_de`/`itemLabel_mul` (**Lde**/**Lmul**),
`supportMaterial` (P186 with `P518 = Q861259`), and in the second query, one
UNION branch per property so values do not multiply: `afterWorkBy` (**P1877**),
`depicts` (**P180**), `inscription` (**P1684**), `itemAltLabel_de` (**Ade**).

```sparql
SELECT DISTINCT ?item ?itemDescription_en ?itemDescription_de ?inception
                ?iconclass ?method ?material ?painter ?commissioner
                ?width ?length ?height ?diameter ?location ?condition ?bildindex
                ?itemLabel_de ?itemLabel_mul ?supportMaterial WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID.
  OPTIONAL { ?item schema:description ?itemDescription_en. FILTER(LANG(?itemDescription_en) = "en") }
  OPTIONAL { ?item schema:description ?itemDescription_de. FILTER(LANG(?itemDescription_de) = "de") }
  OPTIONAL { ?item wdt:P571 ?inception. }
  OPTIONAL { ?item wdt:P1257 ?iconclass. }
  OPTIONAL { ?item wdt:P2079 ?method. }
  OPTIONAL { ?item wdt:P186 ?material. }
  OPTIONAL { ?item wdt:P170 ?painter. }
  OPTIONAL { ?item wdt:P88 ?commissioner. }
  OPTIONAL { ?item wdt:P2049 ?width. }
  OPTIONAL { ?item wdt:P2043 ?length. }
  OPTIONAL { ?item wdt:P2048 ?height. }
  OPTIONAL { ?item wdt:P2386 ?diameter. }
  OPTIONAL { ?item wdt:P276 ?location. }
  OPTIONAL { ?item wdt:P5816 ?condition. }
  OPTIONAL { ?item wdt:P2092 ?bildindex. }
  OPTIONAL { ?item rdfs:label ?itemLabel_de. FILTER(LANG(?itemLabel_de) = "de") }
  OPTIONAL { ?item rdfs:label ?itemLabel_mul. FILTER(LANG(?itemLabel_mul) = "mul") }
  # materials already marked as the painting support (P518 = Q861259)
  OPTIONAL { ?item p:P186 [ ps:P186 ?supportMaterial; pq:P518 wd:Q861259 ]. }
}
```

```sparql
SELECT DISTINCT ?item ?afterWorkBy ?depicts ?inscription ?itemAltLabel_de WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID.
  { ?item wdt:P1877 ?afterWorkBy. }
  UNION { ?item wdt:P180 ?depicts. }
  UNION { ?item wdt:P1684 ?inscription. }
  UNION { ?item skos:altLabel ?itemAltLabel_de. FILTER(LANG(?itemAltLabel_de) = "de") }
}
```

### People Statement Query

Result keys: `gender` (**P21**), `itemLabel_de`/`itemLabel_mul` (**Lde**/**Lmul**),
`itemAltLabel_de` (**Ade**), `gnd` (**P227**, all ranks). Save as
`sources/query_people_statements.json`.

```sparql
SELECT DISTINCT ?item ?gender ?itemLabel_de ?itemLabel_mul ?itemAltLabel_de ?gnd
WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID;
    wdt:P31 wd:Q5.
  OPTIONAL { ?item wdt:P21 ?gender. }
  OPTIONAL { ?item p:P227/ps:P227 ?gnd. }
  OPTIONAL { ?item skos:altLabel ?itemAltLabel_de. FILTER(LANG(?itemAltLabel_de) = "de") }
  OPTIONAL { ?item rdfs:label ?itemLabel_de. FILTER(LANG(?itemLabel_de) = "de") }
  OPTIONAL { ?item rdfs:label ?itemLabel_mul. FILTER(LANG(?itemLabel_mul) = "mul") }
}
```

### Building Statement Query

Two queries, results concatenated into `sources/query_building_statements.json`.
Result keys: `inception` (**P571**), `streetAddress` (**P6375**, all ranks),
`postalCode` (**P281**, all ranks), `coordinate` (**P625**, returned as a
`POINT(lng lat)` WKT literal — some endpoints write `Point` instead;
`normalize_coordinate` in `src/statement_check.py` accepts both); in the second
query `gnd` (**P227**, all ranks), `bildindex` (**P2092**, all ranks),
`commissioner` (**P88**), `architect` (**P84**, any role), `donor` (**P1028**),
`itemLabel_de`/`itemLabel_mul`, `itemAltLabel_de`.

```sparql
SELECT DISTINCT ?item ?inception ?streetAddress ?postalCode ?coordinate WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID.
  OPTIONAL { ?item wdt:P571 ?inception. }
  OPTIONAL { ?item p:P6375/ps:P6375 ?streetAddress. }
  OPTIONAL { ?item p:P281/ps:P281 ?postalCode. }
  OPTIONAL { ?item wdt:P625 ?coordinate. }
}
```

```sparql
SELECT DISTINCT ?item ?gnd ?bildindex ?commissioner ?architect ?donor
                ?itemLabel_de ?itemLabel_mul ?itemAltLabel_de WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID.
  { ?item p:P227/ps:P227 ?gnd. }
  UNION { ?item p:P2092/ps:P2092 ?bildindex. }
  UNION { ?item wdt:P88 ?commissioner. }
  UNION { ?item wdt:P84 ?architect. }
  UNION { ?item wdt:P1028 ?donor. }
  UNION { ?item rdfs:label ?itemLabel_de. FILTER(LANG(?itemLabel_de) = "de") }
  UNION { ?item rdfs:label ?itemLabel_mul. FILTER(LANG(?itemLabel_mul) = "mul") }
  UNION { ?item skos:altLabel ?itemAltLabel_de. FILTER(LANG(?itemAltLabel_de) = "de") }
}
```

### Room / Room Sequence Statement Query

Result keys: `inception` (**P571**), `width`/`length`/`height`/`diameter`
(**P2049**/**P2043**/**P2048**/**P2386**), `condition` (**P5816**), `partOf`
(**P361**). Saved as both `sources/query_room_statements.json` and
`sources/query_room_sequence_statements.json`.

```sparql
SELECT DISTINCT ?item ?inception ?width ?length ?height ?diameter ?condition
                ?partOf WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID.
  OPTIONAL { ?item wdt:P571 ?inception. }
  OPTIONAL { ?item wdt:P2049 ?width. }
  OPTIONAL { ?item wdt:P2043 ?length. }
  OPTIONAL { ?item wdt:P2048 ?height. }
  OPTIONAL { ?item wdt:P2386 ?diameter. }
  OPTIONAL { ?item wdt:P5816 ?condition. }
  OPTIONAL { ?item wdt:P361 ?partOf. }
}
```

### entities.json examples

People:

```json
{
  "modificationDate": 1671024043543,
  "creationDate": 1671024043543,
  "mType": "ENT",
  "appellation": "Miltenberger, Hans",
  "ID": "fb3ee0f6-a6dd-43d8-89b2-de4722f6f6a9",
  "sType": "ACTOR_PERSON",
  "gender": "MALE"
}
```

Painting:

```json
{
  "verbaleDating": "1543",
  "modificationDate": 1658160540972,
  "creationDate": 1619528350118,
  "mType": "ENT",
  "orientation": {
    "north": true
  },
  "appellation": "Zodiakus Krebs",
  "ID": "57d41439-24fc-4006-a823-7f9280a21e37",
  "sType": "OBJECT_PAINTING",
  "position": {
    "ceiling": true
  },
  "iconography": ["23O31"]
}
```

Building:

```json
{
  "addressState": "Bayern",
  "addressLocality": "München",
  "alternativeNames": ["München, Paulanerkloster am Neudeck"],
  "buildingInventoryNumber": "cbdd00080",
  "condition": {
    "destroyed": true
  },
  "addressStreet": "Am Neudeck",
  "creationDate": 1649761730167,
  "modificationDate": 1649761730167,
  "appellation": "München, Kirche und Kloster der ehem. Paulaner",
  "moduleNumber": 0,
  "functions": ["MONASTIC_CHURCHES_BUILDINGS"],
  "locationLng": 11.5838047,
  "locationLat": 48.1240115,
  "mType": "ENT",
  "ID": "6c96a3b4-eb3f-47f7-af30-dae59672d1ab",
  "addressCountry": "Deutschland",
  "addressZip": "81541",
  "sType": "OBJECT_BUILDING"
}
```

For formatting links: <https://wikishootme.toolforge.org/#lat=48.1591296&lng=11.5634272&zoom=18>

## Installation

The project is managed with [uv](https://docs.astral.sh/uv/) and needs no runtime
dependencies beyond the standard library. From the project root directory:

```bash
uv sync            # create .venv and install the dev tools
uv run setup.py    # download the dumps and run the SPARQL queries into sources/
uv run sync.py      # run the analysis
```

`setup.py` replaces every file in `sources/`: it downloads `entities.json`,
`relations.json`, and `resources.json` from the deckenmalerei.eu dump on
GitHub, and runs the SPARQL queries documented below on query-next.wikidata.org to
(re-)generate `query.csv` and each `query_<type>_statements.json`.

### Updating only the Wikidata query results

The dumps change rarely, Wikidata changes daily. To refresh just `query.csv`
and the `query_<type>_statements.json` files, run the queries directly on
[query-next.wikidata.org](https://query-next.wikidata.org/):

```bash
uv run setup.py --wikidata-only                        # all query files
uv run python -m src.update_queries                    # same
uv run python -m src.update_queries entities paintings # only some of them
```

Names: `entities` (`query.csv`), `people`, `buildings`, `paintings`, `rooms`,
`room_sequences`. A file is only replaced when its query succeeds. The queries
live in [src/update_queries.py](src/update_queries.py). They declare
every prefix and use no label service, so they stay portable to QLever.

## Agentic reconciliation skill

[agentic-reconcile/](agentic-reconcile/SKILL.md) is an agent skill that
matches people and buildings from `missing/missing_people.csv` /
`missing/missing_buildings.csv` against existing Wikidata items and, with
`--create`, prepares new items for the ones that have none. It is a
**dataset skill** for the
[wikibase-ingest skill](https://gitlab.wikimedia.org/kristbaum/wikibase-ingest),
which runs the generic pipeline (candidate generation, verification,
triage, preflight checks, QuickStatements batches, Como games).
[agentic-reconcile/adapter.toml](agentic-reconcile/adapter.toml) declares
the CbDD parts: the ingest file builder (reusing the sync tool's statement
mapping), CbDD evidence (lifetime against the works, lobid GND links, street
addresses, monument components), the routing policies and the CbDD checks.
Each run gets a folder in `agentic-reconcile/to_match/` with the batches and
an evidence report.

It is not packaged or copied anywhere: it holds instructions for this
dataset only and runs from this repository. The generic part is
[wikibase-ingest](https://gitlab.wikimedia.org/kristbaum/wikibase-ingest),
installed once as a uv tool:

```bash
uv tool install "git+https://gitlab.wikimedia.org/kristbaum/wikibase-ingest.git#subdirectory=pipeline"
uv tool upgrade wikibase-ingest   # later, for a newer version
```

`agentic-reconcile/scripts/wikibase-ingest` runs it (from PATH or
`uv tool dir --bin`; `$WIKIBASE_INGEST` overrides, e.g. for a development
checkout). `agentic-reconcile/scripts/wikibase-ingest skill` lists the
generic docs that ship with it.

## Development

```bash
uv run pytest        # tests
uv run ruff check .  # lint
uv run ruff format . # format
uv run ty check      # type check
```

### Missing required input files error

Ensure all required files exist in the `sources/` directory:

- `query.csv`
- `entities.json`
- `relations.json`

The script will provide a clear error message if any files are missing.

## Required Input Files

Before running the tools, ensure the following files are present in the `sources/` directory:

- `query.csv` - List of entities already in Wikidata
- `entities.json` - Complete entity data from deckenmalerei.eu
- `relations.json` - Relationship data between entities
- `resources.json` - Additional resource metadata
- `query_<type>_statements.json` - Wikidata statements already present for each entity type, used by the statement check. One file per type: `query_people_statements.json`, `query_building_statements.json`, `query_painting_statements.json`, `query_room_statements.json`, `query_room_sequence_statements.json`. Any type whose file is absent is skipped.

## Output Files

The tool generates CSV files in two directories:

### missing/ directory

Contains entities from deckenmalerei.eu that are NOT yet in Wikidata:

- `missing_people.csv` - Missing person entities
- `missing_buildings.csv` - Missing building entities
- `missing_paintings.csv` - Missing painting entities
- `missing_rooms.csv` - Missing room entities
- `missing_room_sequences.csv` - Missing room sequence entities
- `missing_<type>_statements.csv` - Missing statements in QuickStatements CSV format, one per entity type (`missing_people_statements.csv`, `missing_building_statements.csv`, `missing_painting_statements.csv`, `missing_room_statements.csv`, `missing_room_sequence_statements.csv`)
- `missing_<type>_statements.qs` - The same missing statements as a [QuickStatements 3.0](https://qs-dev.toolforge.org/) batch in V1 command format (tab-separated, one command per line). Every statement carries the reference `S248 Q107174967` (stated in: CbDD) + `S10626 "<deckenmalerei.eu ID>"`; descriptions are unreferenced. Lines have no `+` prefix, so values already on the item are merged rather than duplicated. Paste the file into QuickStatements to run it.

### existing/ directory

Contains entities that exist in both databases:

- `existing_people.csv` - People already in Wikidata
- `existing_buildings.csv` - Buildings already in Wikidata
- `existing_paintings.csv` - Paintings already in Wikidata
- `existing_rooms.csv` - Rooms already in Wikidata
- `existing_room_sequences.csv` - Room sequences already in Wikidata
