"""
live_terms.py

Last check before a batch proposes labels or descriptions: which of them does
the item already have *now*, according to the Wikidata API?

A label or description command in QuickStatements replaces the text that is
there, so a term is only proposed where the item has none. The SPARQL results
in sources/ can be hours old, and query-next.wikidata.org is load-balanced over
backends that are not always in sync (one may lack terms another has), so
every proposed term is checked against wbgetentities before it is written.
"""

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable

from src.update_queries import USER_AGENT

WD_API = "https://www.wikidata.org/w/api.php"
BATCH_SIZE = 50  # wbgetentities' limit for ids per request

# {qid: {"labels": {lang, ...}, "descriptions": {lang, ...}}}
Terms = dict[str, dict[str, set[str]]]
Lookup = Callable[[list[str]], Terms]


def fetch_terms(qids: list[str]) -> Terms:
    """
    The languages each item has a label / description in, from the live API.

    Missing items and redirects are left out of the result, so their terms
    count as unknown. Raises urllib.error.URLError (or ValueError) on failure.
    """
    terms: Terms = {}
    for start in range(0, len(qids), BATCH_SIZE):
        ids = qids[start : start + BATCH_SIZE]
        url = (
            WD_API
            + "?"
            + urllib.parse.urlencode(
                {
                    "action": "wbgetentities",
                    "ids": "|".join(ids),
                    "props": "labels|descriptions",
                    "format": "json",
                }
            )
        )
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as response:
            data = json.load(response)
        if "error" in data:
            raise ValueError(f"wbgetentities: {data['error']}")
        for qid, entity in data.get("entities", {}).items():
            # a redirect comes back under its target's id: not the item asked for
            if "missing" in entity or entity.get("id") != qid or qid not in ids:
                continue
            terms[qid] = {
                "labels": set(entity.get("labels", {})),
                "descriptions": set(entity.get("descriptions", {})),
            }
    return terms


def term_kind(pid: str) -> tuple[str, str] | None:
    """("labels" | "descriptions", language) for a term pseudo-property."""
    if pid[:1] == "L" and pid[1:].isalpha():
        return "labels", pid[1:]
    if pid[:1] == "D" and pid[1:].isalpha():
        return "descriptions", pid[1:]
    return None


def drop_existing_terms(
    missing: dict[str, dict[str, list]],
    lookup: Lookup = fetch_terms,
    overwrite_descriptions: bool = False,
    term_pids: Iterable[str] = (),
) -> tuple[dict[str, dict[str, list]], int]:
    """
    Remove proposed labels (and, unless ``overwrite_descriptions``,
    descriptions) the item already has according to ``lookup``.

    A label is also dropped when the item has a "mul" label. Terms of items the
    lookup doesn't return (deleted, redirected) are dropped, and if the lookup
    fails all term proposals are dropped: a term is only written when it is
    known not to replace anything. Returns (missing, number dropped).
    """
    term_pids = set(term_pids)

    def checked(pid: str) -> tuple[str, str] | None:
        """The term a pid stands for, if it must be checked live."""
        kind = term_kind(pid) if pid in term_pids else None
        if kind and kind[0] == "descriptions" and overwrite_descriptions:
            return None
        return kind

    qids = sorted(qid for qid, props in missing.items() if any(map(checked, props)))
    if not qids:
        return missing, 0
    try:
        live: Terms | None = lookup(qids)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        print(f"    !! live term check failed ({e}); no labels/descriptions proposed")
        live = None

    dropped = 0
    result: dict[str, dict[str, list]] = {}
    for qid, props in missing.items():
        kept: dict[str, list] = {}
        for pid, vals in props.items():
            kind = checked(pid)
            if kind is None:
                kept[pid] = vals
                continue
            item = None if live is None else live.get(qid)
            field, lang = kind
            present = (
                item is None
                or lang in item[field]
                or (field == "labels" and "mul" in item[field])
            )
            if present:
                dropped += len(vals)
            else:
                kept[pid] = vals
        if kept:
            result[qid] = kept
    return result, dropped
