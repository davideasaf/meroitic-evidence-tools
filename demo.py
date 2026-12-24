"""Compare two made-up English readings. No historical text or network required."""
from packages.evidence.retrieval import kwic
from tests.test_retrieval import fixture, SOURCES


def main():
    a = fixture("a boat at dawn", "FIXTURE-A", [{"kind": "uncertain", "span": [4, 5]}])
    b = fixture("a boat at dusk", "FIXTURE-B")
    for record, page in [(a, "A"), (b, "B")]:
        record["source"]["locator"]["section"] = f"Demo edition {page}, line 1"

    print("Fictional English test data. Query: boat")
    for hit in kwic([a, b], SOURCES, "boat")["hits"]:
        print(hit["source_locator"]["section"], " | ", hit["left"] + "[" +
              hit["match"] + "]" + hit["right"], sep="")
        print("  Source span:", hit["source_spans"])
        notes = hit["overlapping_annotations"]
        if notes:
            print("  Editorial annotation:", notes[0]["annotation"])
        else:
            print("  No overlapping annotation recorded.")


if __name__ == "__main__":
    main()
