"""Projection contracts using technical fixtures, never ancient testimony."""
from copy import deepcopy
import hashlib
import unittest

from packages.evidence.projection import project_annotations
from packages.evidence.validation import EvidenceError


def fixture(source, derived, mappings, annotations):
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    return {
        "schema_version": "0.1", "record_id": "PROJECTION-TECHNICAL-FIXTURE",
        "kind": "technical_fixture", "text_identifier": None,
        "fixture_notice": "technical_test_only_not_ancient_evidence",
        "source": {"source_id": "DEMO", "url": "https://example.org/technical-fixture",
                   "locator": {"section": "Software test only"}, "snapshot_sha256": None,
                   "checked_date_utc": "2026-11-08"},
        "mapping_status": "edition_linked",
        "rights": {"local_text_processing": "permitted",
                   "permission_reference": "Project-authored technical fixture only"},
        "reading": {"reading_id": "TECHNICAL-READING", "version": "1", "text": source,
                    "sha256": digest, "coordinate_unit": "unicode_code_point",
                    "boundaries": "zero_based_half_open", "annotations": annotations},
        "derivatives": [{"derivative_id": "TECHNICAL-DERIVATIVE", "text": derived,
                         "transformation": "Explicit technical mapping fixture",
                         "source_reading_sha256": digest, "span_mappings": mappings}],
        "provenance": {"is_synthetic": False, "parent_record_ids": [], "donor_record_ids": [],
                       "donor_inventory_versions": [], "transformation": None},
        "evaluation": {"split": None, "independence_group_id": None, "formula_family_id": None},
        "review": {"status": "technical_test_only", "scope": "Software integrity only"},
    }


def annotation(start, end, kind="uncertain", **extra):
    return {"kind": kind, "span": [start, end], **extra}


def project(record):
    return project_annotations(record, {"DEMO"}, "TECHNICAL-DERIVATIVE")


class ProjectionTests(unittest.TestCase):
    def test_coarse_many_to_one_partial_overlap_keeps_entire_output(self):
        record = fixture("abcd", "X", [{"source": [0, 4], "derived": [0, 1]}],
                         [annotation(1, 2, note={"label": "Explicit test annotation"})])
        result = project(record)
        item = result["annotations"][0]
        self.assertEqual(item["output_segments"], [{"mapping_index": 0,
                         "source_mapping_span": [0, 4], "derived_span": [0, 1],
                         "source_intersection_span": [1, 2]}])
        self.assertEqual(item["status"], "fully_mapped")
        self.assertEqual(item["source_annotation"], record["reading"]["annotations"][0])
        self.assertEqual(result["source_reading"], {
            "reading_id": "TECHNICAL-READING", "version": "1",
            "sha256": record["reading"]["sha256"]})
        self.assertEqual(result["record_id"], record["record_id"])
        self.assertEqual(result["record_kind"], "technical_fixture")
        self.assertEqual(result["source_id"], "DEMO")
        self.assertEqual(result["mapping_status"], record["mapping_status"])

    def test_equal_length_group_does_not_imply_character_alignment(self):
        record = fixture("abcd", "WXYZ", [{"source": [0, 4], "derived": [0, 4]}],
                         [annotation(1, 2)])
        item = project(record)["annotations"][0]
        self.assertEqual(item["output_segments"][0]["derived_span"], [0, 4])
        self.assertEqual(item["output_segments"][0]["source_intersection_span"], [1, 2])

    def test_touching_endpoints_are_not_overlap(self):
        record = fixture("abcd", "XY", [{"source": [0, 1], "derived": [0, 1]},
                                         {"source": [2, 3], "derived": [1, 2]}],
                         [annotation(1, 2)])
        item = project(record)["annotations"][0]
        self.assertEqual(item["output_segments"], [])
        self.assertEqual(item["uncovered_source_spans"], [[1, 2]])
        self.assertEqual(item["status"], "no_mapped_output")

    def test_repeated_reordered_source_use_keeps_disjoint_output_segments(self):
        mappings = [{"source": [4, 6], "derived": [0, 2]},
                    {"source": [0, 2], "derived": [2, 4]},
                    {"source": [4, 6], "derived": [4, 6]}]
        record = fixture("abcdef", "EFABEF", mappings, [annotation(4, 5)])
        item = project(record)["annotations"][0]
        self.assertEqual([s["mapping_index"] for s in item["output_segments"]], [0, 2])
        self.assertEqual([s["derived_span"] for s in item["output_segments"]], [[0, 2], [4, 6]])
        self.assertEqual(item["uncovered_source_spans"], [])
        self.assertEqual(item["status"], "fully_mapped")

    def test_partial_loss_subtracts_union_in_source_order(self):
        mappings = [{"source": [4, 6], "derived": [0, 1]},
                    {"source": [1, 3], "derived": [1, 2]},
                    {"source": [2, 3], "derived": [2, 3]},
                    {"source": [1, 3], "derived": [3, 4]}]
        record = fixture("abcdefgh", "XYZQ", mappings, [annotation(0, 8)])
        item = project(record)["annotations"][0]
        self.assertEqual(item["uncovered_source_spans"], [[0, 1], [3, 4], [6, 8]])
        self.assertEqual(item["status"], "partially_mapped")
        self.assertEqual(len(item["output_segments"]), 4)

    def test_empty_derivative_reports_full_annotation_loss_without_cause(self):
        record = fixture("abc", "", [], [annotation(0, 3, "restored")])
        item = project(record)["annotations"][0]
        self.assertEqual(item["status"], "no_mapped_output")
        self.assertEqual(item["uncovered_source_spans"], [[0, 3]])
        self.assertEqual(item["kind"], "restored")

    def test_explicit_decomposed_multicodepoint_unit_and_star_are_preserved(self):
        source = "e\u0301🪨*"
        record = fixture(source, "XX", [{"source": [0, 2], "derived": [0, 1]},
                                        {"source": [2, 4], "derived": [1, 2]}],
                         [annotation(0, 2, "other", unit="Explicit decomposed test unit"),
                          annotation(3, 4, note="Explicit literal-star annotation")])
        before = deepcopy(record)
        result = project(record)
        self.assertEqual(len(result["annotations"]), 2)
        self.assertEqual(result["annotations"][0]["raw_span"], [0, 2])
        self.assertEqual(result["annotations"][1]["output_segments"][0]
                         ["source_intersection_span"], [3, 4])
        self.assertEqual(result["annotations"][1]["output_segments"][0]["derived_span"], [1, 2])
        self.assertEqual(record, before)
        result["annotations"][0]["source_annotation"]["span"][0] = 1
        result["annotations"][0]["output_segments"][0]["source_mapping_span"][0] = 1
        self.assertEqual(record, before)
        self.assertEqual(result["fixture_notice"], "technical_test_only_not_ancient_evidence")
        self.assertNotIn("text", result)

    def test_no_annotations_does_not_invent_any_from_text(self):
        record = fixture("*?", "X", [{"source": [0, 2], "derived": [0, 1]}], [])
        self.assertEqual(project(record)["annotations"], [])

    def test_rights_denial_is_checked_before_projection(self):
        record = fixture("ab", "X", [{"source": [0, 2], "derived": [0, 1]}], [annotation(0, 1)])
        record["rights"]["local_text_processing"] = "not_permitted"
        with self.assertRaisesRegex(EvidenceError, "permission reference"):
            project(record)

    def test_changed_reading_and_wrong_derivative_link_are_rejected(self):
        record = fixture("ab", "X", [{"source": [0, 2], "derived": [0, 1]}], [annotation(0, 1)])
        record["reading"]["text"] = "ac"
        with self.assertRaisesRegex(EvidenceError, "SHA-256"):
            project(record)
        record["reading"]["text"] = "ab"
        record["derivatives"][0]["source_reading_sha256"] = "0" * 64
        with self.assertRaisesRegex(EvidenceError, "wrong immutable reading"):
            project(record)

    def test_unknown_derivative_and_navigation_are_rejected(self):
        record = fixture("ab", "X", [{"source": [0, 2], "derived": [0, 1]}], [annotation(0, 1)])
        with self.assertRaisesRegex(EvidenceError, "Unknown derivative_id"):
            project_annotations(record, {"DEMO"}, "MISSING")
        record["kind"] = "navigation"
        record["reading"] = None
        record["derivatives"] = []
        with self.assertRaisesRegex(EvidenceError, "not navigation"):
            project(record)

    def test_incomplete_output_mapping_is_rejected(self):
        record = fixture("ab", "XY", [{"source": [0, 2], "derived": [0, 1]}], [annotation(0, 1)])
        with self.assertRaisesRegex(EvidenceError, "unmapped code points"):
            project(record)


if __name__ == "__main__":
    unittest.main()
