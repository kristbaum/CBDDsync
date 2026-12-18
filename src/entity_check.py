"""
exists_in_both.py

Reads inputs from the sources directory:
  - query.csv (columns: item, deckenmalerei_eu_ID)
  - entities.json (list of entity dicts)
  - relations.json (list of relationship dicts)

Writes six CSV files:
  Missing entities (not in query.csv):
    - missing/missing_people.csv        (ACTOR_PERSON)
    - missing/missing_buildings.csv     (OBJECT_BUILDING)
    - missing/missing_paintings.csv     (OBJECT_PAINTING)

  Existing entities (in query.csv):
    - existing/existing_people.csv      (ACTOR_PERSON)
    - existing/existing_buildings.csv   (OBJECT_BUILDING)
    - existing/existing_paintings.csv   (OBJECT_PAINTING)

Each output CSV has headers specific to the entity type.
Also prints a brief summary.
"""

import csv
import json
import sys
from pathlib import Path

from src.config import (
    CATEGORIES,
    COAT_OF_ARMS_ICONCLASS,
    COLUMNS_EXISTING,
    COLUMNS_MISSING,
    CONDITION_MAP,
    INSCRIPTION_SEPARATOR,
    PORTRAIT_ICONCLASS,
    PRODUCTION_MATERIAL_MAP,
    PRODUCTION_METHOD_MAP,
    RELATION_COLUMNS,
)
from src.utils import (
    aliases,
    extract_bildindex,
    extract_gnd,
    extract_inscriptions,
    join_list_field,
    map_and_join,
    map_position_to_wd,
    process_verbal_dating,
)


def find_building_for_painting(
    painting_id: str,
    entities_by_id: dict[str, dict],
    relations_by_source: dict[str, list[dict]],
    relations_by_target: dict[str, list[dict]],
    visited: set[str] | None = None,
) -> dict | None:
    """
    Follow PART relations from painting_id until an OBJECT_BUILDING is found.
    Paintings are typically part of a room/building hierarchy.
    Painting appears as relTar and relDir is '->', parent is in ID (ID -> relTar)
    Returns the building entity dict or None.
    """
    if visited is None:
        visited = set()
    if painting_id in visited:
        return None
    visited.add(painting_id)

    for r in relations_by_target.get(painting_id, []):
        if r.get("relDir") == "->" and r.get("sType", "").upper() == "PART":
            parent_id = r.get("ID")
            if not parent_id:
                continue
            parent_entity = entities_by_id.get(parent_id)
            if parent_entity:
                if parent_entity.get("sType") == "OBJECT_BUILDING":
                    return parent_entity
                # Recurse upward
                building = find_building_for_painting(
                    parent_id,
                    entities_by_id,
                    relations_by_source,
                    relations_by_target,
                    visited,
                )
                if building:
                    return building
    return None


def related_qids(
    entity_id: str,
    relation_types: tuple[str, ...],
    relations_by_source: dict[str, list[dict]],
    internal_to_q: dict[str, str],
) -> list[str]:
    """
    QIDs of the entities ``entity_id`` points to (``->``) with one of
    ``relation_types``, in relation order, without duplicates; related
    entities that are not on Wikidata are left out.
    """
    qids: list[str] = []
    for r in relations_by_source.get(entity_id, []):
        if r.get("relDir") != "->" or r.get("sType", "").upper() not in relation_types:
            continue
        q = internal_to_q.get(r.get("relTar", ""))
        if q and q not in qids:
            qids.append(q)
    return qids


def depicts_reference_persons(iconography: object) -> bool:
    """
    True unless the painting's Iconclass codes show a coat of arms without a
    portrait: then its REFERENCE_PERSONS are the arms' bearers, which the
    painting does not depict (P180).
    """
    codes = [str(c) for c in iconography] if isinstance(iconography, list) else []
    arms = any(c.startswith(COAT_OF_ARMS_ICONCLASS) for c in codes)
    portrait = any(c.startswith(PORTRAIT_ICONCLASS) for c in codes)
    return portrait or not arms


def condition_qids(condition: object) -> str:
    """The mapped Wikidata QIDs of the true CbDD condition flags, ";"-joined."""
    if not isinstance(condition, dict):
        return ""
    return ";".join(
        CONDITION_MAP[key]
        for key, value in condition.items()
        if value is True and CONDITION_MAP.get(key)
    )


def build_internal_to_q() -> dict:
    d = {}
    with open("sources/query.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            item = (row.get("item") or "").strip()
            internal = (row.get("deckenmalerei_eu_ID") or "").strip()
            if item and internal:
                # item is a Wikidata URL like http://www.wikidata.org/entity/Q12345
                q = item.rsplit("/", 1)[-1]
                d[internal] = q
    return d


def load_query_ids() -> set[str]:
    ids: set[str] = set()
    with open("sources/query.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            internal_id = (row.get("deckenmalerei_eu_ID") or "").strip()
            if internal_id:
                ids.add(internal_id)
    return ids


def load_entities() -> list[dict]:
    with open("sources/entities.json", encoding="utf-8") as f:
        data = json.load(f)
    # Expect a list of dicts
    return [e for e in data if isinstance(e, dict)]


def filter_missing(
    entities: list[dict], present_ids: set[str], stype: str
) -> list[dict]:
    return [
        e
        for e in entities
        if e.get("sType") == stype and e.get("ID") not in present_ids
    ]


def filter_existing(
    entities: list[dict], present_ids: set[str], stype: str
) -> list[dict]:
    return [
        e for e in entities if e.get("sType") == stype and e.get("ID") in present_ids
    ]


def write_csv(
    stype: str,
    entities: list[dict],
    filename: str,
    columns: dict,
    relations_by_source: dict | None = None,
    relations_by_target: dict | None = None,
    internal_to_q: dict | None = None,
    entities_by_id: dict | None = None,
) -> None:
    cols = columns.get(stype, ["appellation", "ID"])
    with open(filename, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for e in entities:
            row = []
            for c in cols:
                if c == "url":
                    entity_id = e.get("ID", "")
                    row.append(f"https://www.deckenmalerei.eu/{entity_id}")
                elif c == "wikishootme":
                    lat = e.get("locationLat", "")
                    lng = e.get("locationLng", "")
                    row.append(
                        f"https://wikishootme.toolforge.org/#lat={lat}&lng={lng}&zoom=18"
                    )

                # Special handling for painting fields that need mapping/formatting
                elif c == "processedDating":
                    row.append(process_verbal_dating(e.get("verbaleDating")))
                elif c == "wikidata_qid":
                    # QID from the internal_to_q mapping (all entity types)
                    entity_id = e.get("ID", "")
                    qid = (internal_to_q or {}).get(entity_id, "")
                    row.append(qid)
                elif c == "gnd":
                    row.append(extract_gnd(e.get("normdata")))
                elif c == "aliases_de":
                    row.append(
                        ";".join(
                            aliases(
                                e.get("alternativeNames"),
                                person=stype == "ACTOR_PERSON",
                            )
                        )
                    )
                elif c in RELATION_COLUMNS.get(stype, {}):
                    qids = related_qids(
                        e.get("ID", ""),
                        RELATION_COLUMNS[stype][c],
                        relations_by_source or {},
                        internal_to_q or {},
                    )
                    if c == "referencePerson" and not depicts_reference_persons(
                        e.get("iconography")
                    ):
                        qids = []
                    row.append(";".join(qids))
                elif c in ("width", "length", "height", "diameter"):
                    dim = e.get("dimension") or {}
                    val = dim.get(c)
                    row.append(val if val is not None else "")
                elif c == "condition":
                    row.append(condition_qids(e.get("condition")))
                elif c in ("location", "partOf"):
                    # Wikidata QID of the host building (via PART relations)
                    building = find_building_for_painting(
                        e.get("ID", ""),
                        entities_by_id or {},
                        relations_by_source or {},
                        relations_by_target or {},
                    )
                    qid = (
                        (internal_to_q or {}).get(building.get("ID", ""))
                        if building
                        else ""
                    )
                    row.append(qid or "")
                elif stype == "OBJECT_BUILDING" and c == "bildindex":
                    row.append(extract_bildindex(e.get("normdata")))
                elif stype == "OBJECT_PAINTING":
                    if c == "productionMethods_wd":
                        row.append(
                            map_and_join(
                                e.get("productionMethods"), PRODUCTION_METHOD_MAP
                            )
                        )
                    elif c == "productionMaterials_wd":
                        row.append(
                            map_and_join(
                                e.get("productionMaterials"), PRODUCTION_MATERIAL_MAP
                            )
                        )
                    elif c == "normdata":
                        row.append(extract_bildindex(e.get("normdata")))
                    elif c == "position":
                        row.append(map_position_to_wd(e.get("position")))
                    elif c == "iconography":
                        row.append(join_list_field(e.get("iconography")))
                    elif c == "description_en":
                        # Find building for painting and generate English description
                        building = find_building_for_painting(
                            e.get("ID", ""),
                            entities_by_id or {},
                            relations_by_source or {},
                            relations_by_target or {},
                        )
                        if building:
                            building_name = building.get("appellation", "")
                            row.append(f"painting in {building_name}")
                        else:
                            row.append("")
                    elif c == "description_de":
                        # Find building for painting and generate German description
                        building = find_building_for_painting(
                            e.get("ID", ""),
                            entities_by_id or {},
                            relations_by_source or {},
                            relations_by_target or {},
                        )
                        if building:
                            building_name = building.get("appellation", "")
                            row.append(f"Malerei in {building_name}")
                        else:
                            row.append("")
                    elif c == "inscription":
                        row.append(
                            INSCRIPTION_SEPARATOR.join(
                                extract_inscriptions(e.get("signature"))
                            )
                        )
                    else:
                        row.append(e.get(c, ""))

                else:
                    row.append(e.get(c))
            w.writerow(row)


def main() -> None:
    """
    Main function to process entities and generate CSV reports.

    Checks for required input files, loads data, and generates missing/existing
    entity reports for people, buildings, and paintings.

    Raises:
        SystemExit: If required input files are missing.
    """
    # Validate required files exist
    required_files = [
        "sources/query.csv",
        "sources/entities.json",
        "sources/relations.json",
    ]

    missing_files = []
    for file_path in required_files:
        if not Path(file_path).exists():
            missing_files.append(file_path)

    if missing_files:
        print("ERROR: Missing required input files:", file=sys.stderr)
        for f in missing_files:
            print(f"  - {f}", file=sys.stderr)
        print(
            "\nPlease ensure all required files are present in the sources/ directory.",
            file=sys.stderr,
        )
        sys.exit(1)

    # Create output directories if they don't exist
    Path("missing").mkdir(exist_ok=True)
    Path("existing").mkdir(exist_ok=True)

    # Load data
    try:
        present_ids = load_query_ids()
        entities = load_entities()
    except (OSError, csv.Error, ValueError) as e:
        print(f"ERROR: Failed to load input data: {e}", file=sys.stderr)
        sys.exit(1)

    # Build entity lookup dict
    entities_by_id: dict[str, dict] = {}
    for e in entities:
        eid = e.get("ID")
        if eid:
            entities_by_id[eid] = e

    # Load and index relations
    try:
        with open("sources/relations.json", encoding="utf-8") as f:
            relations = json.load(f)
    except (OSError, ValueError) as e:
        print(f"ERROR: Failed to load relations: {e}", file=sys.stderr)
        sys.exit(1)

    relations_by_source: dict[str, list[dict]] = {}
    relations_by_target: dict[str, list[dict]] = {}
    for r in relations:
        src = r.get("ID")
        if src:
            relations_by_source.setdefault(src, []).append(r)
        # Also index by target for reverse lookups
        tar = r.get("relTar")
        if tar:
            relations_by_target.setdefault(tar, []).append(r)

    internal_to_q = build_internal_to_q()

    missing_results: dict[str, list[dict]] = {}
    existing_results: dict[str, list[dict]] = {}

    for stype, label in CATEGORIES.items():
        # Generate missing CSVs
        missing = filter_missing(entities, present_ids, stype)
        missing_results[label] = missing
        write_csv(
            stype,
            missing,
            f"missing/missing_{label}.csv",
            COLUMNS_MISSING,
            relations_by_source=relations_by_source,
            relations_by_target=relations_by_target,
            internal_to_q=internal_to_q,
            entities_by_id=entities_by_id,
        )

        # Generate existing CSVs
        existing = filter_existing(entities, present_ids, stype)
        existing_results[label] = existing
        write_csv(
            stype,
            existing,
            f"existing/existing_{label}.csv",
            COLUMNS_EXISTING,
            relations_by_source=relations_by_source,
            relations_by_target=relations_by_target,
            internal_to_q=internal_to_q,
            entities_by_id=entities_by_id,
        )

    print("Summary of missing entities (not in query.csv):")
    total_missing = 0
    for label, ents in missing_results.items():
        print(f"  {label:10s}: {len(ents)}")
        total_missing += len(ents)
    print(f"  {'total':10s}: {total_missing}")

    print("\nSummary of existing entities (in query.csv):")
    total_existing = 0
    for label, ents in existing_results.items():
        print(f"  {label:10s}: {len(ents)}")
        total_existing += len(ents)
    print(f"  {'total':10s}: {total_existing}")


if __name__ == "__main__":
    main()
