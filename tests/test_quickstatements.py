"""Tests for the QuickStatements V1 rendering in src.quickstatements."""

import pytest

from src.quickstatements import (
    check_qs_lines,
    qs_line,
    qs_merge,
    qs_remove_qualifier,
    qs_remove_reference,
    qs_remove_statement,
    qs_string,
    qs_switch_property,
    qs_switch_value,
    write_qs_file,
)


class TestQsString:
    def test_value_is_quoted(self):
        assert qs_string("85764") == '"85764"'

    def test_whitespace_runs_are_collapsed(self):
        assert qs_string(" Malerei\tin\nMünchen ") == '"Malerei in München"'

    def test_embedded_double_quotes_are_replaced(self):
        assert qs_string('Saal "Kaiser"') == "\"Saal 'Kaiser'\""


class TestQsLine:
    def test_plain_statement_is_tab_separated(self):
        assert qs_line("Q1", "P170", "Q42") == "Q1\tP170\tQ42"

    def test_qualifiers_follow_the_value(self):
        line = qs_line("LAST", "P710", "Q42", qualifiers=[("P1545", '"1"')])
        assert line == 'LAST\tP710\tQ42\tP1545\t"1"'

    def test_references_are_written_as_source_properties(self):
        line = qs_line(
            "Q1", "P571", "+1720-00-00T00:00:00Z/9", references=[("P248", "Q7")]
        )
        assert line == "Q1\tP571\t+1720-00-00T00:00:00Z/9\tS248\tQ7"

    @pytest.mark.parametrize("prefix", ["+", "-"])
    def test_prefix_is_put_before_the_entity(self, prefix):
        assert qs_line("Q1", "P710", "somevalue", prefix=prefix) == (
            f"{prefix}Q1\tP710\tsomevalue"
        )

    def test_unknown_prefix_is_rejected(self):
        with pytest.raises(ValueError):
            qs_line("Q1", "P170", "Q42", prefix="*")


class TestWriteQsFile:
    def test_one_command_per_line(self, tmp_path):
        out = tmp_path / "out.qs"

        assert write_qs_file(["Q1\tP170\tQ42", "Q2\tP170\tQ43"], str(out)) == 2

        assert out.read_text(encoding="utf-8") == "Q1\tP170\tQ42\nQ2\tP170\tQ43\n"

    def test_empty_batch_writes_an_empty_file(self, tmp_path):
        out = tmp_path / "out.qs"
        assert write_qs_file([], str(out)) == 0
        assert out.read_text(encoding="utf-8") == ""


class TestQs3Features:
    def test_rank_follows_the_value(self):
        line = qs_line("Q1", "P571", "+1720-00-00T00:00:00Z/9", rank="deprecated")
        assert line == "Q1\tP571\t+1720-00-00T00:00:00Z/9\tR-"

    def test_unknown_rank_is_rejected(self):
        with pytest.raises(ValueError):
            qs_line("Q1", "P571", "Q1", rank="best")

    def test_further_reference_blocks_start_with_a_bang(self):
        line = qs_line(
            "Q1",
            "P170",
            "Q42",
            references=[("P248", "Q7"), ("P10626", '"a"')],
            more_references=[[("P854", '"https://x"'), ("P813", "Q1")]],
        )
        assert line == (
            'Q1\tP170\tQ42\tS248\tQ7\tS10626\t"a"\t!S854\t"https://x"\tS813\tQ1'
        )

    def test_edit_commands(self):
        assert qs_remove_statement("Q1$ab") == "-STATEMENT\tQ1$ab"
        assert qs_switch_value("Q1", "P31", "Q5", "Q6") == (
            "SWITCH_VALUE\tQ1\tP31\tQ5\tQ6"
        )
        assert qs_switch_property("Q1", "P1", "Q5", "P2") == (
            "SWITCH_PROPERTY\tQ1\tP1\tQ5\tP2"
        )
        assert qs_switch_property("Q1", "P1", "Q5", "P2", "Q6") == (
            "SWITCH_PROPERTY_AND_VALUE\tQ1\tP1\tQ5\tP2\tQ6"
        )
        assert qs_remove_qualifier("Q1", "P186", "Q2", "P518", "Q3") == (
            "REMOVE_QUAL\tQ1\tP186\tQ2\tP518\tQ3"
        )
        assert qs_remove_reference("Q1", "P186", "Q2", "P248", "Q3") == (
            "REMOVE_REF\tQ1\tP186\tQ2\tS248\tQ3"
        )
        assert qs_remove_reference("Q1", "P186", "Q2", "P248", "Q3", block=True) == (
            "REMOVE_REF_BLOCK\tQ1\tP186\tQ2\tS248\tQ3"
        )
        assert qs_merge("Q1", "Q2") == "MERGE\tQ1\tQ2"


class TestCheckQsLines:
    @pytest.mark.parametrize(
        "line",
        [
            'Q1\tP186\tQ287\tP518\tQ861259\tS248\tQ107174967\tS10626\t"a-b"',
            "Q1\tP571\t+1720-00-00T00:00:00Z/9\tR+",
            "Q1\tP2049\t7.1U11573",
            "Q1\tP625\t@48.1/11.5",
            'Q1\tP6375\tde:"Residenzstraße 1, 80333 München"',
            'Q1\tLde\t"Joseph Feill"',
            'Q1\tDde\t""',
            "-Q1\tP31\tQ5",
            "REMOVE_QUAL\tQ1\tP186\tQ2\tP518\tQ3",
            "MERGE\tQ1\tQ2",
        ],
    )
    def test_valid_lines_pass(self, line):
        assert check_qs_lines([line]) == []

    @pytest.mark.parametrize(
        "line",
        [
            "Q1\tP186\tsomething",  # unquoted string
            'Q1\tLde\t"a\tb"',  # tab inside a value
            'Q1\tLde\t"a"b"',  # quote inside a value
        ],
    )
    def test_invalid_lines_are_reported(self, line):
        assert check_qs_lines([line])

    def test_last_needs_a_create_block(self):
        assert check_qs_lines(["LAST\tP31\tQ5"])
        assert check_qs_lines(["CREATE", "LAST\tP31\tQ5", 'LAST\tLde\t"x"']) == []

    def test_write_refuses_an_invalid_batch(self, tmp_path):
        out = tmp_path / "out.qs"
        with pytest.raises(ValueError, match="line 2"):
            write_qs_file(["Q1\tP170\tQ42", "Q1\tP170\tnot a value"], str(out))
        assert not out.exists()
