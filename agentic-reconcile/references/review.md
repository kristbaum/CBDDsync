# Reviewing CbDD entities

What CbDD records look like next to their Wikidata items, for step 3 of
[SKILL.md](../SKILL.md). How to search, verify and decide in general is
wikibase-ingest's (`reference/reconciliation.md`, including "When the
generators leave an entity open: deeper review"; generic authority lookups
through the normdata-search skill). This file adds the CbDD evidence and
the patterns earlier runs found.

## People

| Check | Wikidata | CbDD evidence | Rule |
|---|---|---|---|
| Lifetime vs. works | `P569`, `P570`, `P1317`, `P2031`/`P2032` | dating of works in roles where the person must be alive | Born ≥ ~12 years before the first work (≈20 for architects/master builders), died ≤ ~2 years before the last. `cbdd_hints` applies this per role: a work fits if any year of its dating fits, because CbDD datings list a building's whole history ("1385-1835/42, 1944/45"). A ✗ on a GND match is therefore usually a dating artefact (restorers, later residents, paintings bought for a collection), rarely a wrong identity. |
| Exempt roles | | `TEMPLATE_PROVIDERS`, `REFERENCE_PERSONS`, `DONORS` | Templates are often engravings decades older; depicted persons can be long dead. The person only has to have lived *before* the work. |
| Commissioners | | `COMMISSIONERS` | Nobles, abbots, abbesses, prince-bishops; they may have commissioned as minors or died before completion. More slack, but the office must fit the place and time (a prince-abbess of Buchau, an abbot of the monastery the work is in). |
| Occupation | `P106` | the role | painter/fresco painter ↔ `PAINTERS`; stuccoist ↔ `PLASTERERS`; architect, master builder ↔ `ARCHITECTS`/`BUILDERS`; sculptor ↔ `SCULPTORS`. Missing is no contradiction; incompatible is. |
| Place | `P19`, `P20`, `P937`, `P27` | places of work | Same region, or a known itinerant artist. A painter who never left Italy, working only in Bavaria per CbDD, is suspicious. |
| Text facts | descriptions, sitelinks | CbDD text passages in the dossier | Life dates, family, offices must agree ("Joseph Anton Reiser (1757–1805)", "einer Gammertinger Malerfamilie", "Bauinspektor"). |
| Already linked | `P10626` | | A candidate with a **different** P10626 that is still in `link_values.txt` is hidden: report it as a possible CbDD duplicate. One no longer in the dump is stale (neutral evidence; preflight deprecates it). |

Searching by hand: CbDD writes "Surname, Given names"; search the natural
order too. In the GND (lobid), variant names bridge spellings (CbDD
"Mermos" = Wikidata "Mermoos"), and the GND biography often states the
office ("40. Abt von Kaisheim"); a GND found this way leads to the item via
`P227`. Genealogy items (P1819, P2600) often carry dates only in the
description and full given names in the aliases; family links
(P22/P25/P40) can confirm what the CbDD text says. Co-workers and buildings
with QIDs (in the dossier) are strong hints: a candidate that is `P170`
creator of a painting in the same building.

What the deeper review looks like with CbDD (2026-11 run, `people_2026-11-26`):

- **Relatives in the text.** "Gräfin Henriette Amalie als Vormund für ihren
  Sohn Heinrich II." → the son's item has P25 → match. Co-commissioners of
  one building are often mother and son, husband and wife: Maria Ernestine
  (Wolfegg 1691–1700) is P25 of the matched Ferdinand Ludwig.
- **Spouse windows.** Sibylla Elisabeth, Kurfürstin, commissioner at
  Hoflößnitz 1650–57 with Johann Georg I: his P26 qualifiers show
  Magdalena Sibylle (1607–1656), not Sibylla Elisabeth (1604–1606) → a CbDD
  correction, not a match.
- **Office tenures.** "Bischof Johann von Gemmingen (1591–1598)" proves the
  record duplicates "Johann Otto, Augsburg, Bischof".
- **Stale IDs.** "Already carries another CbDD ID" — check
  `link_values.txt`: Lamberg's and Ferdinand Ludwig's items carried IDs no
  longer in the dump. `verify` and `preflight` handle this with the
  adapter's `link_values`. The whole list of stale IDs:
  `to_match/stale_ids_2026-11-26/report.md`.
- **Printed CBD for Munich craftsmen.** Court painters of the Residenz
  (Vogl, Reitter, Gayler) have master years and death dates in CBD Bd. 3/II;
  new items get them as quoted claims citing the volume (P248 Q118117237 +
  P304 pages), checked by `verify` against the lab text saved in the run's
  `texts/`.
- **Families** ("Nagel zu Itlingen, Freiherr von (Familie)"): a family item
  at most (P10626 has no subject type constraint), never a human item —
  `cbdd_ingest.py --create` writes P31 human for every person record, so
  decide families `=reconcile` before `finish.py`.

## Buildings

| Check | Wikidata | CbDD evidence | Rule |
|---|---|---|---|
| Location | `P625` | coordinates | Within ~300 m (large complexes more). |
| Locality | `P131`, `P281`, `P6375` | `addressLocality`, `addressZip`, `addressStreet` | Must agree. |
| Scope | `P31`, `P361`/`P527` | name, functions, "Part of", parts | Same *scope*: "Kloster X, Bibliothek" is not the item for the whole monastery, and a church is not its monastery. CbDD part + Wikidata whole only = **no match**. |
| Identity over time | `P571`, `P576`, `P5816` | dating, condition | A destroyed and rebuilt building may have separate items; match the one CbDD describes (the baroque interiors). |
| Identifiers | `P227`, `P2092`, `P4244` | normdata | Any matching identifier is strong evidence, but check the GND's lobid name in the hint first. |

Patterns seen in practice (565-building run, 2026-10):

- **Churches** are the easy majority: a church item within ~10 m whose patron
  matches is high. Patron variants are the same patron: Laurentius = Lorenz,
  Johannes Baptist = Johannes der Täufer = Johann, Nikolai = Nikolaus,
  Inventio Crucis / Kreuzauffindung = Heilig Kreuz, Margareta = Margaretha =
  Margareth, Kastulus = Castulus, St. Pölten = St. Hippolyt. CbDD alternative
  names often carry the Wikidata label ("Ramsachkircherl", "Maria im Tal"). A
  different patron at the same spot is a contradiction.
- **Town houses** match by address (✓ address from `cbdd_hints`); compare
  street *and* number exactly, and check the item is the house, not its
  complex or a museum in it. The neighbours of a house usually have
  items, the house itself often not (Lübeck, Lüneburg: many CbDD houses have no
  item yet → no match). Monument items labelled with the bare address
  ("Mengstraße 19", P131 Lübecker Altstadt, P1435) often have **no P625**:
  only the label generator finds them. Label = CbDD street and number + same
  town (P131) + P31 building + no other P10626 is high (2026-11: 8 of 50
  October leftovers were such items). Check `P131`: "Markt 9" exists in
  dozens of towns.
- **Bavarian monument items come in layers**: the monument item (name or
  "Baudenkmal D-…", address in `P6375`) and numbered components ("Pfarrhof
  Kirchplatz 8 … (D-1-81-122-26#1)") with `P361` → the monument. Match the
  monument (`cbdd_hints` hides components and adds the monument). Bodendenkmal
  items are never the building but sit on the same spot: a church 85 m from the
  CbDD point whose Bodendenkmal is also 85 m away means the point is offset.
- **Monasteries**: for the whole complex ("ehem. Augustiner-Chorherrenstift",
  alt. name "Kloster X") the monastery item with the dewiki article is the
  match, not the Germania Sacra item next to it ("Kloster in Deutschland", P31
  Kloster + religiöse Gemeinschaft, QIDs around Q2897…–Q2898…, the
  institution). A single wing, library, church or chapel needs its own item.
- **Institution vs. building**: museums, courts, libraries, schools often
  have only an institution item. High only if it is also typed as the building
  (Fachwerkhaus, Bauwerk, Gebäude) or names it ("Schwedenspeicher-Museum");
  otherwise medium.
- **CbDD rooms disguised as buildings** ("Fembohaus, Tanzsaal", "Pellerhaus,
  Schönes Zimmer, heute im Stadtmuseum"): the house item is a scope mismatch →
  medium.
- **One Wikidata item, two CbDD entries** (double church upper/lower church;
  provostry palace + church in one item): neither is matched; both medium
  (preflight refuses one QID for two entities).
- **CbDD normdata is not always the building's**: the GND can be the parish
  ("Pfarrei St. Georg"), the collection (Gemäldegalerie Düsseldorf), the town
  (Schorndorf), a namesake church elsewhere, or another building of the
  complex (Sanssouci for the Lordmarschallhaus). Compare the lobid name in the
  hint before trusting an identifier match, or a hidden "other GND".
- **CbDD coordinates are sometimes far off** (Weilheim St. Pölten points at
  the parish office). If no candidate fits, search by name before "no match".

## Decide

The generic bar (`reference/reconciliation.md`: two independent pieces of
verified evidence, never a name alone) applies, read for CbDD as:

- **high**: a matching GND (or Bildindex) whose lobid name fits, with no
  contradiction, **or** at least two independent agreeing hints (name +
  lifetime fits the works + occupation; coordinates + name + locality) with
  no contradiction and no second candidate that fits as well.
- **medium**: plausible but thin (name and period fit, nothing else
  confirms), or two candidates not separable.
- **no match**: no candidate, or all contradicted.

One real contradiction (wrong lifetime outside the dating artefacts above,
wrong gender, a different P10626 still in the dump, wrong scope) rules a
candidate out, however good the name. Every reason must come from the
dossier, the source JSON or a statement you looked up.

For lookups use the Wikidata MCP server or the public API with a
descriptive `User-Agent`; take QIDs for decisions from the live API.
SPARQL goes to `https://query-next.wikidata.org/sparql`, as everywhere in
this repository.
