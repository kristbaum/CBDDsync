"""
cbdd_lab.py

Corpus-wide text evidence for CbDD entities from the Deckenmalerei-Lab wiki
(https://badwcbd-lab.srv.mwn.de), which holds the full CbDD articles (and the
printed CBD volumes for Oberbayern) as MediaWiki pages with CirrusSearch.

cbdd_context.py only sees the texts that CbDD links to the entity's own works,
and only one short snippet per text. Many "no text" people are nevertheless
named elsewhere in the corpus, with life dates, offices, family or the house
they built ("Heinrich von der Asseburg, Domherr zu Halberstadt, ließ 1605 …").
This script searches the whole wiki for each name and prints every passage
that mentions it, wide enough to read who is meant.

    uv run python agentic-reconcile/scripts/cbdd_lab.py <UUID> [<UUID> …]
    uv run python agentic-reconcile/scripts/cbdd_lab.py --csv missing/missing_people.csv
    uv run python agentic-reconcile/scripts/cbdd_lab.py --query '"Hans Abel"'

Pages are cached in ~/.cache/cbdd-lab (a week). Output: Markdown, one section
per entity: the search terms, then per page the passages (±WINDOW characters),
pages of the entity's own works first.
"""

import argparse
import csv
import hashlib
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cbdd_context import host_building, load

API = "https://badwcbd-lab.srv.mwn.de/api.php"
WIKI = "https://badwcbd-lab.srv.mwn.de/index.php/"
UA = "CBDDsync-agentic-reconcile/1.0 (https://github.com/kristbaum/CBDDsync)"
CACHE = Path.home() / ".cache" / "cbdd-lab"
TTL = 7 * 86400
WINDOW = 350
MAX_PAGES = 8
MAX_PASSAGES = 4

# Words in CbDD person names that are titles, not names.
TITLES = {
    "graf",
    "gräfin",
    "fürst",
    "fürstin",
    "herzog",
    "herzogin",
    "kurfürst",
    "kurfürstin",
    "markgraf",
    "markgräfin",
    "prinz",
    "prinzessin",
    "könig",
    "königin",
    "freiherr",
    "freiin",
    "ritter",
    "truchseß",
    "fürstbischof",
    "fürstabt",
    "fürstäbtissin",
    "landgraf",
    "landgräfin",
    "pfarrer",
    "sohn",
    "familie",
    "von",
    "zu",
    "der",
    "die",
    "den",
    "geb.",
    "verh.",
}


def api(params: dict) -> dict:
    params = {**params, "format": "json", "formatversion": "2"}
    url = API + "?" + urllib.parse.urlencode(params)
    key = hashlib.sha1(url.encode()).hexdigest()
    f = CACHE / f"{key}.json"
    if f.exists() and time.time() - f.stat().st_mtime < TTL:
        return json.loads(f.read_text(encoding="utf-8"))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            break
        except OSError:
            time.sleep(2 * (attempt + 1))
    else:
        raise SystemExit(f"Deckenmalerei-Lab not reachable: {url}")
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    time.sleep(0.3)
    return data


def search(query: str, limit: int = 20) -> list[dict]:
    d = api(
        {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": limit,
            "srprop": "snippet",
        }
    )
    return d.get("query", {}).get("search", [])


def plain(title: str) -> str:
    """The page's wikitext as plain text (templates, links and refs reduced)."""
    d = api({"action": "parse", "page": title, "prop": "wikitext"})
    t = d.get("parse", {}).get("wikitext", "")
    t = re.sub(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", " ", t, flags=re.DOTALL)
    t = re.sub(
        r"\{\{(?:Strukturdaten|ExternesBild|BildMeta|BildQuelle)[^{}]*\}\}", " ", t
    )
    t = re.sub(r"\[\[(?:File|Datei|Bild):[^\]]*\]\]", " ", t)
    t = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"'{2,}|<[^>]+>", "", t)
    return re.sub(r"\s+", " ", html.unescape(t))


def name_parts(appellation: str) -> tuple[list[str], list[str]]:
    """(surnames/houses, given names) of a CbDD name.

    CbDD writes people as 'Surname, Given' and nobles as 'Given, House, Title'
    ('Henriette Amalie, Reuß zu Obergreiz, Gräfin').
    """
    parts = [p.strip() for p in re.sub(r"\([^)]*\)", "", appellation).split(",")]
    parts = [p for p in parts if p and p.lower() not in TITLES]

    def words(part: str) -> list[str]:
        return [
            w
            for w in re.split(r"[\s\-]+", part)
            if len(w) > 2 and w.lower() not in TITLES and "." not in w[:-1]
        ]

    if len(appellation.split(",")) >= 3 and len(parts) >= 2:
        # 'Given, House, Title' (noble): the house is the searchable name.
        return words(parts[1]), words(parts[0])
    surname = words(parts[0]) if parts else []
    given = words(parts[1]) if len(parts) > 1 else []
    return surname, given


def passages(text: str, keys: list[str], given: list[str]) -> list[str]:
    out, last = [], -WINDOW
    pat = re.compile("|".join(re.escape(k) for k in keys))
    for m in pat.finditer(text):
        if m.start() < last + WINDOW:
            continue
        a, b = max(0, m.start() - WINDOW), m.end() + WINDOW
        chunk = text[a:b]
        out.append(("…" if a else "") + chunk + "…")
        last = m.start()
    # With given names, only passages naming one of them: a surname alone
    # is the family ("Besitz der Familie von der Asseburg"), not the person.
    if given:
        out = [c for c in out if any(g in c for g in given)]
    return out[:MAX_PASSAGES]


# Register pages of the printed CBD: page references only, no content.
SKIP_TITLE = re.compile(
    r"^(Personenregister|Ortsregister|Ikonographisches Register|Embleme-Register"
    r"|Malerliste|Zur Benutzung)"
)


def lab_title(entity_id: str) -> str | None:
    """The lab page carrying {{Strukturdaten|entity_id=<id>}} for a CbDD record."""
    # A plain phrase search misses most UUIDs (the tokenizer splits them).
    hits = search(f'insource:"{entity_id}"', limit=3)
    return hits[0]["title"] if hits else None


def entity_report(appellation: str, alt: list[str], works: list[str]) -> list[str]:
    surnames, given = name_parts(appellation)
    for a in alt:
        s, g = name_parts(a)
        surnames += [x for x in s if x not in surnames]
        given += [x for x in g if x not in given]
    if not surnames:
        return ["(no searchable name)"]
    queries = []
    if given:
        queries.append(f'"{given[0]} {surnames[0]}"')
        queries.append(f"{surnames[0]} {given[0]}")
    queries.append(f'"{surnames[0]}"')
    titles: list[str] = [w for w in works]
    seen_q = []
    for q in queries:
        hits = search(q)
        seen_q.append(f"`{q}` ({len(hits)})")
        for h in hits:
            if h["title"] not in titles and not SKIP_TITLE.match(h["title"]):
                titles.append(h["title"])
        if len(titles) >= MAX_PAGES:
            break
    out = [f"Searched: {', '.join(seen_q)}; keys {surnames} / given {given}", ""]
    n = 0
    skipped: list[str] = []
    for t in titles[:MAX_PAGES]:
        try:
            body = plain(t)
        except SystemExit:
            continue
        ps = passages(body, surnames, given)
        if not ps:
            skipped.append(t)
            continue
        n += 1
        mark = " (own work)" if t in works else ""
        out.append(f"**[{t}]({WIKI}{urllib.parse.quote(t.replace(' ', '_'))})**{mark}")
        out += [f"> {p}" for p in ps]
        out.append("")
    if skipped:
        out.append(f"Surname only (no given name nearby): {'; '.join(skipped)}")
    if not n:
        out.append("No passage naming the person in the Deckenmalerei-Lab.")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--csv")
    ap.add_argument("--query", help="a raw CirrusSearch query; print passages")
    a = ap.parse_args()
    if a.query:
        for h in search(a.query):
            print(f"- {h['title']}: {re.sub('<[^>]+>', '', h['snippet'])}")
        return
    ids = list(a.ids)
    if a.csv:
        with open(a.csv, newline="", encoding="utf-8") as f:
            ids += [r["ID"] for r in csv.DictReader(f)]
    entities, _outgoing, incoming, parent, _qids = load()
    for eid in ids:
        e = entities.get(eid)
        if not e:
            print(f"## {eid}\n\nnot in entities.json\n")
            continue
        # The lab pages of the entity's own works, found by the work's or its
        # building's CbDD ID (lab titles drop dots: "sog Falkenhof").
        works: list[str] = []
        for r in incoming.get(eid, []):
            building = host_building(r["ID"], entities, parent) or {}
            for wid in (r["ID"], building.get("ID")):
                title = wid and lab_title(wid)
                if title:
                    if title not in works:
                        works.append(title)
                    break
        print(f"## {e.get('appellation')}\n\n{eid}\n")
        print(
            "\n".join(
                entity_report(
                    e.get("appellation", ""), e.get("alternativeNames", []), works
                )
            )
        )
        print()


if __name__ == "__main__":
    main()
