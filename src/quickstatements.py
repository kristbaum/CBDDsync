"""
quickstatements.py

Rendering of QuickStatements 3.0 batches in the V1 (tab-separated) command format,
modelled on the qs module of wikibase-ingest, plus a checker for the lines written.

One statement command per line:

    [+|-]<entity>	<property>	<value>	[R+|R0|R-]	[<qualifier>	<value> ...]
        [<source>	<value> ... [!<source>	<value> ...]]

- <entity> is a QID, or LAST after a CREATE line.
- A "+" prefix forces a new statement even if one with the same value exists;
  a "-" prefix removes the matching statement (used for correcting errors).
- Without a prefix, QuickStatements merges into an existing statement with the
  same property and value, adding rank, qualifiers and references — so
  re-running a batch of plain lines is harmless, and a plain line can add a
  missing qualifier to a statement that is already there.
- Reference properties are written with an "S" instead of a "P" prefix; "!S"
  starts a further reference block on the same statement.
- Terms: ``Q1	Lde	"…"`` (label), ``Dde`` (description), ``Ade`` (alias),
  ``Sdewiki`` (sitelink). A label or description command *replaces* the text
  that is there: callers must only emit one where the item has none.

QuickStatements 3 also has edit commands (see the functions below): -STATEMENT,
SWITCH_VALUE, SWITCH_PROPERTY(_AND_VALUE), REMOVE_QUAL, REMOVE_REF(_BLOCK), MERGE.

Values must already be formatted for QuickStatements (Q-ids bare, strings
quoted via qs_string, dates as +YYYY-MM-DDT00:00:00Z/<precision>, ...).
"""

import re
from collections.abc import Iterable

Pair = tuple[str, str]

RANK_CODES = {"preferred": "R+", "normal": "R0", "deprecated": "R-"}


def qs_string(text: str) -> str:
    """
    Quote a string value for a V1 command.

    V1 has no escape syntax, so whitespace runs (tabs, newlines) are collapsed
    to single spaces and embedded double quotes are replaced by single quotes.
    """
    text = re.sub(r"\s+", " ", text).strip().replace('"', "'")
    return f'"{text}"'


def _source(prop: str) -> str:
    return "S" + prop.removeprefix("P").removeprefix("S")


def qs_line(
    entity: str,
    prop: str,
    value: str,
    qualifiers: Iterable[Pair] = (),
    references: Iterable[Pair] = (),
    prefix: str = "",
    rank: str = "",
    more_references: Iterable[Iterable[Pair]] = (),
) -> str:
    """
    Render one V1 command.

    ``prop`` is a property ID (P…) or a term command (Len, Dde, Ade, …).
    ``references`` is the first reference block, ``more_references`` further
    blocks (each starts with "!S"); both take property IDs (P…), written as S….
    ``prefix`` is "" (merge), "+" (force new statement) or "-" (remove).
    ``rank`` is "", "preferred", "normal" or "deprecated".
    """
    if prefix not in ("", "+", "-"):
        raise ValueError(f"invalid QuickStatements prefix: {prefix!r}")
    if rank and rank not in RANK_CODES:
        raise ValueError(f"invalid rank: {rank!r}")
    parts = [f"{prefix}{entity}", prop, value]
    if rank:
        parts.append(RANK_CODES[rank])
    for q_prop, q_val in qualifiers:
        parts += [q_prop, q_val]
    for s_prop, s_val in references:
        parts += [_source(s_prop), s_val]
    for block in more_references:
        for n, (s_prop, s_val) in enumerate(block):
            parts += [("!" if n == 0 else "") + _source(s_prop), s_val]
    return "\t".join(parts)


# --------------------------------------------------------------------------- #
# Edit commands (QuickStatements 3 extensions of V1)
# --------------------------------------------------------------------------- #


def qs_remove_statement(statement_id: str) -> str:
    """Remove one statement by its id (``Q1$…``)."""
    return f"-STATEMENT\t{statement_id}"


def qs_switch_value(entity: str, prop: str, old: str, new: str) -> str:
    """Change the value of a statement, keeping its qualifiers and references."""
    return f"SWITCH_VALUE\t{entity}\t{prop}\t{old}\t{new}"


def qs_switch_property(
    entity: str, prop: str, value: str, new_prop: str, new_value: str = ""
) -> str:
    """Move a statement to another property (and value, if ``new_value``)."""
    if new_value:
        return (
            f"SWITCH_PROPERTY_AND_VALUE\t{entity}\t{prop}\t{value}"
            f"\t{new_prop}\t{new_value}"
        )
    return f"SWITCH_PROPERTY\t{entity}\t{prop}\t{value}\t{new_prop}"


def qs_remove_qualifier(
    entity: str, prop: str, value: str, q_prop: str, q_value: str
) -> str:
    """Remove one qualifier from the statement with that value."""
    return f"REMOVE_QUAL\t{entity}\t{prop}\t{value}\t{q_prop}\t{q_value}"


def qs_remove_reference(
    entity: str, prop: str, value: str, s_prop: str, s_value: str, block: bool = False
) -> str:
    """Remove a reference snak (or, with ``block``, its whole reference block)."""
    command = "REMOVE_REF_BLOCK" if block else "REMOVE_REF"
    return f"{command}\t{entity}\t{prop}\t{value}\t{_source(s_prop)}\t{s_value}"


def qs_merge(entity: str, other: str) -> str:
    """Merge two items (QuickStatements merges into the older one)."""
    return f"MERGE\t{entity}\t{other}"


# --------------------------------------------------------------------------- #
# Checking and writing
# --------------------------------------------------------------------------- #

_ENTITY = r"(?:Q[1-9]\d*|LAST)"
_Q = r"Q[1-9]\d*"
_P = r"P[1-9]\d*"
_LANG = r"[a-z]{2,3}(?:-[a-z0-9]+)*"
_VALUE = (
    rf'(?:Q[1-9]\d*|LAST|"[^\t"]*"|{_LANG}:"[^\t"]*"'
    r"|[+-]?\d+(?:\.\d+)?(?:U[1-9]\d*)?|[+-]\d{1,16}-\d\d-\d\dT00:00:00Z/\d{1,2}"
    r"|@-?\d+(?:\.\d+)?/-?\d+(?:\.\d+)?|somevalue|novalue)"
)
_STATEMENT = re.compile(
    rf"^[+-]?{_ENTITY}\t{_P}\t{_VALUE}(?:\tR[-0+])?(?:\t!?[PS][1-9]\d*\t{_VALUE})*$"
)
_TERM = re.compile(
    rf'^(?:{_ENTITY}\t[LD]|-?{_ENTITY}\tA){_LANG}\t"[^\t"]+"$'
    rf'|^{_ENTITY}\t[LD]{_LANG}\t""$'
    rf'|^{_ENTITY}\tS[a-z][a-z0-9_]{{1,40}}\t"[^\t"]*"$'
)
_EDIT = re.compile(
    rf"^(?:-STATEMENT\t{_Q}\$[0-9A-Fa-f-]{{36}}"
    rf"|MERGE\t{_Q}\t{_Q}"
    rf"|SWITCH_VALUE\t{_Q}\t{_P}\t{_VALUE}\t{_VALUE}"
    rf"|SWITCH_PROPERTY\t{_Q}\t{_P}\t{_VALUE}\t{_P}"
    rf"|SWITCH_PROPERTY_AND_VALUE\t{_Q}\t{_P}\t{_VALUE}\t{_P}\t{_VALUE}"
    rf"|REMOVE_QUAL\t{_Q}\t{_P}\t{_VALUE}\t{_P}\t{_VALUE}"
    rf"|REMOVE_REF(?:_BLOCK)?\t{_Q}\t{_P}\t{_VALUE}\tS[1-9]\d*\t{_VALUE})$"
)


def check_qs_lines(lines: Iterable[str]) -> list[str]:
    """
    Problems with lines meant for upload: anything QuickStatements would reject
    or misread (malformed values, LAST outside a CREATE block, unknown commands).
    """
    problems = []
    in_block = False
    for n, line in enumerate(lines, 1):
        if line == "CREATE":
            in_block = True
            continue
        if line.startswith(("LAST\t", "+LAST\t", "-LAST\t")):
            if not in_block:
                problems.append(f"line {n}: LAST outside a CREATE block")
            if _TERM.match(line) or _STATEMENT.match(line):
                continue
        else:
            in_block = False
            if _STATEMENT.match(line) or _TERM.match(line) or _EDIT.match(line):
                continue
        problems.append(f"line {n}: not a valid QuickStatements V1 command: {line!r}")
    return problems


def write_qs_file(lines: Iterable[str], output_path: str) -> int:
    """
    Check V1 command lines and write them to a .qs file. Returns the number of
    commands. Raises ValueError (and writes nothing) if a line is invalid.
    """
    lines = list(lines)
    problems = check_qs_lines(lines)
    if problems:
        shown = "\n  ".join(problems[:10])
        more = f"\n  … and {len(problems) - 10} more" if len(problems) > 10 else ""
        raise ValueError(f"invalid QuickStatements in {output_path}:\n  {shown}{more}")
    with open(output_path, "w", encoding="utf-8") as f:
        f.writelines(line + "\n" for line in lines)
    return len(lines)
