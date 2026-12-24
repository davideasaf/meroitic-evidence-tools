# Meroitic Evidence Tools

Two editions can print the same word and disagree about how securely a single sign can be read. A plain text search counts two matches. A researcher needs to know which marks to check and where to find them.

This Python toolkit grew out of a project comparing published readings of Meroitic inscriptions from the ancient kingdom of Kush. It keeps a search result linked to a specific reading, its source location, and the editorial annotations on the matched characters. The same problem arises when working with damaged manuscripts or variant editions in other languages.

## Try it offline

With Python 3.10 or newer, run these commands from the project root. No installation, API key, or corpus download is needed.

```sh
python3 demo.py
python3 -m unittest discover -s tests
```

The demo searches for **boat** in two fictional English readings.

| Source | Match in context | What the editor recorded |
| --- | --- | --- |
| Demo edition A, line 1 | a **boat** at dawn | The **a** in boat is uncertain |
| Demo edition B, line 1 | a **boat** at dusk | No overlapping annotation |

Both matches occupy positions [2, 6). The uncertain letter occupies [4, 5). These offsets count Unicode code points, starting at zero and excluding the end position. The absence of a mark in B does not establish certainty. Two search hits also do not establish two independent witnesses.

## Discover literature with Exa

Try the [discovery module](packages/evidence/discover.py) offline with fictional records. No key or network is needed.

```sh
python3 -m packages.evidence.discover --demo
```

For live discovery, set `EXA_API_KEY` in your environment. Keep credentials out of command arguments and source files. This command makes one [Exa Search](https://exa.ai/docs/reference/search) request and may consume credits.

```sh
python3 -m packages.evidence.discover --live "Meroitic verbal morphology" --limit 5
```

The query asks for scholarly publications on the supplied topic. The result limit defaults to five and accepts 1–10. Use public topics only. The tool reads no local research records, follows no result links and never updates a catalog.

The JSON output marks every candidate `unverified`. Missing metadata stays null. Identical URLs appear once, but different URLs may refer to the same work. Check authorship, publication date, relevance, reuse rights and the exact page supporting a claim before treating a result as evidence.

## What the code does

- [Validation](packages/evidence/validation.py) checks record structure, provenance, and reading integrity.
- [Retrieval](packages/evidence/retrieval.py) finds exact strings in context and ranks candidate spellings by edit distance or character n-grams. Where a derived representation has an explicit mapping, the result points back to the source spans.
- [Annotation projection](packages/evidence/projection.py) reports which parts of an annotation survive an explicitly mapped transformation, including partial coverage and unmapped spans.
- [Tests](tests/test_retrieval.py) exercise overlapping matches, editorial boundaries, missing representations, and spelling scores.

The demonstration uses software fixtures. No ancient corpus, translation system, linguistic accuracy estimate, or specialist endorsement is included. Source identifiers in the fixtures belong only to the tests.

## Test another collection

A text identifier is a string, so a catalog number such as BOOK 0007 retains its zeros. The default accepts nonempty strings separated by single spaces. To require a collection-specific format, supply a trusted Python regular expression to the validator.

```python
from packages.evidence.validation import validate_record
from tests.test_retrieval import fixture, SOURCES

record = fixture("a boat at dawn")
record["text_identifier"] = "BOOK 0007"
assert validate_record(record, SOURCES, identifier_pattern=r"BOOK [0-9]{4}") == []
```

The same option is available on validate_catalog and load_catalog. Apply the collection policy before searching. Retrieval and annotation projection use the general validator. Use only trusted local catalogs and source registries, since registries can refer to other files.

## A useful first contribution

The [divider test](tests/test_divider.py) shows how to preserve two source spans after removing a divider. Try extending it to two dividers and three spans. Which uncertainty marks should a reviewer see? Supply a made-up example, the expected spans, and the test command. Please keep restricted texts and scans out of issues and pull requests.

## Project and licensing

[Hamadab interactive study](https://meroitic.davideasaf.com/) illustrates the research questions behind this software. It is a separate application with its own source credits. The test suite here uses only synthetic examples.

Code, tests and documentation are licensed under [Apache-2.0](LICENSE). The invented sample readings, source metadata and annotations in the demo and test fixtures are dedicated to the public domain under [CC0 1.0](LICENSE-CC0). This does not grant rights to any historical edition, corpus, photograph or third-party work.
