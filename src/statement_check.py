"""
statement_check.py

Compares statements derived from deckenmalerei.eu data (the existing_*.csv files,
i.e. entities already linked to Wikidata) against the statements already present
in Wikidata (cached SPARQL results in sources/), and writes the missing ones both
as QuickStatements CSV and as a QuickStatements 3.0 V1 batch (.qs). The .qs
batch carries a reference (stated in CbDD + deckenmalerei.eu ID) on every
statement.

The comparison logic in this module is generic. Everything specific to an entity
type — which columns map to which properties, which SPARQL result file to read,
where to write output — lives in src.config.STATEMENT_CHECKS. The main() function
runs one check per configured entity type (people, buildings, paintings, rooms,
room sequences).
"""

import csv
import json
import math
import re
from collections.abc import Iterable
from pathlib import Path

from src.config import (
    CBDD_ID_PID,
    CBDD_SOURCE_QID,
    COORDINATE_TOLERANCE_M,
    INSCRIPTION_LANGUAGE,
    STATEMENT_CHECKS,
)
from src.live_terms import Lookup, drop_existing_terms, fetch_terms
from src.quickstatements import qs_line, qs_string, write_qs_file
from src.utils import with_derived_columns

# Property groupings that drive value formatting / comparison. These are keyed by
# Wikidata property ID so they apply uniformly across all entity types.
DESCRIPTION_PIDS = {"Den", "Dde"}
# Labels; "Lmul" is only read from Wikidata (a mul label blocks every language)
LABEL_PIDS = {"Lde", "Len", "Lmul"}
# Aliases are added, never replaced: no live check needed
ALIAS_PIDS = {"Ade"}
TERM_PIDS = DESCRIPTION_PIDS | LABEL_PIDS | ALIAS_PIDS
# "<pid>#qualified": values whose statement already has the value_qualifiers
QUALIFIED_SUFFIX = "#qualified"
DATE_PIDS = {"P571"}
DIMENSION_PIDS = {"P2049", "P2043", "P2048", "P2386"}  # width/length/height/diameter
# CbDD dimensions are in metres (Q11573), as are the existing Wikidata values.
DIMENSION_UNIT = "U11573"
COORDINATE_PIDS = {"P625"}
EARTH_RADIUS_M = 6_371_000
# Quoted plain strings: Bildindex, Iconclass, postal code, GND
STRING_PIDS = {"P2092", "P1256", "P1257", "P281", "P227"}
# Monolingual text properties and the language their CbDD values are in
MONOLINGUAL_PIDS = {
    "P6375": "de",  # street address
    "P1684": INSCRIPTION_LANGUAGE,  # inscription
}

# {qid: {pid: {value: [(qualifier pid, raw qualifier value), ...]}}}
Qualifiers = dict[str, dict[str, dict[str, list[tuple[str, str]]]]]


def extract_qid(url: str) -> str:
    """Extract QID from a Wikidata entity URL."""
    return url.rsplit("/", 1)[-1] if url else ""


# --------------------------------------------------------------------------- #
# Generic value formatting / comparison
# --------------------------------------------------------------------------- #


def format_qs_value(pid: str, val: str) -> str:
    """
    Format a value for QuickStatements CSV.

    - Q-items stay as-is
    - Dates get formatted with precision
    - Quantities get formatted with the metre unit
    - Coordinates get the @LAT/LNG form
    - Configured string properties get quoted
    - Monolingual text properties get the lang:"text" form
    """
    if pid in TERM_PIDS:
        # Labels and descriptions are plain strings
        return val
    if pid in MONOLINGUAL_PIDS:
        return f"{MONOLINGUAL_PIDS[pid]}:{qs_string(val)}"
    if val.startswith("Q"):
        return val
    if pid in COORDINATE_PIDS:
        # Stored internally as "lat/lng"; QuickStatements wants @lat/lng
        return f"@{val}"
    # Dates: 4-digit year
    if pid in DATE_PIDS and len(val) == 4 and val.isdigit():
        return f"+{val}-00-00T00:00:00Z/9"
    if pid in DATE_PIDS and len(val) == 10:
        # Full date like 2024-01-15
        return f"+{val}T00:00:00Z/11"
    # Numeric values (dimensions)
    if pid in DIMENSION_PIDS:
        try:
            float(val)
            return f"{val}{DIMENSION_UNIT}"
        except ValueError:
            return val
    # Plain string (normdata/bildindex, iconclass, postal code)
    if pid in STRING_PIDS:
        return qs_string(val)
    return val


def parse_coordinate(val: str) -> tuple[float, float] | None:
    """
    Parse a coordinate into (lat, lng), or None if it cannot be parsed.

    Accepts the WKT form Wikidata query services return ("Point(lng lat)" from
    WDQS, "POINT(lng lat)" from QLever) and the internal "lat/lng" form built
    from the CSV.
    """
    val = val.strip()
    try:
        if val[:6].upper() == "POINT(" and val.endswith(")"):
            lng, lat = val[6:-1].split()
        elif "/" in val:
            lat, lng = val.split("/", 1)
        else:
            return None
        return float(lat), float(lng)
    except ValueError:
        return None


def normalize_coordinate(val: str) -> str:
    """
    Normalize a coordinate to a comparable "lat,lng" string rounded to 4 decimals.

    Accepts the same forms as parse_coordinate. Returns the input unchanged if it
    cannot be parsed.
    """
    parsed = parse_coordinate(val)
    if parsed is None:
        return val.strip()
    lat, lng = parsed
    return f"{round(lat, 4)},{round(lng, 4)}"


def coordinate_distance_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle (haversine) distance in metres between two (lat, lng) pairs."""
    lat1, lng1 = map(math.radians, a)
    lat2, lng2 = map(math.radians, b)
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def coordinate_is_close(val: str, existing_values: set[str]) -> bool:
    """True if ``val`` lies within COORDINATE_TOLERANCE_M of any existing value."""
    point = parse_coordinate(val)
    if point is None:
        return False
    for other in existing_values:
        other_point = parse_coordinate(other)
        if (
            other_point is not None
            and coordinate_distance_m(point, other_point) <= COORDINATE_TOLERANCE_M
        ):
            return True
    return False


def normalize_for_comparison(pid: str, val: str) -> str:
    """Normalize a value for comparison between potential and existing."""
    # Texts may begin or end with a quotation mark of their own
    if pid in ALIAS_PIDS or pid in LABEL_PIDS:
        return " ".join(val.split()).casefold()
    if pid == "P1684":
        # qs_string writes " as '; compare the text as it would be written
        return " ".join(val.replace('"', "'").split())
    # Strip quotes
    val = val.strip('"')
    if pid in COORDINATE_PIDS:
        return normalize_coordinate(val)
    # Compare dimensions numerically ("3" from CbDD equals "3.0" from Wikidata)
    if pid in DIMENSION_PIDS:
        try:
            return repr(float(val))
        except ValueError:
            return val
    # Normalize dates to just year for comparison
    if pid in DATE_PIDS:
        val = val.removeprefix("+")
        val = val.split("-")[0].split("T")[0]
    return val


# --------------------------------------------------------------------------- #
# Generic comparison engine
# --------------------------------------------------------------------------- #


def unify_wikidata_results(
    data: list[dict], key_to_pid: dict[str, str]
) -> dict[str, dict]:
    """
    Unify duplicate rows from Wikidata query results by item.

    SPARQL results duplicate rows when multiple values exist for a property.
    This merges them into sets per property.
    """
    unified: dict[str, dict[str, set]] = {}

    for row in data:
        item = extract_qid(row.get("item", ""))
        if not item:
            continue

        unified.setdefault(item, {})

        for key, pid in key_to_pid.items():
            val = row.get(key, "")
            if not val:
                continue
            # Normalize entity URLs to QIDs (coordinates keep their Point(...) form)
            if val.startswith("http"):
                val = extract_qid(val)
            # Strip datetime suffixes for inception dates
            if pid in DATE_PIDS and "T" in val:
                val = val.split("T")[0]
            unified[item].setdefault(pid, set()).add(val)

        # Also store labels (not statements, but useful context)
        for label_key in ("itemLabel_de", "itemLabel_en"):
            val = row.get(label_key, "")
            if val:
                unified[item].setdefault(label_key, set()).add(val)

    return unified


def split_cell(raw: str, separator: str = ";") -> list[str]:
    """The values of a multi-valued CSV cell."""
    return [v.strip() for v in raw.split(separator) if v.strip()]


def build_potential_statements(csv_path: str, check: dict) -> dict[str, dict[str, set]]:
    """
    Read an existing_*.csv and build the statements it implies, per QID.

    Driven by the check's ``column_to_pid`` (single-column statements, with
    optional ``value_maps``) and ``coordinate`` (two columns combined into one
    P625 value). Returns {qid: {pid: {value, ...}}}.
    """
    column_to_pid: dict[str, str] = check["column_to_pid"]
    value_maps: dict[str, dict[str, str]] = check.get("value_maps", {})
    coordinate: dict[str, str] | None = check.get("coordinate")
    separators: dict[str, str] = check.get("separators", {})

    potential: dict[str, dict[str, set]] = {}

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            qid = row.get("wikidata_qid", "").strip()
            if not qid:
                continue
            row = with_derived_columns(row)

            potential.setdefault(qid, {})

            for col, pid in column_to_pid.items():
                raw = row.get(col, "").strip()
                if not raw:
                    continue

                values = split_cell(raw, separators.get(col, ";"))
                value_map = value_maps.get(pid)

                for val in values:
                    if value_map is not None:
                        val = value_map.get(val, "")
                        if not val:
                            continue  # skip values we cannot map to Wikidata
                    potential[qid].setdefault(pid, set()).add(val)

            if coordinate:
                lat = row.get(coordinate["lat"], "").strip()
                lng = row.get(coordinate["lng"], "").strip()
                if lat and lng:
                    potential[qid].setdefault(coordinate["pid"], set()).add(
                        f"{lat}/{lng}"
                    )

    unique = set(check.get("unique_values", ()))
    return drop_shared_values(potential, unique) if unique else potential


def drop_shared_values(
    potential: dict[str, dict[str, set]], pids: Iterable[str]
) -> dict[str, dict[str, set]]:
    """
    Remove identifier values that the CbDD gives for more than one item: an
    identifier names one entity, so two records with the same number are a
    CbDD error (or one sits on the wrong item), not two statements to add.
    """
    pids = set(pids)
    owners: dict[tuple[str, str], int] = {}
    for props in potential.values():
        for pid in pids & props.keys():
            for val in props[pid]:
                owners[(pid, val)] = owners.get((pid, val), 0) + 1
    result: dict[str, dict[str, set]] = {}
    for qid, props in potential.items():
        result[qid] = {}
        for pid, vals in props.items():
            kept = {v for v in vals if pid not in pids or owners[(pid, v)] == 1}
            if kept:
                result[qid][pid] = kept
    return result


def load_qualifiers(csv_path: str, check: dict) -> Qualifiers:
    """
    Read the qualifiers configured in the check's ``qualifiers`` from an
    existing_*.csv.

    For every statement value a row yields for a qualified pid, the row's
    qualifier columns (when non-empty) are attached to that value.
    """
    config: dict[str, dict[str, str]] = check.get("qualifiers", {})
    column_config: dict[str, list[tuple[str, str]]] = check.get("column_qualifiers", {})
    if not config and not column_config:
        return {}
    column_to_pid: dict[str, str] = check["column_to_pid"]
    separators: dict[str, str] = check.get("separators", {})

    def cell(row: dict, col: str) -> list[str]:
        return split_cell(row.get(col, "") or "", separators.get(col, ";"))

    qualifiers: Qualifiers = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            qid = row.get("wikidata_qid", "").strip()
            if not qid:
                continue
            for pid, qualifier_columns in config.items():
                pairs = [
                    (q_pid, q_val)
                    for q_pid, q_col in qualifier_columns.items()
                    if (q_val := (row.get(q_col, "") or "").strip())
                ]
                if not pairs:
                    continue
                for col in (c for c, p in column_to_pid.items() if p == pid):
                    for val in cell(row, col):
                        qualifiers.setdefault(qid, {}).setdefault(pid, {}).setdefault(
                            val, list(pairs)
                        )
            for col, pairs in column_config.items():
                pid = column_to_pid[col]
                # values an unqualified column of the same pid gives (the
                # painter among the designers) keep their plain statement
                plain = {
                    v
                    for c, p in column_to_pid.items()
                    if p == pid and c not in column_config
                    for v in cell(row, c)
                }
                for val in cell(row, col):
                    if val in plain:
                        continue
                    current = (
                        qualifiers.setdefault(qid, {})
                        .setdefault(pid, {})
                        .setdefault(val, [])
                    )
                    current += [p for p in pairs if p not in current]
    return qualifiers


def add_value_qualifiers(
    qualifiers: Qualifiers,
    missing: dict[str, dict[str, list]],
    value_qualifiers: dict[str, dict[str, list[tuple[str, str]]]],
) -> Qualifiers:
    """
    Attach the check's ``value_qualifiers`` to the missing statements whose
    value they name, after any row qualifiers. Returns a new Qualifiers dict.
    """
    merged: Qualifiers = {
        qid: {pid: {v: list(p) for v, p in vals.items()} for pid, vals in props.items()}
        for qid, props in qualifiers.items()
    }
    for qid, props in missing.items():
        for pid, vals in props.items():
            fixed = value_qualifiers.get(pid, {})
            for val in vals:
                pairs = fixed.get(val)
                if not pairs:
                    continue
                current = merged.setdefault(qid, {}).setdefault(pid, {})
                current.setdefault(val, [])
                current[val] += [p for p in pairs if p not in current[val]]
    return merged


def require_value_qualifiers(
    existing: dict[str, dict[str, set]],
    value_qualifiers: dict[str, dict[str, list[tuple[str, str]]]],
    key_to_pid: dict[str, str],
) -> dict[str, dict[str, set]]:
    """
    Count a statement whose value has ``value_qualifiers`` as existing only if
    it already carries them, i.e. its value is also under "<pid>#qualified".

    Applies only to pids for which the query provides that key; the others are
    left as they are. Returns a new dict.
    """
    checked = {
        pid for pid in value_qualifiers if pid + QUALIFIED_SUFFIX in key_to_pid.values()
    }
    result: dict[str, dict[str, set]] = {}
    for qid, props in existing.items():
        result[qid] = dict(props)
        for pid in checked & props.keys():
            qualified = props.get(pid + QUALIFIED_SUFFIX, set())
            result[qid][pid] = {
                v
                for v in props[pid]
                if v not in value_qualifiers[pid] or v in qualified
            }
    return result


def load_cbdd_ids(csv_path: str) -> dict[str, str]:
    """
    Map each QID in an existing_*.csv to its deckenmalerei.eu ID.

    Used as the reference for generated statements. If several CbDD entities map
    to the same QID (see errors/duplicates.md), the first one in the file wins.
    """
    ids: dict[str, str] = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            qid = row.get("wikidata_qid", "").strip()
            cbdd_id = row.get("ID", "").strip()
            if qid and cbdd_id:
                ids.setdefault(qid, cbdd_id)
    return ids


def contradicts_address(postal_code: str, addresses: set[str]) -> bool:
    """True if the addresses contain postal codes, none of them ``postal_code``."""
    shape = rf"\b\d{{{len(postal_code)}}}\b" if postal_code.isdigit() else None
    if shape is None:
        return False
    codes = {code for adr in addresses for code in re.findall(shape, adr)}
    return bool(codes) and postal_code not in codes


def compute_missing(
    potential: dict[str, dict[str, set]],
    existing: dict[str, dict[str, set]],
    overwrite_descriptions: bool = False,
    only_if_absent: Iterable[str] = (),
    postal_code_in: dict[str, str] | None = None,
) -> dict[str, dict[str, list]]:
    """
    Compare potential statements against existing ones.
    Returns only the missing statements.

    An item holds one description per language, so a differing CbDD
    description would replace the existing one. Unless
    ``overwrite_descriptions`` is set, descriptions are only proposed for
    items that have none in that language.

    Properties in ``only_if_absent`` (e.g. the street address) are proposed
    only for items without any statement of that property, and only when the
    CbDD yields a single value — a second, differently written value would be
    a duplicate, not an addition.

    ``postal_code_in`` maps a postal code property to an address property; a
    postal code is skipped when the item's addresses name other postal codes
    but not this one.
    """
    only_if_absent = set(only_if_absent)
    postal_code_in = postal_code_in or {}
    missing: dict[str, dict[str, list]] = {}

    for qid, props in potential.items():
        for pid, values in props.items():
            existing_values = existing.get(qid, {}).get(pid, set())
            if (
                pid in DESCRIPTION_PIDS
                and existing_values
                and not overwrite_descriptions
            ):
                continue
            if pid in only_if_absent and (existing_values or len(values) != 1):
                continue
            # A label is never replaced: only for items without one in that
            # language (or "mul"), and only when the CbDD gives exactly one.
            if pid in LABEL_PIDS and (
                existing_values or existing.get(qid, {}).get("Lmul") or len(values) != 1
            ):
                continue
            # An alias is not added where the text is already a label or an
            # alias in that language or "mul"
            if pid in ALIAS_PIDS:
                lang = pid[1:]
                existing_values = (
                    existing_values
                    | existing.get(qid, {}).get("L" + lang, set())
                    | existing.get(qid, {}).get("Lmul", set())
                    | props.get("L" + lang, set())  # the label proposed now
                )
            # Normalize existing values for comparison
            existing_normalized = {
                normalize_for_comparison(pid, v) for v in existing_values
            }

            for val in values:
                val_normalized = normalize_for_comparison(pid, val)
                if val_normalized in existing_normalized:
                    continue
                if pid in COORDINATE_PIDS and coordinate_is_close(val, existing_values):
                    continue
                if pid in postal_code_in and contradicts_address(
                    val, existing.get(qid, {}).get(postal_code_in[pid], set())
                ):
                    continue
                missing.setdefault(qid, {}).setdefault(pid, []).append(val)

    return missing


def statement_qualifiers(
    qualifiers: Qualifiers, qid: str, pid: str, val: str
) -> list[tuple[str, str]]:
    """Formatted (qualifier pid, value) pairs for one statement."""
    return [
        (q_pid, format_qs_value(q_pid, q_val))
        for q_pid, q_val in qualifiers.get(qid, {}).get(pid, {}).get(val, [])
    ]


def write_quickstatements_csv(
    missing: dict[str, dict[str, list]],
    output_path: str,
    qualifiers: Qualifiers | None = None,
) -> int:
    """
    Write missing statements as QuickStatements CSV.

    Uses proper QS format: qid as first column, property IDs as column headers,
    each followed by its qualifier columns (``qal<number>``). One row per
    statement (only the relevant property and qualifier columns are filled).

    Returns total number of statements written.
    """
    qualifiers = qualifiers or {}
    # Collect all property IDs used, and the qualifier pids used per property
    all_pids: set[str] = set()
    qualifier_pids: dict[str, set[str]] = {}
    for qid, props in missing.items():
        all_pids.update(props.keys())
        for pid, vals in props.items():
            for val in vals:
                for q_pid, _ in statement_qualifiers(qualifiers, qid, pid, val):
                    qualifier_pids.setdefault(pid, set()).add(q_pid)

    header = ["qid"]
    column_index: dict[tuple[str, str], int] = {}
    for pid in sorted(all_pids):
        column_index[(pid, "")] = len(header)
        header.append(pid)
        for q_pid in sorted(qualifier_pids.get(pid, ())):
            column_index[(pid, q_pid)] = len(header)
            header.append("qal" + q_pid.removeprefix("P"))

    total = 0
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)

        for qid in sorted(missing.keys()):
            props = missing[qid]
            for pid in sorted(all_pids):
                for val in props.get(pid, []):
                    row = [""] * len(header)
                    row[0] = qid
                    row[column_index[(pid, "")]] = format_qs_value(pid, val)
                    for q_pid, q_val in statement_qualifiers(qualifiers, qid, pid, val):
                        row[column_index[(pid, q_pid)]] = q_val
                    w.writerow(row)
                    total += 1

    return total


def write_quickstatements_v1(
    missing: dict[str, dict[str, list]],
    output_path: str,
    cbdd_ids: dict[str, str],
    qualifiers: Qualifiers | None = None,
) -> int:
    """
    Write missing statements as a QuickStatements 3.0 batch (V1 commands).

    One command per statement, items and properties in sorted order, with the
    statement's configured qualifiers (see ``load_qualifiers``). Statements
    get the reference ``S248 <CbDD>  S10626 "<deckenmalerei.eu ID>"`` when the
    item's CbDD ID is known; descriptions take no reference. Lines carry no
    "+" prefix, so values already present are merged rather than duplicated.

    Returns total number of commands written.
    """

    qualifiers = qualifiers or {}

    def lines():
        for qid in sorted(missing):
            cbdd_id = cbdd_ids.get(qid)
            refs = (
                [("P248", CBDD_SOURCE_QID), (CBDD_ID_PID, qs_string(cbdd_id))]
                if cbdd_id
                else []
            )
            for pid in sorted(missing[qid]):
                for val in missing[qid][pid]:
                    if pid in TERM_PIDS:
                        # labels, descriptions and aliases take no reference
                        yield qs_line(qid, pid, qs_string(val))
                    else:
                        yield qs_line(
                            qid,
                            pid,
                            format_qs_value(pid, val),
                            qualifiers=statement_qualifiers(qualifiers, qid, pid, val),
                            references=refs,
                        )

    return write_qs_file(lines(), output_path)


# --------------------------------------------------------------------------- #
# Per-entity-type runner
# --------------------------------------------------------------------------- #


def run_statement_check(
    label: str,
    check: dict,
    overwrite_descriptions: bool = False,
    term_lookup: Lookup = fetch_terms,
) -> dict | None:
    """
    Run the statement check for one entity type.

    Returns a stats dict, or None if required input files are missing (in which
    case a note is printed and the check is skipped). See ``compute_missing``
    for ``overwrite_descriptions``. Proposed labels and descriptions are
    checked with ``term_lookup`` (the live Wikidata API) before they are
    written; see src.live_terms.
    """
    existing_csv = check["existing_csv"]
    wd_query_json = check["wd_query_json"]
    output_csv = check["output_csv"]

    for f in (existing_csv, wd_query_json):
        if not Path(f).exists():
            print(f"  [{label}] skipped — missing input file: {f}")
            return None

    with open(wd_query_json, encoding="utf-8") as f:
        wd_raw = json.load(f)
    existing = require_value_qualifiers(
        unify_wikidata_results(wd_raw, check["wd_query_key_to_pid"]),
        check.get("value_qualifiers", {}),
        check["wd_query_key_to_pid"],
    )

    potential = build_potential_statements(existing_csv, check)
    missing = compute_missing(
        potential,
        existing,
        overwrite_descriptions,
        check.get("only_if_absent", ()),
        check.get("postal_code_in"),
    )
    missing, dropped_terms = drop_existing_terms(
        missing, term_lookup, overwrite_descriptions, TERM_PIDS
    )
    if dropped_terms:
        print(
            f"    {dropped_terms} label(s)/description(s) dropped: "
            "the item has one now (live check)"
        )

    Path(output_csv).parent.mkdir(parents=True, exist_ok=True)
    qualifiers = add_value_qualifiers(
        load_qualifiers(existing_csv, check),
        missing,
        check.get("value_qualifiers", {}),
    )
    count = write_quickstatements_csv(missing, output_csv, qualifiers)
    output_qs = str(Path(output_csv).with_suffix(".qs"))
    write_quickstatements_v1(
        missing, output_qs, load_cbdd_ids(existing_csv), qualifiers
    )

    total_existing = sum(
        len(vals)
        for props in existing.values()
        for pid, vals in props.items()
        if not pid.startswith("itemLabel")
        and pid != "Lmul"
        and not pid.endswith(QUALIFIED_SUFFIX)
    )
    total_potential = sum(
        len(vals) for props in potential.values() for vals in props.values()
    )

    # Breakdown by property
    by_property_missing: dict[str, int] = {}
    for props in missing.values():
        for pid, vals in props.items():
            by_property_missing[pid] = by_property_missing.get(pid, 0) + len(vals)
    by_property_potential: dict[str, int] = {}
    for props in potential.values():
        for pid, vals in props.items():
            by_property_potential[pid] = by_property_potential.get(pid, 0) + len(vals)

    print(f"  [{label}] items in Wikidata: {len(existing)}")
    print(f"    existing statements:  {total_existing}")
    print(f"    potential statements: {total_potential}")
    print(f"    missing statements:   {count}")
    all_pids = sorted(set(by_property_missing) | set(by_property_potential))
    if all_pids:
        print(f"    {'property':8s}  {'missing':>8s} / {'potential':>9s}  {'%':>6s}")
        for pid in all_pids:
            m = by_property_missing.get(pid, 0)
            p = by_property_potential.get(pid, 0)
            pct = f"{(m / p * 100):.1f}%" if p > 0 else "-"
            print(f"    {pid:8s}  {m:>8d} / {p:>9d}  {pct:>6s}")
    print(f"    -> {output_csv}")
    print(f"    -> {output_qs}")

    return {
        "label": label,
        "potential": total_potential,
        "existing": total_existing,
        "missing": count,
    }


def main(overwrite_descriptions: bool = False) -> None:
    """Run the statement check for every configured entity type."""
    results: list[dict] = []
    for label, check in STATEMENT_CHECKS.items():
        print(f"\nChecking statements for {label}...")
        stats = run_statement_check(label, check, overwrite_descriptions)
        if stats:
            results.append(stats)

    if not results:
        print("\nNo statement checks ran (no Wikidata query files found).")
        return

    total_potential = sum(r["potential"] for r in results)
    total_missing = sum(r["missing"] for r in results)

    print(f"\n{'=' * 50}")
    print("Statement check summary:")
    print(f"  {'type':16s}  {'missing':>8s} / {'potential':>9s}")
    for r in results:
        print(f"  {r['label']:16s}  {r['missing']:>8d} / {r['potential']:>9d}")
    print(f"  {'total':16s}  {total_missing:>8d} / {total_potential:>9d}")
    if total_potential > 0:
        coverage = ((total_potential - total_missing) / total_potential) * 100
        print(f"  Coverage (already in Wikidata): {coverage:.1f}%")


if __name__ == "__main__":
    import sys

    main(overwrite_descriptions="--overwrite-descriptions" in sys.argv[1:])
