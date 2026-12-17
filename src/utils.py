"""
utils.py

Helper functions for data processing and transformation.
"""

import re
from typing import Any

from src.config import POSITION_MAP


def map_position_to_wd(pos: Any) -> str:
    """
    Map a position dict (or list/str) to semicolon-separated Q IDs.

    Args:
        pos: Position data, can be dict, list, or string

    Returns:
        Wikidata Q ID string or empty string if no mapping found
    """
    if not pos:
        return "Q3305213"  # Everything is painting by default
    keys = []
    if isinstance(pos, dict):
        for k, v in pos.items():
            if v:
                keys.append(k)
    elif isinstance(pos, list):
        keys = [str(x) for x in pos]
    else:
        keys = [str(pos)]

    # Return only the first mapped/true position (these values are exclusive)
    for k in keys:
        key_normal = str(k).strip().lower()
        q = POSITION_MAP.get(key_normal)
        if q:
            return f"{q}"
        return key_normal
    return ""


def join_list_field(value: Any) -> str:
    """
    Join list values into a semicolon-separated string.

    Args:
        value: Value to join, can be None, list, or other type

    Returns:
        Semicolon-separated string or string representation of value
    """
    if value is None:
        return ""
    if isinstance(value, list):
        # join list values into a semicolon-separated string
        return ";".join(str(x) for x in value)
    return str(value)


def map_and_join(items: Any, mapping: dict[str, str]) -> str:
    """
    Map items using a mapping dict and join with semicolons.

    Args:
        items: Items to map, can be string, list, or None
        mapping: Dictionary mapping items to their values

    Returns:
        Semicolon-separated string of mapped values
    """
    if not items:
        return ""
    if isinstance(items, str):
        items = [items]
    mapped = []
    for it in items:
        q = mapping.get(it)
        if q:
            mapped.append(q)
    if not mapped:
        return ""
    return ";".join(mapped)


def extract_bildindex(normdata: Any) -> str:
    """
    Extract numeric bildindex from normdata['bildindex'].

    Handles values like 'obj23829038?part=3' and returns '23829038'.

    Args:
        normdata: Dictionary containing bildindex data or None

    Returns:
        Numeric bildindex string or empty string if missing or malformed
    """
    if not normdata or not isinstance(normdata, dict):
        return ""
    val = normdata.get("bildindex")
    if not val:
        return ""
    s = str(val)
    # Explicit 'obj' prefix followed by digits
    m = re.search(r"(?i)obj(\d+)", s)
    if m:
        return m.group(1)
    # fallback: first run of digits (will ignore '?part=..')
    m2 = re.search(r"(\d+)", s)
    if m2:
        return m2.group(1)
    return ""


def extract_gnd(normdata: Any) -> str:
    """
    Extract the GND ID from normdata['gnd'].

    Args:
        normdata: Dictionary containing normdata or None

    Returns:
        GND ID string or empty string if missing
    """
    if not normdata or not isinstance(normdata, dict):
        return ""
    val = normdata.get("gnd")
    return str(val).strip() if val else ""


def process_verbal_dating(val: Any) -> str:
    """
    Validate and normalize verbaleDating field.

    Accepts:
      - exact four-digit year: "1820" -> "1820"
      - approximate forms like "ca. 1820" (case-insensitive) -> "ca. 1820"

    Args:
        val: Dating value to process

    Returns:
        Normalized dating string or empty string for invalid formats
    """
    if val is None:
        return ""
    s = str(val).strip()
    if re.match(r"^\d{4}$", s):
        return s
    m = re.match(r"^(?:ca\.?|c\.?|circa|um\.?)\s*(\d{4})$", s, re.IGNORECASE)
    if m:
        return m.group(1)
    return ""


def full_address(street: Any, zip_code: Any, locality: Any) -> str:
    """
    Street address (P6375) in the form Wikidata expects: "Street N, PLZ Ort".

    P6375 holds the complete address including postal code and town, but not
    the country (cf. its example "Platz der Republik 1, 11011 Berlin"). Returns
    "" without a street: a town alone is not a street address.
    """
    street = str(street or "").strip()
    if not street:
        return ""
    town = " ".join(
        x for x in (str(zip_code or "").strip(), str(locality or "").strip()) if x
    )
    return f"{street}, {town}" if town else street


def with_derived_columns(row: dict) -> dict:
    """A CbDD row (CSV row or entity) plus the columns computed from it."""
    return {
        **row,
        "fullAddress": full_address(
            row.get("addressStreet"), row.get("addressZip"), row.get("addressLocality")
        ),
        # German labels: a person's name in natural order, or the CbDD title
        "personLabel_de": natural_name(row.get("appellation")),
        "titleLabel_de": term_text(row.get("appellation")),
    }


# Name particles CbDD writes after the given name: "Brockdorff, Cai Lorenz von"
NAME_PARTICLE = re.compile(
    r"\s+(von und zu|von der|von dem|von|zu|vom|de|di|da|del|van|van der)$"
)
# Titles in a CbDD name: such names need a person to build the label
NAME_TITLE = re.compile(
    r"\b(Abt|Äbtissin|Fürstäbtissin|Fürstabt|Propst|Pröpstin|Prior|Priorin"
    r"|Freiherr|Freifrau|Freiin|Graf|Gräfin|Gäfin|Reichsgraf|Reichsgräfin|Fürst"
    r"|Fürstin|Herzog|Herzogin|Markgraf|Markgräfin|Landgraf|Landgräfin|Kurfürst"
    r"|Kurfürstin|König|Königin|Kaiser|Kaiserin|Prinz|Prinzessin|Bischof"
    r"|Fürstbischof|Erzbischof|Kardinal|Pfalzgraf|Pfalzgräfin|Edler|Ritter|Pater"
    r"|Frater|geb|gen|Dr)\b"
)
MAX_TERM = 250  # Wikidata's limit for labels and descriptions


def natural_name(appellation: Any) -> str:
    """
    A CbDD person name ("Surname, Given") in the natural order Wikidata labels
    use ("Given Surname"), or "" when that order is not safe to derive.

    Only the plain two-part form is converted, with a trailing particle moved
    before the surname. Names with further parts (territories, "d. Ä."), a
    title (Graf, Abt, geb., …) or a parenthesis are left for a person to label.
    """
    name = re.sub(r"\s+", " ", str(appellation or "")).strip()
    if not name or "(" in name or "?" in name or NAME_TITLE.search(name):
        return ""
    parts = [p.strip() for p in name.split(",")]
    if len(parts) == 1:
        return name
    if len(parts) != 2 or not all(parts):
        return ""
    surname, given = parts
    m = NAME_PARTICLE.search(given)
    if m:
        given, surname = given[: m.start()], f"{m.group(1)} {surname}"
    return term_text(f"{given} {surname}")


def term_text(text: Any) -> str:
    """A label/description Wikidata accepts: one line, at most 250 characters."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= MAX_TERM else text[: MAX_TERM - 1] + "…"
