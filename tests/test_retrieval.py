"""Baseline retrieval checks on technical fixtures, never ancient testimony.

Fixture strings are arbitrary Latin letters chosen for software tests; they are not
Meroitic readings and say nothing about any inscription.
"""
import hashlib
import unittest

from packages.evidence.retrieval import (
    char_ngrams, edit_distance, kwic, ngram_dice, rank_units, segment_units)
from packages.evidence.validation import EvidenceError

SOURCES = {"DEMO"}


def fixture(text, record_id="RETRIEVAL-FIXTURE-A", annotations=(), derivatives=()):
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {
        "schema_version": "0.1", "record_id": record_id,
        "kind": "technical_fixture", "text_identifier": None,
        "fixture_notice": "technical_test_only_not_ancient_evidence",
        "source": {"source_id": "DEMO", "url": "https://example.org/technical-fixture",
                   "locator": {"section": "Software test only"}, "snapshot_sha256": None,
                   "checked_date_utc": "2026-12-09"},
        "mapping_status": "edition_linked",
        "rights": {"local_text_processing": "permitted",
                   "permission_reference": "Project-authored technical fixture only"},
        "reading": {"reading_id": record_id + "-READING", "version": "1", "text": text,
                    "sha256": digest, "coordinate_unit": "unicode_code_point",
                    "boundaries": "zero_based_half_open", "annotations": list(annotations)},
        "derivatives": [dict(item, source_reading_sha256=digest) for item in derivatives],
        "provenance": {"is_synthetic": False, "parent_record_ids": [], "donor_record_ids": [],
                       "donor_inventory_versions": [], "transformation": None},
        "evaluation": {"split": None, "independence_group_id": None, "formula_family_id": None},
        "review": {"status": "technical_test_only", "scope": "Software integrity only"},
    }


def no_dividers(text_out, mappings):
    return {"derivative_id": "NO-DIVIDERS", "text": text_out,
            "transformation": "Explicit technical fixture: dividers removed",
            "span_mappings": mappings}


class KwicTests(unittest.TestCase):
    def test_overlapping_occurrences_are_all_returned(self):
        result = kwic([fixture("aaa")], SOURCES, "aa")
        self.assertEqual([hit["span"] for hit in result["hits"]], [[0, 2], [1, 3]])
        self.assertEqual(result["hit_count"], 2)

    def test_hit_carries_context_provenance_and_overlapping_uncertainty(self):
        note = {"kind": "uncertain", "span": [5, 6]}
        record = fixture("bcd:efg:hij", annotations=[note])
        hit = kwic([record], SOURCES, "fg", window=3)["hits"][0]
        self.assertEqual((hit["left"], hit["match"], hit["right"]), ("d:e", "fg", ":hi"))
        self.assertEqual(hit["source_spans"], [[5, 7]])
        self.assertEqual(hit["overlapping_annotations"],
                         [{"source_annotation_index": 0, "annotation": note}])
        self.assertEqual(hit["source_locator"], {"section": "Software test only"})
        self.assertEqual(hit["fixture_notice"], "technical_test_only_not_ancient_evidence")
        self.assertEqual(hit["reading_sha256"], record["reading"]["sha256"])

    def test_touching_annotation_is_not_attached(self):
        record = fixture("bcd:efg", annotations=[{"kind": "uncertain", "span": [3, 4]}])
        self.assertEqual(kwic([record], SOURCES, "efg")["hits"][0]["overlapping_annotations"], [])

    def test_derivative_hit_reports_whole_source_segments(self):
        derivative = no_dividers("bcde", [{"source": [0, 2], "derived": [0, 2]},
                                          {"source": [3, 5], "derived": [2, 4]}])
        record = fixture("bc:de", derivatives=[derivative])
        result = kwic([record], SOURCES, "cd", representation="NO-DIVIDERS")
        self.assertEqual(result["representation"], "NO-DIVIDERS")
        self.assertEqual(result["hits"][0]["source_spans"], [[0, 2], [3, 5]])
        self.assertEqual(kwic([record], SOURCES, "cd")["hit_count"], 0)

    def test_missing_representation_is_reported_not_silently_dropped(self):
        result = kwic([fixture("bcd")], SOURCES, "bc", representation="NO-DIVIDERS")
        self.assertEqual(result["skipped_records"],
                         [{"record_id": "RETRIEVAL-FIXTURE-A",
                           "reason": "representation_not_present"}])

    def test_no_unicode_normalization(self):
        decomposed = fixture("éf")
        self.assertEqual(kwic([decomposed], SOURCES, "é")["hit_count"], 0)
        self.assertEqual(kwic([decomposed], SOURCES, "é")["hits"][0]["span"], [0, 2])

    def test_invalid_record_fails_before_search(self):
        record = fixture("bcd")
        record["reading"]["sha256"] = "0" * 64
        with self.assertRaises(EvidenceError):
            kwic([record], SOURCES, "zz")

    def test_rejects_empty_query(self):
        with self.assertRaises(EvidenceError):
            kwic([fixture("bcd")], SOURCES, "")


class MeasureTests(unittest.TestCase):
    def test_edit_distance(self):
        self.assertEqual(edit_distance("kitten", "sitting"), 3)
        self.assertEqual(edit_distance("", "abc"), 3)
        self.assertEqual(edit_distance("abc", "abc"), 0)
        self.assertEqual(edit_distance("ab", "ba"), edit_distance("ba", "ab"))

    def test_ngrams_and_dice(self):
        self.assertEqual(sum(char_ngrams("abc", 2).values()), 4)
        self.assertEqual(ngram_dice("abc", "abc", 2), 1.0)
        self.assertEqual(ngram_dice("abc", "xyz", 2), 0.0)

    def test_segment_units_ignores_empty_runs(self):
        self.assertEqual(segment_units("::ab: c:", ": "), [(2, 4), (6, 7)])


class RankTests(unittest.TestCase):
    def setUp(self):
        self.records = [fixture("bcd:bce:xyz", "RETRIEVAL-FIXTURE-A"),
                        fixture("bcd bfd", "RETRIEVAL-FIXTURE-B")]

    def test_edit_distance_ranking_is_repeatable_with_ordered_ties(self):
        result = rank_units(self.records, SOURCES, "bcd", "edit_distance", ": ", top_k=4)
        got = [(h["record_id"][-1], h["span"], h["score"]) for h in result["hits"]]
        self.assertEqual(got, [("A", [0, 3], 0), ("B", [0, 3], 0),
                               ("A", [4, 7], 1), ("B", [4, 7], 1)])
        self.assertEqual(result["parameters"]["candidate_units"], 5)
        self.assertEqual(result["parameters"]["separators"], [":", " "])
        self.assertEqual(rank_units(self.records, SOURCES, "bcd", "edit_distance", ": ",
                                    top_k=4), result)

    def test_ngram_ranking_puts_identical_first(self):
        result = rank_units(self.records, SOURCES, "bce", "char_ngram_dice", ": ", top_k=2)
        self.assertEqual(result["hits"][0]["match"], "bce")
        self.assertEqual(result["hits"][0]["score"], 1.0)
        self.assertEqual(result["parameters"]["score_direction"], "higher_is_closer")

    def test_rejects_unknown_method_and_missing_separators(self):
        with self.assertRaises(EvidenceError):
            rank_units(self.records, SOURCES, "bcd", "embedding", ":")
        with self.assertRaises(EvidenceError):
            rank_units(self.records, SOURCES, "bcd", "edit_distance", "")


if __name__ == "__main__":
    unittest.main()
