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


# Quotation marks CbDD puts around the literal text of an inscription
_QUOTED = re.compile(
    r"„([^“”\"]+)[“”\"]|“([^”]+)”|\"([^\"]+)\"|‚([^‘’']+)[‘’']|›([^‹]+)‹|»([^«]+)«"
)
# Words of a German commentary around an inscription ("Unten links: …",
# "… und …", "datiert rechts unten am Stein"): such a field is not the text
# itself, so it is skipped unless the inscription is quoted.
_COMMENTARY = re.compile(
    r"\b(links|rechts|unten|oben|mitte|darunter|darüber|signiert|signatur"
    r"|datiert|bezeichnet|bez|beschriftet|inschrift|ligiert|vermutlich|lesbar"
    r"|übersetzung|und|oder|sowie|am|auf|im)\b"
)
# A translation or note after the text: " (Die Früchte …)", " (ligiert)".
# Editorial brackets inside a word ("GAVDEN(T)") are kept.
_TRAILING_NOTE = re.compile(r"\s+\([^()]*[a-zäöüß][^()]*\)$")
MAX_INSCRIPTION = 400
_TRAILING_PARENTHESIS = re.compile(r"\s+\([^()]*\)$")
# After the comma of a person name: an epithet rather than given names
# (lowercase start, Latin origin adjective "Campidonensis")
_IDENTIFIER = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|[\dX-]+")
_EPITHET = re.compile(r"^\s*[a-zäöü]|\w+ensis\b")


def extract_inscriptions(signature: Any) -> list[str]:
    """
    The literal inscriptions in a CbDD ``signature`` field (for P1684).

    The field holds inscriptions, mottos and signatures, sometimes with a
    commentary. Quoted segments („…“, "…", ‚…‘, ›…‹, »…«) are taken as the
    inscriptions. An unquoted field is taken whole, minus a trailing
    parenthesis with lowercase text (a translation, a note such as
    "(ligiert)"), unless it contains commentary words; capital-letter mottos
    CbDD joins with " und " are split. Whitespace (also line breaks) is collapsed;
    texts without two letters or longer than MAX_INSCRIPTION are dropped.
    """
    text = re.sub(r"\s+", " ", str(signature or "")).strip()
    if not text:
        return []
    quoted = [next(g for g in m.groups() if g) for m in _QUOTED.finditer(text)]
    if quoted:
        candidates = quoted
    else:
        text = _TRAILING_NOTE.sub("", text)
        words = {m.group(1) for m in _COMMENTARY.finditer(text)}
        parts = text.split(" und ")
        if not words:
            candidates = [text]
        elif words == {"und"} and not any(c.islower() for c in "".join(parts)):
            # two capital-letter mottos joined by CbDD: "SERO SAPIES und …"
            candidates = parts
        else:
            candidates = []
    result = []
    for c in candidates:
        c = c.strip(" ,;")
        if (
            sum(ch.isalpha() for ch in c) >= 2
            and len(c) <= MAX_INSCRIPTION
            and c not in result
        ):
            result.append(c)
    return result


def aliases(alternative_names: Any, person: bool = False) -> list[str]:
    """
    German aliases from a CbDD ``alternativeNames`` list.

    Person names are put in natural order ("Given Surname") like the labels;
    names that cannot be converted safely (titles, territories) are left out.
    Other names are taken as they are, minus a trailing parenthesis
    ("(seit 1831)"); names with "?" are left out. ";" is replaced, as it
    separates values in the CSV.
    """
    if not isinstance(alternative_names, list):
        return []
    result = []
    for name in alternative_names:
        if "?" in str(name):
            continue  # an uncertain name or title is no alias
        name = _TRAILING_PARENTHESIS.sub("", str(name))  # "(seit 1831)"
        if _IDENTIFIER.fullmatch(str(name).strip()):
            continue  # a GND number or UUID entered as a name
        if person and (
            _EPITHET.search(name.partition(",")[2]) or not name[:1].isupper()
        ):
            continue  # "Günther, mit dem fetten Maule": no given name to move
        alias = natural_name(name) if person else term_text(name)
        alias = alias.replace(";", ",")
        if alias and alias not in result:
            result.append(alias)
    return result
