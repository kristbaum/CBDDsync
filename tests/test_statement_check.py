"""Tests for the generic statement-comparison engine in src.statement_check."""

import csv
import json

import pytest

from src.statement_check import (
    add_value_qualifiers,
    build_potential_statements,
    compute_missing,
    coordinate_distance_m,
    coordinate_is_close,
    drop_shared_values,
    extract_qid,
    format_qs_value,
    load_cbdd_ids,
    load_qualifiers,
    normalize_coordinate,
    normalize_for_comparison,
    parse_coordinate,
    require_value_qualifiers,
    run_statement_check,
    unify_wikidata_results,
    write_quickstatements_csv,
    write_quickstatements_v1,
)


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return str(path)


class TestExtractQid:
    def test_entity_url_yields_qid(self):
        assert extract_qid("http://www.wikidata.org/entity/Q12345") == "Q12345"

    def test_empty_url_yields_empty_string(self):
        assert extract_qid("") == ""

    def test_bare_qid_passes_through(self):
        assert extract_qid("Q12345") == "Q12345"


class TestFormatQsValue:
    def test_descriptions_stay_plain(self):
        assert format_qs_value("Den", "painting in Schloss Schleissheim") == (
            "painting in Schloss Schleissheim"
        )

    def test_qid_values_pass_through(self):
        assert format_qs_value("P170", "Q42") == "Q42"

    def test_coordinates_get_at_prefix(self):
        assert format_qs_value("P625", "48.2482/11.5679") == "@48.2482/11.5679"

    def test_four_digit_year_gets_year_precision(self):
        assert format_qs_value("P571", "1720") == "+1720-00-00T00:00:00Z/9"

    def test_full_date_gets_day_precision(self):
        assert format_qs_value("P571", "1720-05-01") == "+1720-05-01T00:00:00Z/11"

    def test_dimensions_get_metre_unit(self):
        assert format_qs_value("P2049", "7.1") == "7.1U11573"

    def test_non_numeric_dimension_is_left_alone(self):
        assert format_qs_value("P2049", "unknown") == "unknown"

    def test_configured_string_properties_are_quoted(self):
        assert format_qs_value("P281", "85764") == '"85764"'

    def test_street_address_is_german_monolingual_text(self):
        assert format_qs_value("P6375", "Schloßplatz 2") == 'de:"Schloßplatz 2"'

    def test_street_address_starting_with_q_is_not_taken_for_an_item(self):
        assert format_qs_value("P6375", "Quellenweg 3") == 'de:"Quellenweg 3"'

    def test_iconclass_and_bildindex_are_quoted(self):
        assert format_qs_value("P1257", "11H") == '"11H"'
        assert format_qs_value("P2092", "23829038") == '"23829038"'

    def test_unconfigured_property_is_left_alone(self):
        assert format_qs_value("P9999", "11H") == "11H"


class TestNormalizeCoordinate:
    def test_wkt_point_is_reordered_to_lat_lng(self):
        assert normalize_coordinate("Point(11.5679 48.2482)") == "48.2482,11.5679"

    def test_uppercase_wkt_point_from_qlever_is_supported(self):
        assert normalize_coordinate("POINT(11.5679 48.2482)") == "48.2482,11.5679"

    def test_internal_slash_form_is_converted(self):
        assert normalize_coordinate("48.2482/11.5679") == "48.2482,11.5679"

    def test_values_are_rounded_to_four_decimals(self):
        assert normalize_coordinate("48.24821999/11.56789999") == "48.2482,11.5679"

    def test_wkt_and_slash_forms_compare_equal(self):
        assert normalize_coordinate("Point(11.56789 48.24821)") == normalize_coordinate(
            "48.248213/11.567891"
        )

    def test_unparseable_value_is_returned_unchanged(self):
        assert normalize_coordinate("somewhere") == "somewhere"
        assert normalize_coordinate("Point(a b)") == "Point(a b)"


class TestParseCoordinate:
    def test_wkt_point_is_parsed_as_lat_lng(self):
        assert parse_coordinate("Point(11.5679 48.2482)") == (48.2482, 11.5679)

    def test_internal_slash_form_is_parsed(self):
        assert parse_coordinate("48.2482/11.5679") == (48.2482, 11.5679)

    def test_unparseable_value_gives_none(self):
        assert parse_coordinate("somewhere") is None
        assert parse_coordinate("Point(a b)") is None


class TestCoordinateDistance:
    def test_same_point_is_zero(self):
        assert coordinate_distance_m((48.0, 11.0), (48.0, 11.0)) == 0

    def test_one_millidegree_of_latitude_is_about_111_metres(self):
        d = coordinate_distance_m((48.0, 11.0), (48.001, 11.0))
        assert d == pytest.approx(111.2, abs=0.5)


class TestCoordinateIsClose:
    def test_nearby_existing_coordinate_is_close(self):
        # ~55 m north
        assert coordinate_is_close("48.2487/11.5679", {"Point(11.5679 48.2482)"})

    def test_distant_existing_coordinate_is_not_close(self):
        # ~1.1 km north
        assert not coordinate_is_close("48.2582/11.5679", {"Point(11.5679 48.2482)"})

    def test_any_of_several_existing_values_suffices(self):
        existing = {"Point(0 0)", "Point(11.5679 48.2482)"}
        assert coordinate_is_close("48.2483/11.5680", existing)

    def test_unparseable_values_are_never_close(self):
        assert not coordinate_is_close("somewhere", {"Point(11.5679 48.2482)"})
        assert not coordinate_is_close("48.2482/11.5679", {"somewhere"})


class TestNormalizeForComparison:
    def test_quotes_are_stripped(self):
        assert normalize_for_comparison("P281", '"85764"') == "85764"

    def test_dimensions_compare_numerically(self):
        assert normalize_for_comparison("P2043", "3") == normalize_for_comparison(
            "P2043", "3.0"
        )

    def test_dates_are_reduced_to_the_year(self):
        assert normalize_for_comparison("P571", "+1720-00-00T00:00:00Z") == "1720"
        assert normalize_for_comparison("P571", "1720-05-01") == "1720"
        assert normalize_for_comparison("P571", "1720") == "1720"

    def test_coordinates_are_normalized(self):
        assert normalize_for_comparison("P625", "Point(11.5679 48.2482)") == (
            "48.2482,11.5679"
        )

    def test_other_values_pass_through(self):
        assert normalize_for_comparison("P170", "Q42") == "Q42"


KEY_TO_PID = {"inception": "P571", "painter": "P170"}


class TestUnifyWikidataResults:
    def test_rows_are_grouped_by_item_and_merged_into_sets(self):
        data = [
            {
                "item": "http://www.wikidata.org/entity/Q1",
                "painter": "http://www.wikidata.org/entity/Q42",
            },
            {
                "item": "http://www.wikidata.org/entity/Q1",
                "painter": "http://www.wikidata.org/entity/Q43",
            },
        ]
        assert unify_wikidata_results(data, KEY_TO_PID) == {
            "Q1": {"P170": {"Q42", "Q43"}}
        }

    def test_rows_without_an_item_are_skipped(self):
        assert unify_wikidata_results([{"inception": "1720"}], KEY_TO_PID) == {}

    def test_empty_values_are_skipped_but_the_item_is_kept(self):
        data = [{"item": "http://www.wikidata.org/entity/Q1", "inception": ""}]
        assert unify_wikidata_results(data, KEY_TO_PID) == {"Q1": {}}

    def test_date_time_suffix_is_stripped(self):
        data = [
            {
                "item": "http://www.wikidata.org/entity/Q1",
                "inception": "1720-01-01T00:00:00Z",
            }
        ]
        assert unify_wikidata_results(data, KEY_TO_PID) == {
            "Q1": {"P571": {"1720-01-01"}}
        }

    def test_labels_are_collected_alongside_statements(self):
        data = [
            {
                "item": "http://www.wikidata.org/entity/Q1",
                "itemLabel_de": "Deckenfresko",
                "itemLabel_en": "ceiling fresco",
            }
        ]
        assert unify_wikidata_results(data, KEY_TO_PID) == {
            "Q1": {
                "itemLabel_de": {"Deckenfresko"},
                "itemLabel_en": {"ceiling fresco"},
            }
        }


class TestBuildPotentialStatements:
    def test_columns_are_mapped_to_property_ids(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "processedDating"],
            [["Q1", "1720"]],
        )
        check = {"column_to_pid": {"processedDating": "P571"}}
        assert build_potential_statements(path, check) == {"Q1": {"P571": {"1720"}}}

    def test_rows_without_a_qid_are_skipped(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "processedDating"],
            [["", "1720"], ["  ", "1730"]],
        )
        check = {"column_to_pid": {"processedDating": "P571"}}
        assert build_potential_statements(path, check) == {}

    def test_semicolon_cells_become_multiple_values(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv", ["wikidata_qid", "painter"], [["Q1", "Q42;Q43"]]
        )
        check = {"column_to_pid": {"painter": "P170"}}
        assert build_potential_statements(path, check) == {
            "Q1": {"P170": {"Q42", "Q43"}}
        }

    def test_empty_cells_produce_no_statement(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "processedDating"],
            [["Q1", ""]],
        )
        check = {"column_to_pid": {"processedDating": "P571"}}
        assert build_potential_statements(path, check) == {"Q1": {}}

    def test_value_maps_translate_raw_values(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv", ["wikidata_qid", "gender"], [["Q1", "MALE"]]
        )
        check = {
            "column_to_pid": {"gender": "P21"},
            "value_maps": {"P21": {"MALE": "Q6581097"}},
        }
        assert build_potential_statements(path, check) == {"Q1": {"P21": {"Q6581097"}}}

    def test_unmappable_values_are_skipped(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv", ["wikidata_qid", "gender"], [["Q1", "OTHER"]]
        )
        check = {
            "column_to_pid": {"gender": "P21"},
            "value_maps": {"P21": {"MALE": "Q6581097"}},
        }
        assert build_potential_statements(path, check) == {"Q1": {}}

    def test_coordinate_columns_are_combined(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "locationLat", "locationLng"],
            [["Q1", "48.2482", "11.5679"]],
        )
        check = {
            "column_to_pid": {},
            "coordinate": {"pid": "P625", "lat": "locationLat", "lng": "locationLng"},
        }
        assert build_potential_statements(path, check) == {
            "Q1": {"P625": {"48.2482/11.5679"}}
        }

    def test_partial_coordinate_is_skipped(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "locationLat", "locationLng"],
            [["Q1", "48.2482", ""]],
        )
        check = {
            "column_to_pid": {},
            "coordinate": {"pid": "P625", "lat": "locationLat", "lng": "locationLng"},
        }
        assert build_potential_statements(path, check) == {"Q1": {}}


class TestComputeMissing:
    def test_statement_already_in_wikidata_is_not_reported(self):
        potential = {"Q1": {"P571": {"1720"}}}
        existing = {"Q1": {"P571": {"1720-01-01"}}}
        assert compute_missing(potential, existing) == {}

    def test_statement_absent_from_wikidata_is_reported(self):
        potential = {"Q1": {"P571": {"1720"}}}
        assert compute_missing(potential, {}) == {"Q1": {"P571": ["1720"]}}

    def test_only_the_absent_value_of_a_property_is_reported(self):
        potential = {"Q1": {"P170": {"Q42", "Q43"}}}
        existing = {"Q1": {"P170": {"Q42"}}}
        assert compute_missing(potential, existing) == {"Q1": {"P170": ["Q43"]}}

    def test_comparison_is_normalized_for_coordinates(self):
        potential = {"Q1": {"P625": {"48.248213/11.567891"}}}
        existing = {"Q1": {"P625": {"Point(11.56789 48.24821)"}}}
        assert compute_missing(potential, existing) == {}

    def test_nearby_coordinate_is_not_reported(self):
        potential = {"Q1": {"P625": {"48.2487/11.5679"}}}
        existing = {"Q1": {"P625": {"Point(11.5679 48.2482)"}}}
        assert compute_missing(potential, existing) == {}

    def test_distant_coordinate_is_reported(self):
        potential = {"Q1": {"P625": {"48.2582/11.5679"}}}
        existing = {"Q1": {"P625": {"Point(11.5679 48.2482)"}}}
        assert compute_missing(potential, existing) == {
            "Q1": {"P625": ["48.2582/11.5679"]}
        }

    def test_existing_description_is_not_overwritten_by_default(self):
        potential = {"Q1": {"Dde": {"Malerei in Schloss"}}}
        existing = {"Q1": {"Dde": {"Deckengemälde von X"}}}
        assert compute_missing(potential, existing) == {}

    def test_missing_description_is_filled(self):
        potential = {"Q1": {"Dde": {"Malerei in Schloss"}, "Den": {"painting"}}}
        existing = {"Q1": {"Dde": {"Deckengemälde von X"}}}
        assert compute_missing(potential, existing) == {"Q1": {"Den": ["painting"]}}

    def test_existing_description_is_overwritten_on_request(self):
        potential = {"Q1": {"Dde": {"Malerei in Schloss"}}}
        existing = {"Q1": {"Dde": {"Deckengemälde von X"}}}
        assert compute_missing(potential, existing, overwrite_descriptions=True) == {
            "Q1": {"Dde": ["Malerei in Schloss"]}
        }

    def test_other_items_statements_do_not_mask_a_gap(self):
        potential = {"Q1": {"P571": {"1720"}}}
        existing = {"Q2": {"P571": {"1720"}}}
        assert compute_missing(potential, existing) == {"Q1": {"P571": ["1720"]}}


class TestWriteQuickstatementsCsv:
    def test_one_row_per_statement_with_qid_first(self, tmp_path):
        out = tmp_path / "out.csv"
        missing = {"Q1": {"P571": ["1720"], "P170": ["Q42"]}}

        total = write_quickstatements_csv(missing, str(out))

        assert total == 2
        rows = list(csv.reader(out.open(encoding="utf-8")))
        assert rows[0] == ["qid", "P170", "P571"]
        assert rows[1] == ["Q1", "Q42", ""]
        assert rows[2] == ["Q1", "", "+1720-00-00T00:00:00Z/9"]

    def test_header_only_when_nothing_is_missing(self, tmp_path):
        out = tmp_path / "out.csv"

        assert write_quickstatements_csv({}, str(out)) == 0

        assert list(csv.reader(out.open(encoding="utf-8"))) == [["qid"]]

    def test_items_are_written_in_sorted_order(self, tmp_path):
        out = tmp_path / "out.csv"
        missing = {"Q2": {"P571": ["1730"]}, "Q1": {"P571": ["1720"]}}

        assert write_quickstatements_csv(missing, str(out)) == 2

        rows = list(csv.reader(out.open(encoding="utf-8")))
        assert [r[0] for r in rows[1:]] == ["Q1", "Q2"]


class TestLoadCbddIds:
    def test_qids_are_mapped_to_cbdd_ids(self, tmp_path):
        path = write_csv(
            tmp_path / "e.csv",
            ["wikidata_qid", "ID"],
            [["Q1", "a"], ["", "b"], ["Q2", ""]],
        )
        assert load_cbdd_ids(path) == {"Q1": "a"}

    def test_first_cbdd_id_wins_for_duplicate_qids(self, tmp_path):
        path = write_csv(
            tmp_path / "e.csv", ["wikidata_qid", "ID"], [["Q1", "a"], ["Q1", "b"]]
        )
        assert load_cbdd_ids(path) == {"Q1": "a"}


class TestWriteQuickstatementsV1:
    def test_statements_carry_the_cbdd_reference(self, tmp_path):
        out = tmp_path / "out.qs"
        missing = {"Q1": {"P571": ["1720"], "P170": ["Q42"]}}

        assert write_quickstatements_v1(missing, str(out), {"Q1": "abc"}) == 2

        ref = '\tS248\tQ107174967\tS10626\t"abc"'
        assert out.read_text(encoding="utf-8").splitlines() == [
            "Q1\tP170\tQ42" + ref,
            "Q1\tP571\t+1720-00-00T00:00:00Z/9" + ref,
        ]

    def test_descriptions_are_quoted_and_unreferenced(self, tmp_path):
        out = tmp_path / "out.qs"
        missing = {"Q1": {"Den": ["painting in Schloss"]}}

        write_quickstatements_v1(missing, str(out), {"Q1": "abc"})

        assert out.read_text(encoding="utf-8") == 'Q1\tDen\t"painting in Schloss"\n'

    def test_unknown_cbdd_id_omits_the_reference(self, tmp_path):
        out = tmp_path / "out.qs"

        write_quickstatements_v1({"Q1": {"P170": ["Q42"]}}, str(out), {})

        assert out.read_text(encoding="utf-8") == "Q1\tP170\tQ42\n"


QUALIFIER_CHECK = {
    "column_to_pid": {"material": "P186"},
    "qualifiers": {"P186": {"P518": "part"}},
}


class TestQualifiers:
    def test_qualifier_column_is_attached_to_the_statement(self, tmp_path):
        path = write_csv(
            tmp_path / "e.csv",
            ["wikidata_qid", "material", "part"],
            [
                ["Q1", "Q296955", "Q1384600"],
                ["Q2", "Q127458", ""],
                ["Q3", "", "Q1384600"],
            ],
        )

        assert load_qualifiers(path, QUALIFIER_CHECK) == {
            "Q1": {"P186": {"Q296955": [("P518", "Q1384600")]}}
        }

    def test_no_qualifier_config_yields_nothing(self, tmp_path):
        path = write_csv(tmp_path / "e.csv", ["wikidata_qid"], [["Q1"]])
        assert load_qualifiers(path, {"column_to_pid": {}}) == {}

    def test_writers_emit_the_qualifier(self, tmp_path):
        missing = {"Q1": {"P186": ["Q296955"]}, "Q2": {"P186": ["Q127458"]}}
        quals = {"Q1": {"P186": {"Q296955": [("P518", "Q1384600")]}}}

        write_quickstatements_v1(missing, str(tmp_path / "o.qs"), {"Q1": "id-1"}, quals)
        write_quickstatements_csv(missing, str(tmp_path / "o.csv"), quals)

        assert (tmp_path / "o.qs").read_text(encoding="utf-8").splitlines() == [
            ('Q1\tP186\tQ296955\tP518\tQ1384600\tS248\tQ107174967\tS10626\t"id-1"'),
            "Q2\tP186\tQ127458",
        ]
        rows = list(csv.reader((tmp_path / "o.csv").open(encoding="utf-8")))
        assert rows == [
            ["qid", "P186", "qal518"],
            ["Q1", "Q296955", "Q1384600"],
            ["Q2", "Q127458", ""],
        ]


SUPPORT = [("P518", "Q861259")]


class TestValueQualifiers:
    def test_fixed_qualifier_goes_only_on_the_named_value(self):
        missing = {"Q1": {"P186": ["Q12321255", "Q296955"]}}
        result = add_value_qualifiers({}, missing, {"P186": {"Q12321255": SUPPORT}})
        assert result == {"Q1": {"P186": {"Q12321255": SUPPORT}}}

    def test_row_qualifiers_are_kept_and_not_duplicated(self):
        rows = {"Q1": {"P186": {"Q12321255": [("P1", "x"), *SUPPORT]}}}
        missing = {"Q1": {"P186": ["Q12321255"]}}
        result = add_value_qualifiers(rows, missing, {"P186": {"Q12321255": SUPPORT}})
        assert result["Q1"]["P186"]["Q12321255"] == [("P1", "x"), *SUPPORT]
        # the input is not modified
        assert rows["Q1"]["P186"]["Q12321255"] == [("P1", "x"), *SUPPORT]

    def test_run_statement_check_emits_the_support_qualifier(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.chdir(tmp_path)
        write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "material", "ID"],
            [["Q1", "Q12321255;Q296955", "id-1"]],
        )
        (tmp_path / "wd.json").write_text("[]", encoding="utf-8")
        check = {
            "existing_csv": "existing.csv",
            "wd_query_json": "wd.json",
            "output_csv": "out.csv",
            "column_to_pid": {"material": "P186"},
            "wd_query_key_to_pid": {"material": "P186"},
            "value_qualifiers": {"P186": {"Q12321255": SUPPORT}},
        }
        run_statement_check("paintings", check)

        ref = '\tS248\tQ107174967\tS10626\t"id-1"'
        assert sorted((tmp_path / "out.qs").read_text().splitlines()) == [
            "Q1\tP186\tQ12321255\tP518\tQ861259" + ref,
            "Q1\tP186\tQ296955" + ref,
        ]


class TestOnlyIfAbsent:
    def test_any_existing_value_blocks_a_differently_written_one(self):
        potential = {"Q1": {"P6375": {"Am Wall 14, 91583 Schillingsfürst"}}}
        existing = {"Q1": {"P6375": {"Am Wall 14"}}}
        assert compute_missing(potential, existing, only_if_absent=["P6375"]) == {}

    def test_value_is_proposed_when_the_item_has_none(self):
        potential = {"Q1": {"P6375": {"Am Wall 14, 91583 Schillingsfürst"}}}
        assert compute_missing(potential, {}, only_if_absent=["P6375"]) == {
            "Q1": {"P6375": ["Am Wall 14, 91583 Schillingsfürst"]}
        }

    def test_conflicting_cbdd_values_are_not_proposed(self):
        # Two CbDD records for one item with different addresses: ambiguous.
        potential = {"Q1": {"P281": {"80331", "80333"}}}
        assert compute_missing(potential, {}, only_if_absent=["P281"]) == {}

    def test_other_properties_still_compare_by_value(self):
        potential = {"Q1": {"P571": {"1720"}}}
        existing = {"Q1": {"P571": {"1650"}}}
        assert compute_missing(potential, existing, only_if_absent=["P6375"]) == {
            "Q1": {"P571": ["1720"]}
        }


class TestPostalCodeIn:
    def test_postal_code_contradicting_the_address_is_skipped(self):
        potential = {"Q1": {"P281": {"52076"}}}
        existing = {"Q1": {"P6375": {"Klosterberg 8, 95502 Himmelkron"}}}
        assert (
            compute_missing(potential, existing, postal_code_in={"P281": "P6375"}) == {}
        )

    def test_postal_code_matching_or_absent_from_the_address_is_kept(self):
        potential = {"Q1": {"P281": {"95502"}}, "Q2": {"P281": {"80333"}}}
        existing = {
            "Q1": {"P6375": {"Klosterberg 8, 95502 Himmelkron"}},
            "Q2": {"P6375": {"Karmeliterstraße 1"}},
        }
        assert compute_missing(
            potential, existing, postal_code_in={"P281": "P6375"}
        ) == {"Q1": {"P281": ["95502"]}, "Q2": {"P281": ["80333"]}}


class TestBuildingAddresses:
    """The buildings check as configured in src.config.STATEMENT_CHECKS."""

    @pytest.fixture
    def run(self, tmp_path, monkeypatch):
        from src.config import STATEMENT_CHECKS

        monkeypatch.chdir(tmp_path)
        write_csv(
            tmp_path / "existing.csv",
            [
                "wikidata_qid",
                "addressStreet",
                "addressZip",
                "addressLocality",
                "ID",
            ],
            [
                ["Q1", "Am Wall 14", "91583", "Schillingsfürst", "id-1"],
                ["Q2", "Schloßplatz 2", "88422", "Bad Buchau", "id-2"],
                ["Q3", "", "80333", "München", "id-3"],
            ],
        )
        (tmp_path / "wd.json").write_text(
            json.dumps(
                [
                    {
                        "item": "http://www.wikidata.org/entity/Q2",
                        "streetAddress": "Schloßplatz 2, 88422 Bad Buchau",
                        "postalCode": "88422",
                    },
                    {"item": "http://www.wikidata.org/entity/Q3"},
                ]
            ),
            encoding="utf-8",
        )
        check = {
            **STATEMENT_CHECKS["buildings"],
            "existing_csv": "existing.csv",
            "wd_query_json": "wd.json",
            "output_csv": "missing/out.csv",
        }
        run_statement_check("buildings", check)
        return (tmp_path / "missing" / "out.qs").read_text().splitlines()

    def test_address_is_the_full_wikidata_form_and_postal_code_a_statement(self, run):
        ref = '\tS248\tQ107174967\tS10626\t"id-1"'
        assert run[:2] == [
            'Q1\tP281\t"91583"' + ref,
            'Q1\tP6375\tde:"Am Wall 14, 91583 Schillingsfürst"' + ref,
        ]

    def test_items_with_an_address_get_nothing_and_no_qualifiers(self, run):
        assert not any(line.startswith("Q2\t") for line in run)
        # Every command is entity, property, value, then straight to the reference.
        assert all(line.split("\t")[3] == "S248" for line in run)

    def test_postal_code_without_street_is_still_proposed(self, run):
        assert run[2:] == ['Q3\tP281\t"80333"\tS248\tQ107174967\tS10626\t"id-3"']


class TestRunStatementCheck:
    @pytest.fixture
    def check(self, tmp_path, monkeypatch):
        """A minimal buildings-style check wired up inside tmp_path."""
        monkeypatch.chdir(tmp_path)
        write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "processedDating", "addressZip", "ID"],
            [["Q1", "1720", "85764", "id-1"], ["Q2", "1730", "80333", "id-2"]],
        )
        wd = tmp_path / "wd.json"
        wd.write_text(
            json.dumps(
                [
                    {
                        "item": "http://www.wikidata.org/entity/Q1",
                        "inception": "1720-01-01T00:00:00Z",
                    }
                ]
            ),
            encoding="utf-8",
        )
        return {
            "existing_csv": "existing.csv",
            "wd_query_json": "wd.json",
            "output_csv": "missing/out.csv",
            "column_to_pid": {"processedDating": "P571", "addressZip": "P281"},
            "wd_query_key_to_pid": {"inception": "P571", "postalCode": "P281"},
        }

    def test_returns_stats_and_writes_only_missing_statements(self, check, tmp_path):
        stats = run_statement_check("buildings", check)

        assert stats == {
            "label": "buildings",
            "potential": 4,
            "existing": 1,
            "missing": 3,
        }
        rows = list(csv.reader((tmp_path / "missing" / "out.csv").open()))
        assert rows[0] == ["qid", "P281", "P571"]
        # Q1's inception is already in Wikidata, so only its postal code is missing.
        assert rows[1:] == [
            ["Q1", '"85764"', ""],
            ["Q2", '"80333"', ""],
            ["Q2", "", "+1730-00-00T00:00:00Z/9"],
        ]

    def test_qs_batch_is_written_next_to_the_csv(self, check, tmp_path):
        run_statement_check("buildings", check)

        lines = (tmp_path / "missing" / "out.qs").read_text().splitlines()
        assert lines == [
            'Q1\tP281\t"85764"\tS248\tQ107174967\tS10626\t"id-1"',
            'Q2\tP281\t"80333"\tS248\tQ107174967\tS10626\t"id-2"',
            'Q2\tP571\t+1730-00-00T00:00:00Z/9\tS248\tQ107174967\tS10626\t"id-2"',
        ]

    def test_output_directory_is_created(self, check, tmp_path):
        run_statement_check("buildings", check)
        assert (tmp_path / "missing").is_dir()

    def test_missing_input_file_skips_the_check(self, check):
        check["wd_query_json"] = "does_not_exist.json"
        assert run_statement_check("buildings", check) is None

    def test_labels_are_excluded_from_the_existing_statement_count(
        self, check, tmp_path
    ):
        (tmp_path / "wd.json").write_text(
            json.dumps(
                [
                    {
                        "item": "http://www.wikidata.org/entity/Q1",
                        "inception": "1720-01-01T00:00:00Z",
                        "itemLabel_de": "Schloss",
                        "itemLabel_en": "palace",
                    }
                ]
            ),
            encoding="utf-8",
        )
        stats = run_statement_check("buildings", check)
        assert stats is not None
        assert stats["existing"] == 1


class TestLabels:
    def test_label_only_for_items_without_one(self):
        potential = {
            "Q1": {"Lde": {"Joseph Feill"}},
            "Q2": {"Lde": {"Andreas Römer"}},
            "Q3": {"Lde": {"Heiko Laß"}},
            "Q4": {"Lde": {"A", "B"}},  # two CbDD records, two names
        }
        existing = {
            "Q2": {"Lde": {"Andreas Roemer"}},
            "Q3": {"Lmul": {"Heiko Laß"}},
        }
        assert compute_missing(potential, existing) == {"Q1": {"Lde": ["Joseph Feill"]}}

    def test_overwrite_descriptions_does_not_touch_labels(self):
        potential = {"Q1": {"Lde": {"Neu"}}}
        existing = {"Q1": {"Lde": {"Alt"}}}
        assert compute_missing(potential, existing, overwrite_descriptions=True) == {}

    def test_labels_are_quoted_and_unreferenced(self, tmp_path):
        out = tmp_path / "o.qs"
        write_quickstatements_v1(
            {"Q1": {"Lde": ["Joseph Feill"]}}, str(out), {"Q1": "a"}
        )
        assert out.read_text(encoding="utf-8") == 'Q1\tLde\t"Joseph Feill"\n'


QUALIFIED_KEYS = {"material": "P186", "supportMaterial": "P186#qualified"}
SUPPORT_VQ = {"P186": {"Q12321255": SUPPORT}}


class TestRequireValueQualifiers:
    def test_unqualified_support_counts_as_missing(self):
        existing = {
            "Q1": {"P186": {"Q12321255", "Q296955"}},
            "Q2": {"P186": {"Q12321255"}, "P186#qualified": {"Q12321255"}},
        }
        result = require_value_qualifiers(existing, SUPPORT_VQ, QUALIFIED_KEYS)
        assert result["Q1"]["P186"] == {"Q296955"}
        assert result["Q2"]["P186"] == {"Q12321255"}
        assert existing["Q1"]["P186"] == {"Q12321255", "Q296955"}  # unchanged

    def test_without_the_qualified_key_nothing_changes(self):
        existing = {"Q1": {"P186": {"Q12321255"}}}
        result = require_value_qualifiers(existing, SUPPORT_VQ, {"material": "P186"})
        assert result == existing


class TestRunWithTerms:
    def test_labels_pass_the_live_check_and_qualifier_is_added(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.chdir(tmp_path)
        write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "material", "label", "ID"],
            [["Q1", "Q12321255", "Erster", "id-1"], ["Q2", "", "Zweiter", "id-2"]],
        )
        (tmp_path / "wd.json").write_text(
            json.dumps(
                [{"item": "http://www.wikidata.org/entity/Q1", "material": "Q12321255"}]
            ),
            encoding="utf-8",
        )
        check = {
            "existing_csv": "existing.csv",
            "wd_query_json": "wd.json",
            "output_csv": "out.csv",
            "column_to_pid": {"material": "P186", "label": "Lde"},
            "wd_query_key_to_pid": {
                "material": "P186",
                "supportMaterial": "P186#qualified",
            },
            "value_qualifiers": {"P186": {"Q12321255": SUPPORT}},
        }

        def lookup(qids):
            assert qids == ["Q1", "Q2"]
            # Q2 got a label after the SPARQL results were cached
            return {
                "Q1": {"labels": set(), "descriptions": set()},
                "Q2": {"labels": {"de"}, "descriptions": set()},
            }

        stats = run_statement_check("paintings", check, term_lookup=lookup)

        ref = '\tS248\tQ107174967\tS10626\t"id-1"'
        assert (tmp_path / "out.qs").read_text().splitlines() == [
            'Q1\tLde\t"Erster"',
            "Q1\tP186\tQ12321255\tP518\tQ861259" + ref,
        ]
        assert stats is not None and stats["missing"] == 2


class TestNewStatementKinds:
    def test_inscription_is_undetermined_language_text(self):
        assert format_qs_value("P1684", 'SOLI "DEO"') == "und:\"SOLI 'DEO'\""

    def test_gnd_is_quoted(self):
        assert format_qs_value("P227", "118504118") == '"118504118"'

    def test_inscription_comparison_ignores_whitespace_and_quote_style(self):
        missing = compute_missing(
            {"Q1": {"P1684": {'SOLI "DEO"', "NEU"}}},
            {"Q1": {"P1684": {"SOLI  'DEO'"}}},
        )
        assert missing == {"Q1": {"P1684": ["NEU"]}}

    def test_alias_already_a_label_or_alias_is_not_added(self):
        potential = {"Q1": {"Ade": {"residenz", "Schloss", "Neues Schloss", "X"}}}
        existing = {
            "Q1": {"Ade": {"Residenz"}, "Lde": {"Schloss"}, "Lmul": {"Neues Schloss"}}
        }
        assert compute_missing(potential, existing) == {"Q1": {"Ade": ["X"]}}

    def test_alias_equal_to_the_label_proposed_now_is_not_added(self):
        potential = {"Q1": {"Lde": {"Hans Muster"}, "Ade": {"Hans Muster", "H. M."}}}
        missing = compute_missing(potential, {})
        assert missing["Q1"]["Ade"] == ["H. M."]

    def test_shared_identifier_values_are_dropped(self):
        potential = {
            "Q1": {"P2092": {"32051260", "1"}, "P571": {"1700"}},
            "Q2": {"P2092": {"32051260"}, "P571": {"1700"}},
        }
        assert drop_shared_values(potential, ["P2092"]) == {
            "Q1": {"P2092": {"1"}, "P571": {"1700"}},
            "Q2": {"P571": {"1700"}},
        }

    def test_unique_values_option_applies_while_building(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "gnd"],
            [["Q1", "4-1"], ["Q2", "4-1"], ["Q3", "4-2"]],
        )
        check = {"column_to_pid": {"gnd": "P227"}, "unique_values": ["P227"]}
        assert build_potential_statements(path, check) == {
            "Q1": {},
            "Q2": {},
            "Q3": {"P227": {"4-2"}},
        }

    def test_column_separator_keeps_semicolons_inside_values(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "inscription"],
            [["Q1", "A; B || C"]],
        )
        check = {
            "column_to_pid": {"inscription": "P1684"},
            "separators": {"inscription": " || "},
        }
        assert build_potential_statements(path, check) == {
            "Q1": {"P1684": {"A; B", "C"}}
        }


ROLE_CHECK = {
    "column_to_pid": {"painter": "P170", "designer": "P170", "plasterer": "P170"},
    "column_qualifiers": {
        "designer": [("P3831", "Q5322166")],
        "plasterer": [("P3831", "Q15284879")],
    },
}


class TestColumnQualifiers:
    def test_each_column_gets_its_role_painters_none(self, tmp_path):
        path = write_csv(
            tmp_path / "existing.csv",
            ["wikidata_qid", "painter", "designer", "plasterer"],
            [["Q1", "Q10", "Q10;Q11", "Q11;Q12"]],
        )
        assert load_qualifiers(path, ROLE_CHECK) == {
            "Q1": {
                "P170": {
                    "Q11": [("P3831", "Q5322166"), ("P3831", "Q15284879")],
                    "Q12": [("P3831", "Q15284879")],
                }
            }
        }

    def test_role_qualifier_is_written_with_the_reference(self, tmp_path):
        out = tmp_path / "out.qs"
        qualifiers = {"Q1": {"P170": {"Q11": [("P3831", "Q5322166")]}}}
        write_quickstatements_v1(
            {"Q1": {"P170": ["Q11"], "Ade": ["Alias"]}},
            str(out),
            {"Q1": "id-1"},
            qualifiers,
        )
        assert out.read_text().splitlines() == [
            'Q1\tAde\t"Alias"',
            'Q1\tP170\tQ11\tP3831\tQ5322166\tS248\tQ107174967\tS10626\t"id-1"',
        ]
