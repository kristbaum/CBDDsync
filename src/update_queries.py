"""
update_queries.py

Re-runs the Wikidata SPARQL queries on the Wikidata Query Service
(query-next.wikidata.org) and replaces the cached results in sources/:

  - query.csv
      every item carrying a deckenmalerei.eu ID (P10626)
  - query_<type>_statements.json
      statements already present in Wikidata per entity type, used by
      src/statement_check.py

Usage (from the repository root):

    uv run python -m src.update_queries                 # all files
    uv run python -m src.update_queries people paintings  # only these

Every prefix is declared explicitly and there is no label service, so the
queries also run unchanged on QLever (https://qlever.dev/api/wikidata).
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SOURCES_DIR = Path("sources")

SPARQL_ENDPOINT = "https://query-next.wikidata.org/sparql"
USER_AGENT = "CBDDsync/0.1 (https://github.com/kristbaum/CBDDsync)"

# Declared explicitly rather than relying on WDQS's built-in prefixes, so the
# queries stay portable to endpoints without them (e.g. QLever).
PREFIXES = """
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
PREFIX pq: <http://www.wikidata.org/prop/qualifier/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX schema: <http://schema.org/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
"""

ENTITY_QUERY = (
    PREFIXES
    + """
SELECT ?item ?deckenmalerei_eu_ID WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID.
}
"""
)

PEOPLE_STATEMENTS_QUERY = (
    PREFIXES
    + """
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
"""
)

# Street address and postal code are read at every rank (p:/ps:, not wdt:):
# they are only proposed for items that have none, and a deprecated address
# must not be re-added as a new one.
BUILDING_STATEMENTS_QUERY = (
    PREFIXES
    + """
SELECT DISTINCT ?item ?inception ?streetAddress ?postalCode ?coordinate WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID.
  OPTIONAL { ?item wdt:P571 ?inception. }
  OPTIONAL { ?item p:P6375/ps:P6375 ?streetAddress. }
  OPTIONAL { ?item p:P281/ps:P281 ?postalCode. }
  OPTIONAL { ?item wdt:P625 ?coordinate. }
}
"""
)

# Further building values, one UNION branch per property: a row per value
# instead of the cross product separate OPTIONALs would give. GND and
# Bildindex at every rank (only proposed for items without one).
BUILDING_RELATIONS_QUERY = (
    PREFIXES
    + """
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
"""
)

# Result keys match src.config.WD_QUERY_KEY_TO_PID exactly.
PAINTING_STATEMENTS_QUERY = (
    PREFIXES
    + """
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
"""
)

# Further painting values, as UNION branches (see BUILDING_RELATIONS_QUERY).
PAINTING_RELATIONS_QUERY = (
    PREFIXES
    + """
SELECT DISTINCT ?item ?afterWorkBy ?depicts ?inscription ?itemAltLabel_de WHERE {
  ?item wdt:P10626 ?deckenmalerei_eu_ID.
  { ?item wdt:P1877 ?afterWorkBy. }
  UNION { ?item wdt:P180 ?depicts. }
  UNION { ?item wdt:P1684 ?inscription. }
  UNION { ?item skos:altLabel ?itemAltLabel_de. FILTER(LANG(?itemAltLabel_de) = "de") }
}
"""
)

ROOM_STATEMENTS_QUERY = (
    PREFIXES
    + """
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
"""
)

# name -> (output file in sources/, query or tuple of queries). "entities" is
# written as CSV, the statement queries as flattened JSON; the results of
# several queries are concatenated (statement_check merges rows per item). Rooms and room sequences share the same
# query (README.md); they are only distinguished by which entities happen to
# carry P10626 in each Wikidata class.
QUERIES = {
    "entities": ("query.csv", ENTITY_QUERY),
    "people": ("query_people_statements.json", PEOPLE_STATEMENTS_QUERY),
    "buildings": (
        "query_building_statements.json",
        (BUILDING_STATEMENTS_QUERY, BUILDING_RELATIONS_QUERY),
    ),
    "paintings": (
        "query_painting_statements.json",
        (PAINTING_STATEMENTS_QUERY, PAINTING_RELATIONS_QUERY),
    ),
    "rooms": ("query_room_statements.json", ROOM_STATEMENTS_QUERY),
    "room_sequences": ("query_room_sequence_statements.json", ROOM_STATEMENTS_QUERY),
}


def queries_for(name: str) -> list[str]:
    """The SPARQL queries whose results make up the file of ``name``."""
    query = QUERIES[name][1]
    return [query] if isinstance(query, str) else list(query)


def fetch(url: str, accept: str, data: bytes | None = None) -> bytes:
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    request = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(request) as response:
        return response.read()


def run_sparql_query(query: str, accept: str) -> bytes:
    # Content negotiation via the Accept header is what the SPARQL protocol
    # actually honors; a "format" query param is unreliable. POST keeps the
    # long statement queries out of the URL.
    body = urllib.parse.urlencode({"query": query}).encode()
    return fetch(SPARQL_ENDPOINT, accept=accept, data=body)


def simplify_bindings(raw_json: bytes) -> list[dict]:
    """Flatten SPARQL JSON results into a list of {var: value} dicts."""
    data = json.loads(raw_json)
    return [
        {var: binding["value"] for var, binding in row.items()}
        for row in data["results"]["bindings"]
    ]


def select_queries(names: list[str]) -> list[str]:
    """Validate the requested query names; no names means all of them."""
    unknown = [n for n in names if n not in QUERIES]
    if unknown:
        raise ValueError(
            f"unknown query name(s): {', '.join(unknown)} "
            f"(choose from: {', '.join(QUERIES)})"
        )
    return names or list(QUERIES)


def update_query(name: str) -> str:
    """Run one query and replace its file in sources/. Returns a summary."""
    filename = QUERIES[name][0]
    path = SOURCES_DIR / filename
    if filename.endswith(".csv"):
        (query,) = queries_for(name)
        data = run_sparql_query(query, accept="text/csv")
        rows = max(data.count(b"\n") - 1, 0)
        path.write_bytes(data)
    else:
        bindings = [
            row
            for query in queries_for(name)
            for row in simplify_bindings(
                run_sparql_query(query, accept="application/sparql-results+json")
            )
        ]
        rows = len(bindings)
        path.write_text(
            json.dumps(bindings, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    return f"sources/{filename} ({rows} rows)"


def update_queries(names: list[str]) -> int:
    """Run the given queries; returns the number that failed."""
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name in select_queries(names):
        print(f"Querying Wikidata for {name}...")
        try:
            print(f"  -> {update_query(name)}")
        except (urllib.error.URLError, ValueError, KeyError) as e:
            # The old file is left untouched: it is only written after success.
            print(f"  !! {name} failed: {e}", file=sys.stderr)
            failed += 1
    return failed


def main() -> None:
    ap = argparse.ArgumentParser(
        description=(
            "Re-run the Wikidata queries on query-next.wikidata.org "
            "and update sources/."
        )
    )
    ap.add_argument(
        "names",
        nargs="*",
        metavar="name",
        help=f"queries to run (default: all): {', '.join(QUERIES)}",
    )
    args = ap.parse_args()
    try:
        failed = update_queries(args.names)
    except ValueError as e:
        ap.error(str(e))
    if failed:
        sys.exit(f"{failed} quer{'y' if failed == 1 else 'ies'} failed")
    print("✓ Query results updated.")


if __name__ == "__main__":
    main()
