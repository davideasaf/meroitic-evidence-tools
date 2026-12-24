import unittest

from packages.evidence.validation import validate_record, validate_catalog
from tests.test_retrieval import fixture, SOURCES


class IdentifierTests(unittest.TestCase):
    def test_preserve_identifier(self):
        record = fixture("a boat at dawn")
        record["text_identifier"] = "BOOK 0007"
        self.assertEqual(validate_record(record, SOURCES, identifier_pattern=r"BOOK [0-9]{4}"), [])
        self.assertEqual(record["text_identifier"], "BOOK 0007")

    def test_mismatch_rejected_by_catalog(self):
        record = fixture("a boat at dawn")
        record["text_identifier"] = "BOOK 7"
        self.assertEqual(validate_record(record, SOURCES), [])
        self.assertTrue(validate_catalog([record], SOURCES, identifier_pattern=r"BOOK [0-9]{4}"))

    def test_blank_and_multiline_identifiers_rejected(self):
        for name in (" ", "A\nB", " A", "A "):
            record = fixture("demo")
            record["text_identifier"] = name
            self.assertTrue(validate_record(record, SOURCES))
