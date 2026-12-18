"""Tests for the pure helper functions in src.utils."""

import pytest

from src.utils import (
    extract_bildindex,
    extract_gnd,
    full_address,
    join_list_field,
    map_and_join,
    map_position_to_wd,
    natural_name,
    process_verbal_dating,
    term_text,
    with_derived_columns,
)


class TestMapPositionToWd:
    def test_empty_position_defaults_to_painting(self):
        assert map_position_to_wd(None) == "Q3305213"
        assert map_position_to_wd({}) == "Q3305213"
        assert map_position_to_wd("") == "Q3305213"

    def test_dict_with_true_flag_maps_to_qid(self):
        assert map_position_to_wd({"ceiling": True, "wall": False}) == "Q1181933"

    def test_string_position_maps_to_qid(self):
        assert map_position_to_wd("wall") == "Q3305213"

    def test_position_lookup_is_case_insensitive(self):
        assert map_position_to_wd("  Ceiling  ") == "Q1181933"

    def test_list_position_maps_first_entry(self):
        assert map_position_to_wd(["equipment"]) == "Q3305213"


class TestJoinListField:
    def test_none_becomes_empty_string(self):
        assert join_list_field(None) == ""

    def test_list_is_semicolon_joined(self):
        assert join_list_field(["11H", "31A"]) == "11H;31A"

    def test_empty_list_is_empty_string(self):
        assert join_list_field([]) == ""

    def test_scalar_is_stringified(self):
        assert join_list_field(42) == "42"
        assert join_list_field("11H") == "11H"


MATERIAL_MAPPING = {
    "OIL_PAINT": "Q296955",
    "PLASTER_COMPOSITE_COATING": "Q572879",
}


class TestMapAndJoin:
    def test_falsy_input_is_empty_string(self):
        assert map_and_join(None, MATERIAL_MAPPING) == ""
        assert map_and_join([], MATERIAL_MAPPING) == ""

    def test_single_string_is_treated_as_one_item(self):
        assert map_and_join("OIL_PAINT", MATERIAL_MAPPING) == "Q296955"

    def test_list_is_mapped_and_joined(self):
        result = map_and_join(
            ["OIL_PAINT", "PLASTER_COMPOSITE_COATING"], MATERIAL_MAPPING
        )
        assert result == "Q296955;Q572879"

    def test_unmapped_values_are_dropped(self):
        assert map_and_join(["UNKNOWN_MATERIAL"], MATERIAL_MAPPING) == ""
        assert map_and_join(["UNKNOWN", "OIL_PAINT"], MATERIAL_MAPPING) == "Q296955"


class TestExtractGnd:
    def test_missing_or_non_dict_is_empty_string(self):
        assert extract_gnd(None) == ""
        assert extract_gnd("118504118") == ""

    def test_gnd_id_is_returned(self):
        assert extract_gnd({"gnd": "118504118"}) == "118504118"

    def test_normdata_without_gnd_is_empty_string(self):
        assert extract_gnd({"bildindex": "obj123"}) == ""


class TestExtractBildindex:
    def test_missing_or_non_dict_is_empty_string(self):
        assert extract_bildindex(None) == ""
        assert extract_bildindex("obj123") == ""
        assert extract_bildindex({}) == ""
        assert extract_bildindex({"bildindex": ""}) == ""

    def test_obj_prefix_is_stripped(self):
        assert extract_bildindex({"bildindex": "obj23829038"}) == "23829038"

    def test_part_suffix_is_ignored(self):
        assert extract_bildindex({"bildindex": "obj23829038?part=3"}) == "23829038"

    def test_obj_prefix_match_is_case_insensitive(self):
        assert extract_bildindex({"bildindex": "OBJ23829038"}) == "23829038"

    def test_falls_back_to_first_digit_run(self):
        assert extract_bildindex({"bildindex": "12345?part=3"}) == "12345"

    def test_value_without_digits_is_empty_string(self):
        assert extract_bildindex({"bildindex": "no-digits-here"}) == ""


class TestProcessVerbalDating:
    def test_none_is_empty_string(self):
        assert process_verbal_dating(None) == ""

    def test_exact_year_passes_through(self):
        assert process_verbal_dating("1820") == "1820"

    def test_surrounding_whitespace_is_stripped(self):
        assert process_verbal_dating("  1820  ") == "1820"

    @pytest.mark.parametrize(
        "value", ["ca. 1820", "ca 1820", "c. 1820", "circa 1820", "um 1820", "UM 1820"]
    )
    def test_approximate_forms_yield_the_year(self, value):
        assert process_verbal_dating(value) == "1820"

    @pytest.mark.parametrize(
        "value", ["18. Jahrhundert", "1820-1830", "182", "before 1820", ""]
    )
    def test_unparseable_forms_are_empty_string(self, value):
        assert process_verbal_dating(value) == ""


class TestFullAddress:
    def test_street_postal_code_and_town(self):
        assert (
            full_address("Platz der Republik 1", "11011", "Berlin")
            == "Platz der Republik 1, 11011 Berlin"
        )

    def test_missing_postal_code(self):
        assert full_address("Am Markt 3", "", "Lüneburg") == "Am Markt 3, Lüneburg"

    def test_street_only(self):
        assert full_address(" Am Markt 3 ", None, None) == "Am Markt 3"

    def test_no_street_is_no_address(self):
        assert full_address("", "80333", "München") == ""

    def test_derived_column_is_added(self):
        row = {"addressStreet": "Taschenberg 2", "addressZip": "01067"}
        assert with_derived_columns(row)["fullAddress"] == "Taschenberg 2, 01067"
        assert with_derived_columns(row)["addressZip"] == "01067"


class TestNaturalName:
    @pytest.mark.parametrize(
        ("cbdd", "label"),
        [
            ("Feill, Joseph", "Joseph Feill"),
            ("Galli da Bibiena, Giuseppe", "Giuseppe Galli da Bibiena"),
            ("Brockdorff, Cai Lorenz von", "Cai Lorenz von Brockdorff"),
            ("Albersdorf, Helena von", "Helena von Albersdorf"),
            (
                "Vöhlin von Frickenhausen, Hans Christoph I.",
                "Hans Christoph I. Vöhlin von Frickenhausen",
            ),
            ("Asam", "Asam"),
            # left for a person: titles, territories, suffixes, notes
            ("Heintz, Joseph, d. Ä.", ""),
            ("Gebhard Xaver, Waldburg - Waldsee, Graf", ""),
            ("Kopp, Gottfried (1652–1723)", ""),
            ("Meister, ?", ""),
            ("Gräfin zu Münster-Ledenburg", ""),
            ("Lollio gen. Sadeler, Johann", ""),
            ("", ""),
        ],
    )
    def test_natural_order(self, cbdd, label):
        assert natural_name(cbdd) == label


class TestTermText:
    def test_long_text_is_cut_to_250(self):
        assert len(term_text("x" * 300)) == 250
        assert term_text(" a\n b ") == "a b"


class TestExtractInscriptions:
    def test_plain_inscription_is_taken_whole(self):
        from src.utils import extract_inscriptions

        assert extract_inscriptions("HOSPITI NON HOSTI") == ["HOSPITI NON HOSTI"]

    def test_quoted_segments_are_the_inscriptions(self):
        from src.utils import extract_inscriptions

        text = 'Unten: „I.Gabriel Roth Inv. & pinx. 1725“ und "ANNO 1730"'
        assert extract_inscriptions(text) == [
            "I.Gabriel Roth Inv. & pinx. 1725",
            "ANNO 1730",
        ]

    def test_commentary_without_quotes_is_skipped(self):
        from src.utils import extract_inscriptions

        assert extract_inscriptions("Unten links: Janu. Zick inv. 1785") == []

    def test_trailing_translation_is_dropped_but_editorial_brackets_kept(self):
        from src.utils import extract_inscriptions

        assert extract_inscriptions(
            "ETIAM POST FATA SUPERSTES (Auch nach dem Tod weiterlebend)"
        ) == ["ETIAM POST FATA SUPERSTES"]
        assert extract_inscriptions("HOC CERTAMINE GAVDEN(T)") == [
            "HOC CERTAMINE GAVDEN(T)"
        ]

    def test_capital_mottos_joined_by_und_are_split(self):
        from src.utils import extract_inscriptions

        assert extract_inscriptions("SERO SAPIES und NEC PLVRIBVS IMPAR") == [
            "SERO SAPIES",
            "NEC PLVRIBVS IMPAR",
        ]

    def test_line_breaks_collapse_and_short_texts_are_dropped(self):
        from src.utils import extract_inscriptions

        assert extract_inscriptions("SOLI\nDEO") == ["SOLI DEO"]
        assert extract_inscriptions("1701") == []
        assert extract_inscriptions("„A“, „C“ oder „E“") == []
        assert extract_inscriptions(None) == []


class TestAliases:
    def test_person_names_in_natural_order_unsafe_ones_dropped(self):
        from src.utils import aliases

        names = ["Rugendas, Georg P.", "Friedrich III., Brandenburg, Kurfürst"]
        assert aliases(names, person=True) == ["Georg P. Rugendas"]

    def test_person_epithets_are_not_taken_for_given_names(self):
        from src.utils import aliases

        names = [
            "Günther, mit dem fetten Maule",
            "Rupertus, Campidonensis",
            "genannt Gampert",
            "121193136",
            "f5155821-909f-4a2e-94bf-c7aa6f9259ad",
        ]
        assert aliases(names, person=True) == []

    def test_other_names_are_kept_without_semicolons(self):
        from src.utils import aliases

        assert aliases(["Schloss A; B", "Schloss A; B"]) == ["Schloss A, B"]

    def test_notes_are_stripped_and_uncertain_names_dropped(self):
        from src.utils import aliases

        assert aliases(["Kloster M. (seit 1831)", "Phryne (?)"]) == ["Kloster M."]
        assert aliases(None) == []
