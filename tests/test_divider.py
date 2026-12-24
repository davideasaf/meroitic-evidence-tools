"""Technical example only. The letters are arbitrary software fixtures."""
import unittest

from packages.evidence.retrieval import kwic
from tests.test_retrieval import SOURCES, fixture, no_dividers


class RemovedDividerTests(unittest.TestCase):
    def test_preserves_both_sides_but_excludes_the_divider(self):
        mapping = no_dividers("boat", [
            {"source": [0, 2], "derived": [0, 2]},
            {"source": [3, 5], "derived": [2, 4]},
        ])
        notes = [{"kind": "uncertain", "span": [i, i + 1]} for i in (1, 2, 3)]
        record = fixture("bo:at", annotations=notes, derivatives=[mapping])
        self.assertEqual(kwic([record], SOURCES, "boat")["hit_count"], 0)
        result = kwic([record], SOURCES, "boat", representation="NO-DIVIDERS")
        self.assertEqual(result["hit_count"], 1)
        hit = result["hits"][0]
        self.assertEqual(hit["source_spans"], [[0, 2], [3, 5]])
        self.assertEqual([n["annotation"] for n in hit["overlapping_annotations"]],
                         [notes[0], notes[2]])
