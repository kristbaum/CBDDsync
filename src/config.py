# sType -> output suffix
CATEGORIES = {
    "ACTOR_PERSON": "people",
    "OBJECT_BUILDING": "buildings",
    "OBJECT_PAINTING": "paintings",
    "OBJECT_ROOM": "rooms",
    "OBJECT_ROOM_SEQUENCE": "room_sequences",
}

# Columns to export per sType (order matters for CSV header)
COLUMNS_MISSING = {
    "ACTOR_PERSON": ["url", "appellation", "gender", "gnd", "ID"],
    "OBJECT_BUILDING": [
        "url",
        "appellation",
        "verbaleDating",
        "processedDating",
        "addressState",
        "addressLocality",
        "addressZip",
        "addressStreet",
        "wikishootme",
        "locationLng",
        "locationLat",
        "ID",
    ],
    "OBJECT_PAINTING": [
        "url",
        "appellation",
        "verbaleDating",
        "processedDating",
        "primaryIconography",
        "iconography",
        "productionMethods_wd",
        "productionMaterials_wd",
        "position",
        "normdata",
        "commissioner",
        "painter",
        "width",
        "length",
        "height",
        "diameter",
        "description_en",
        "description_de",
        "location",
        "condition",
        "ID",
    ],
    "OBJECT_ROOM": [
        "url",
        "appellation",
        "verbaleDating",
        "processedDating",
        "ID",
    ],
    "OBJECT_ROOM_SEQUENCE": [
        "url",
        "appellation",
        "verbaleDating",
        "processedDating",
        "ID",
    ],
}

COLUMNS_EXISTING = {
    "ACTOR_PERSON": [
        "url",
        "appellation",
        "gender",
        "gnd",
        "aliases_de",
        "wikidata_qid",
        "ID",
    ],
    "OBJECT_BUILDING": [
        "url",
        "appellation",
        "verbaleDating",
        "processedDating",
        "addressState",
        "addressLocality",
        "addressZip",
        "addressStreet",
        "wikishootme",
        "locationLng",
        "locationLat",
        "gnd",
        "bildindex",
        "commissioner",
        "architect",
        "builder",
        "landscapeArchitect",
        "donor",
        "aliases_de",
        "wikidata_qid",
        "ID",
    ],
    "OBJECT_PAINTING": [
        "url",
        "appellation",
        "verbaleDating",
        "processedDating",
        "primaryIconography",
        "iconography",
        "productionMethods_wd",
        "productionMaterials_wd",
        "position",
        "normdata",
        "commissioner",
        "painter",
        "width",
        "length",
        "height",
        "diameter",
        "description_en",
        "description_de",
        "location",
        "condition",
        "templateProvider",
        "designer",
        "plasterer",
        "sculptor",
        "referencePerson",
        "inscription",
        "aliases_de",
        "wikidata_qid",
        "ID",
    ],
    "OBJECT_ROOM": [
        "url",
        "appellation",
        "verbaleDating",
        "processedDating",
        "width",
        "length",
        "height",
        "diameter",
        "condition",
        "partOf",
        "wikidata_qid",
        "ID",
    ],
    "OBJECT_ROOM_SEQUENCE": [
        "url",
        "appellation",
        "verbaleDating",
        "processedDating",
        "condition",
        "partOf",
        "wikidata_qid",
        "ID",
    ],
}

# Columns filled from relations.json: {sType: {column: (relation sType, ...)}}.
# Each holds the Wikidata QIDs of the related entities (object -> person),
# semicolon-separated, for the related entities that are on Wikidata.
RELATION_COLUMNS = {
    "OBJECT_PAINTING": {
        "commissioner": ("COMMISSIONERS",),
        "painter": ("PAINTERS",),
        # "Vorlagengeber": author of the print, emblem book or drawing the
        # painting copies or adapts -> P1877 (after a work by), never P170
        "templateProvider": ("TEMPLATE_PROVIDERS",),
        "designer": ("DESIGNERS",),
        "plasterer": ("PLASTERERS",),
        "sculptor": ("SCULPTORS", "IMAGE_CARVERS"),
        "referencePerson": ("REFERENCE_PERSONS",),
    },
    "OBJECT_BUILDING": {
        "commissioner": ("COMMISSIONERS",),
        "architect": ("ARCHITECTS",),
        "builder": ("BUILDERS",),
        "landscapeArchitect": ("LANDSCAPE_ARCHITECTS",),
        "donor": ("DONORS",),
    },
    # Not mapped: painting ARTISTS (mixed: partly template cases, review
    # first), building CONSTRUCTION_MANAGERS (not necessarily the designer),
    # OWNERS / RESIDENTS (CbDD gives no dates; a bare historical owner on
    # Wikidata reads like the current one).
}

# Iconclass prefixes that decide whether a REFERENCE_PERSONS relation means
# the painting depicts the person (P180): a portrait does, a coat of arms
# alone does not (the person is then only the arms' bearer).
PORTRAIT_ICONCLASS = "61B"
COAT_OF_ARMS_ICONCLASS = "46A12"

# P3831 (object has role) qualifiers for statements whose property is shared
# by several CbDD roles: painting P170 creator, building P84 architect.
ROLE_PID = "P3831"
ROLE_DESIGNER = "Q5322166"  # designer
ROLE_PLASTERER = "Q15284879"  # plasterer (Stuckateur)
ROLE_SCULPTOR = "Q1281618"  # sculptor
ROLE_MASTER_BUILDER = "Q1340643"  # master builder (Baumeister)
ROLE_LANDSCAPE_ARCHITECT = "Q2815948"  # landscape architect

# Inscriptions (P1684) are in Latin, German, Italian, Hebrew, … and CbDD does
# not say which: language "und" (undetermined).
INSCRIPTION_LANGUAGE = "und"
# Separator between several inscriptions in one CSV cell
INSCRIPTION_SEPARATOR = " || "

PRODUCTION_METHOD_MAP = {
    # technique -> Wikidata Q id (P2079, fabrication method)
    "FRESCO_PAINTING_TECHNIQUE": "Q134194",  # fresco painting
    "OIL_PAINTING_TECHNIQUE": "Q174705",  # oil painting
    "FRESCO_SECCO_TECHNIQUE": "Q2263612",  # fresco-secco (Seccomalerei)
    "TEMPERA_PAINTING_TECHNIQUE": "Q28951616",  # tempera painting
    "STUCCOING": "Q124132001",  # stuccoing (Stuckieren)
    "GILDING_TECHNIQUE": "Q1334300",  # gilding
    # Not mapped (no Wikidata item for the technique, or it is ambiguous):
    #   MIXED_TECHNIQUE: Q17141444 is the egg tempera + oil Mischtechnik; in
    #     the CbDD it mostly means fresco/secco mixtures on plaster
    #   DISTEMPER_PAINTING_TECHNIQUE, CASEIN_PAINTING_TECHNIQUE: no technique
    #     items (the paints are mapped in PRODUCTION_MATERIAL_MAP)
    #   WHITEWASH_TECHNIQUE, STUCCO_LUSTRO_TECHNIQUE, COLORING_PROCESS
}

# Materials that form the painting support get P518 (applies to part) =
# painting support, as on most paintings in Wikidata (canvas, panel, paper);
# paints and plaster take no qualifier.
PAINTING_SUPPORT_QID = "Q861259"

PRODUCTION_MATERIAL_MAP = {
    # material -> Wikidata Q id (P186, made from material)
    "CANVAS": "Q12321255",  # canvas; was CANVAS_TEXTILE_MATERIAL before 2026_12
    "WOOD": "Q287",  # wood; was WOOD_PLANT_MATERIAL before 2026_12
    "PAPER_FIBER_PRODUCT": "Q11472",  # paper
    "HESSIAN": "Q911285",  # hessian (Sackleinen)
    "OIL_PAINT": "Q296955",  # oil paint; was OIL_PAINT_PAINT before 2026_12
    "TEMPERA_PAINT": "Q175166",  # tempera; was TEMPERA before 2026_12
    "DISTEMPER_PAINT": "Q1169888",  # distemper (Leimfarbe)
    "CASEIN_PAINT": "Q265559",  # casein paint
    "PLASTER_COMPOSITE_COATING": "Q572879",  # plasterwork (Putz)
    "INTONACO": "Q4927228",  # intonaco
    "ARRICCIO": "Q3623748",  # arriccio
    "STUCCO": "Q33526",  # stucco
    "STUCCO_MARBLE": "Q1415022",  # scagliola (Stuckmarmor)
    "GOLD_METAL": "Q897",  # gold
    "GOLD_LEAF": "Q929186",  # gold leaf
    "CLAY": "Q42302",  # clay
    # Not mapped: CHALK. It occurs almost only with fresco/secco, so it may be
    # lime (Q250423) rather than chalk (Q183670); check before mapping.
}

# Supports among the mapped materials (Wikidata Q ids)
PAINTING_SUPPORT_MATERIALS = {"Q12321255", "Q287", "Q11472", "Q911285"}

POSITION_MAP = {
    "ceiling": "Q1181933",
    "wall": "Q3305213",
    "equipment": "Q3305213",
}

CONDITION_MAP = {
    # condition -> Wikidata Q id
    "destroyed": "Q56556915",
    "damaged": "Q106379705",
    "translocated": "",  # translocation
    "paintedOver": "",  # overpainted
    "restored": "Q75505084",
    "missing": "Q62077203",
}

# Mapping from existing_paintings.csv column names to Wikidata property IDs
# Used for generating QuickStatements commands
PAINTING_COLUMN_TO_PID = {
    "processedDating": "P571",  # inception #
    "iconography": "P1257",  # depicted Iconclass #
    "productionMethods_wd": "P2079",  # fabrication method #
    "productionMaterials_wd": "P186",  # made from material #
    #    "position": "P518",  # Maybe include later, no good WD property equivalent
    # CbDD's "obj<digits>" is a Bildindex object number -> P2092, not P12754 (PID)
    "normdata": "P2092",  # Bildindex der Kunst und Architektur ID #
    "commissioner": "P88",  # commissioned by #
    "painter": "P170",  # creator #
    "width": "P2049",  # width #
    "length": "P2043",  # length #
    "height": "P2048",  # height
    "diameter": "P2386",  # diameter
    "description_en": "Den",  # description English
    "description_de": "Dde",  # description German
    "location": "P276",  # location #
    "condition": "P5816",  # state of conservation
    "titleLabel_de": "Lde",  # German label, only for items without one
    "templateProvider": "P1877",  # after a work by (CbDD "Vorlagengeber")
    # creators in other roles, each with a P3831 role (COLUMN_QUALIFIERS)
    "designer": "P170",
    "plasterer": "P170",
    "sculptor": "P170",
    "referencePerson": "P180",  # depicts; portraits only (see entity_check)
    "inscription": "P1684",  # inscription, cleaned (utils.extract_inscriptions)
    "aliases_de": "Ade",  # German aliases from alternativeNames
}

# Fixed qualifiers per column: a creator listed as designer is P170 with
# P3831 designer. A person who is also in an unqualified column of the same
# property (painter) gets no role qualifier.
PAINTING_COLUMN_QUALIFIERS = {
    "designer": [(ROLE_PID, ROLE_DESIGNER)],
    "plasterer": [(ROLE_PID, ROLE_PLASTERER)],
    "sculptor": [(ROLE_PID, ROLE_SCULPTOR)],
}

# Mapping from Wikidata query JSON keys to property IDs
# Used when parsing query_painting_statements.json
WD_QUERY_KEY_TO_PID = {
    "itemDescription_en": "Den",
    "itemDescription_de": "Dde",
    "inception": "P571",
    "iconclass": "P1257",
    "method": "P2079",
    "material": "P186",
    "painter": "P170",
    "commissioner": "P88",
    "width": "P2049",
    "length": "P2043",
    "height": "P2048",
    "diameter": "P2386",
    "location": "P276",
    "condition": "P5816",
    "bildindex": "P2092",
    "itemLabel_de": "Lde",
    "itemLabel_mul": "Lmul",  # a "mul" label counts as a label in every language
    "itemAltLabel_de": "Ade",
    "afterWorkBy": "P1877",
    "depicts": "P180",
    "inscription": "P1684",
    # P186 values whose statement already has P518 = painting support
    "supportMaterial": "P186#qualified",
}

# Value maps used when building statements from the existing_*.csv files.
# Keyed by {pid: {raw_csv_value: wikidata_value}}; raw values with no mapping
# are skipped rather than emitted verbatim.
GENDER_MAP = {
    "MALE": "Q6581097",  # male
    "FEMALE": "Q6581072",  # female
}

# Reference attached to every statement in the generated .qs batches:
#   S248 (stated in) CbDD + S10626 (deckenmalerei.eu ID) of the source entity.
CBDD_SOURCE_QID = "Q107174967"  # Corpus of Baroque Ceiling Painting in Germany
CBDD_ID_PID = "P10626"  # deckenmalerei.eu ID

# A CbDD coordinate within this many metres of an existing P625 value on the
# item counts as already present, so no new coordinate statement is proposed.
COORDINATE_TOLERANCE_M = 100

# Rooms and room sequences share one query (src.update_queries)
ROOM_QUERY_KEY_TO_PID = {
    "inception": "P571",
    "width": "P2049",
    "length": "P2043",
    "height": "P2048",
    "diameter": "P2386",
    "condition": "P5816",
    "partOf": "P361",
}

# Per-entity-type configuration for statement_check.py.
#
# The comparison logic in statement_check.py is generic; everything specific to
# an entity type lives here. Each entry provides:
#   existing_csv         entities already linked to Wikidata (input)
#   wd_query_json        cached SPARQL result of statements already in Wikidata
#   output_csv           QuickStatements CSV of statements missing from Wikidata
#                        (a V1 .qs batch is written alongside, same name)
#   column_to_pid        {existing_csv column: Wikidata property ID}; derived
#                        columns (src.utils.with_derived_columns) work too
#   wd_query_key_to_pid  {SPARQL result key:   Wikidata property ID}
#   value_maps           optional {pid: {raw_value: wikidata_value}}
#   coordinate           optional P625 helper combining two lat/lng columns:
#                        {"pid": ..., "lat": <column>, "lng": <column>}
#   only_if_absent       optional [pid, ...] — propose a value only when the
#                        item has no statement of that property at all, and
#                        only when the CbDD gives exactly one value
#   postal_code_in       optional {postal code pid: address pid} — skip a
#                        postal code when the item's existing addresses name
#                        other postal codes but not this one
#   qualifiers           optional {pid: {qualifier pid: <column>}} — qualifiers
#                        taken from the same row and attached to every
#                        statement of that pid (rows with an empty column get
#                        no qualifier)
#   column_qualifiers    optional {column: [(qualifier pid, value), ...]} —
#                        fixed qualifiers for the statements a column yields
#                        (several columns can share a pid, each with its own
#                        role); skipped for a value that an unqualified column
#                        of the same pid gives in the same row
#   separators           optional {column: separator} for multi-valued cells
#                        whose values may contain ";" (default ";")
#   unique_values        optional [pid, ...] — identifiers: drop a value the
#                        CbDD gives for more than one item (two records with
#                        one GND / Bildindex number are a CbDD error)
#   value_qualifiers     optional {pid: {value: [(qualifier pid, value), ...]}}
#                        — fixed qualifiers for statements with that value
#                        (e.g. P186 canvas -> P518 painting support). If
#                        wd_query_key_to_pid maps a key to "<pid>#qualified"
#                        (the values whose statement already carries them),
#                        a statement without them counts as missing, and its
#                        line adds them (QuickStatements merges into it).
#
# Aliases (Ade, …) are added (QuickStatements appends them), unless the item
# already has the text as a label or alias in that language or "mul".
# Labels (Lde, …) are only proposed for items without a label in that language
# or "mul", and only when the CbDD gives a single one; descriptions (Dde, …)
# only for items without one unless --overwrite-descriptions. Both are checked
# against the live Wikidata API before they are written (src/live_terms.py).
STATEMENT_CHECKS = {
    "people": {
        "existing_csv": "existing/existing_people.csv",
        "wd_query_json": "sources/query_people_statements.json",
        "output_csv": "missing/missing_people_statements.csv",
        "column_to_pid": {
            "gender": "P21",  # sex or gender
            # "Given Surname", only for plain "Surname, Given" names
            "personLabel_de": "Lde",  # German label, only for items without one
            "gnd": "P227",  # GND ID
            "aliases_de": "Ade",  # alternativeNames, in natural order
        },
        "value_maps": {"P21": GENDER_MAP},
        # one GND per person; a different GND on the item is left for review
        "only_if_absent": ["P227"],
        "unique_values": ["P227"],
        "wd_query_key_to_pid": {
            "gender": "P21",
            "itemLabel_de": "Lde",
            "itemLabel_mul": "Lmul",
            "itemAltLabel_de": "Ade",
            "gnd": "P227",
        },
    },
    "buildings": {
        "existing_csv": "existing/existing_buildings.csv",
        "wd_query_json": "sources/query_building_statements.json",
        "output_csv": "missing/missing_building_statements.csv",
        "column_to_pid": {
            "processedDating": "P571",  # inception
            # "Street N, PLZ Ort", derived by src.utils.with_derived_columns
            "fullAddress": "P6375",  # street address
            "addressZip": "P281",  # postal code, its own statement
            # GND / Bildindex: CbDD sometimes gives the parish's, the town's or
            # a neighbour's number, so only for items without one
            "gnd": "P227",  # GND ID
            "bildindex": "P2092",  # Bildindex der Kunst und Architektur ID
            "commissioner": "P88",  # commissioned by
            "architect": "P84",  # architect
            "builder": "P84",  # architect, P3831 master builder
            "landscapeArchitect": "P84",  # architect, P3831 landscape architect
            "donor": "P1028",  # donated by
            "aliases_de": "Ade",  # alternativeNames
        },
        "column_qualifiers": {
            "builder": [(ROLE_PID, ROLE_MASTER_BUILDER)],
            "landscapeArchitect": [(ROLE_PID, ROLE_LANDSCAPE_ARCHITECT)],
        },
        # An item has one address: propose these only when it has none at all
        # (any rank), so a differently written address is never duplicated.
        "only_if_absent": ["P6375", "P281", "P227", "P2092"],
        "unique_values": ["P227", "P2092"],
        # Skip a postal code that contradicts one written in the item's address
        # (usually a sign the deckenmalerei.eu ID sits on the wrong item).
        "postal_code_in": {"P281": "P6375"},
        "coordinate": {"pid": "P625", "lat": "locationLat", "lng": "locationLng"},
        "wd_query_key_to_pid": {
            "inception": "P571",
            "streetAddress": "P6375",
            "postalCode": "P281",
            "coordinate": "P625",
            "gnd": "P227",
            "bildindex": "P2092",
            "commissioner": "P88",
            "architect": "P84",
            "donor": "P1028",
            "itemLabel_de": "Lde",
            "itemLabel_mul": "Lmul",
            "itemAltLabel_de": "Ade",
        },
    },
    "paintings": {
        "existing_csv": "existing/existing_paintings.csv",
        "wd_query_json": "sources/query_painting_statements.json",
        "output_csv": "missing/missing_painting_statements.csv",
        "column_to_pid": PAINTING_COLUMN_TO_PID,
        "wd_query_key_to_pid": WD_QUERY_KEY_TO_PID,
        "column_qualifiers": PAINTING_COLUMN_QUALIFIERS,
        # inscriptions may contain ";" (utils.extract_inscriptions joins them)
        "separators": {"inscription": INSCRIPTION_SEPARATOR},
        "value_qualifiers": {
            "P186": {
                qid: [("P518", PAINTING_SUPPORT_QID)]
                for qid in sorted(PAINTING_SUPPORT_MATERIALS)
            }
        },
    },
    "rooms": {
        "existing_csv": "existing/existing_rooms.csv",
        "wd_query_json": "sources/query_room_statements.json",
        "output_csv": "missing/missing_room_statements.csv",
        "column_to_pid": {
            "processedDating": "P571",  # inception
            "width": "P2049",
            "length": "P2043",
            "height": "P2048",
            "diameter": "P2386",
            "condition": "P5816",  # state of conservation
            "partOf": "P361",  # part of: the host building
        },
        "wd_query_key_to_pid": ROOM_QUERY_KEY_TO_PID,
    },
    "room_sequences": {
        "existing_csv": "existing/existing_room_sequences.csv",
        "wd_query_json": "sources/query_room_sequence_statements.json",
        "output_csv": "missing/missing_room_sequence_statements.csv",
        "column_to_pid": {
            "processedDating": "P571",  # inception
            "condition": "P5816",  # state of conservation
            "partOf": "P361",  # part of: the host building
        },
        "wd_query_key_to_pid": ROOM_QUERY_KEY_TO_PID,
    },
}
