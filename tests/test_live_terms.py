"""Tests for the live label/description check in src.live_terms (no network)."""

import urllib.error

from src.live_terms import drop_existing_terms, term_kind

TERMS = {"Lde", "Len", "Dde", "Den"}


class lookup_from:  # used like a function
    """A fake term lookup that records the ids it is asked for."""

    def __init__(self, terms):
        self.terms = terms
        self.calls = []

    def __call__(self, qids):
        self.calls.append(qids)
        return self.terms


def item(labels=(), descriptions=()):
    return {"labels": set(labels), "descriptions": set(descriptions)}


class TestTermKind:
    def test_terms_and_statements(self):
        assert term_kind("Lde") == ("labels", "de")
        assert term_kind("Den") == ("descriptions", "en")
        assert term_kind("P186") is None


class TestDropExistingTerms:
    def test_label_is_kept_only_where_the_item_has_none(self):
        missing = {
            "Q1": {"Lde": ["Joseph Feill"], "P21": ["Q6581097"]},
            "Q2": {"Lde": ["Andreas Römer"]},
            "Q3": {"Lde": ["Cai Lorenz von Brockdorff"]},
        }
        lookup = lookup_from(
            {"Q1": item(), "Q2": item(labels=["de"]), "Q3": item(labels=["mul"])}
        )
        result, dropped = drop_existing_terms(missing, lookup, term_pids=TERMS)
        assert result == {"Q1": {"Lde": ["Joseph Feill"], "P21": ["Q6581097"]}}
        assert dropped == 2
        assert lookup.calls == [["Q1", "Q2", "Q3"]]

    def test_description_is_dropped_unless_overwriting(self):
        missing = {"Q1": {"Dde": ["Malerei in X"]}}
        lookup = lookup_from({"Q1": item(descriptions=["de"])})
        assert drop_existing_terms(missing, lookup, term_pids=TERMS) == ({}, 1)
        kept = drop_existing_terms(
            missing, lookup, overwrite_descriptions=True, term_pids=TERMS
        )
        assert kept == (missing, 0)

    def test_unknown_item_and_failed_lookup_drop_all_terms(self):
        missing = {"Q1": {"Lde": ["x"], "P21": ["Q1"]}, "Q2": {"Lde": ["y"]}}
        # Q2 is missing from the lookup (deleted or redirected)
        result, dropped = drop_existing_terms(
            missing, lookup_from({"Q1": item()}), term_pids=TERMS
        )
        assert result == {"Q1": {"Lde": ["x"], "P21": ["Q1"]}} and dropped == 1

        def failing(qids):
            raise urllib.error.URLError("offline")

        result, dropped = drop_existing_terms(missing, failing, term_pids=TERMS)
        assert result == {"Q1": {"P21": ["Q1"]}} and dropped == 2

    def test_no_terms_means_no_lookup(self):
        lookup = lookup_from({})
        missing = {"Q1": {"P21": ["Q1"]}}
        assert drop_existing_terms(missing, lookup, term_pids=TERMS) == (missing, 0)
        assert lookup.calls == []
