"""Transparent spelling baselines over validated records: exact keyword-in-context,
character edit distance and character n-gram overlap.

These are yardsticks, not linguistic methods. They compare code-point strings in one
declared representation (the immutable reading or one named derivative). They do not
normalize Unicode, fold case, infer word or sign boundaries, or judge relevance. Every
hit carries its record, source locator, mapping status, the source span it comes from,
and every editorial annotation overlapping that span. Scores measure spelling
similarity only; no result here is a retrieval-quality or performance claim.
"""
from collections import Counter
from copy import deepcopy

from .validation import EvidenceError, validate_record

SCOPE_NOTE = ("Spelling similarity in a declared representation only; no relevance, "
              "meaning or performance claim.")
METHODS = ("edit_distance", "char_ngram_dice")


def _representation(record, representation):
    """Return (text, mappings or None) for the reading or a named derivative."""
    reading = record["reading"]
    if representation is None:
        return reading["text"], None
    for item in record["derivatives"]:
        if item["derivative_id"] == representation:
            return item["text"], item["span_mappings"]
    return None, None


def _source_spans(span, mappings):
    """Source spans behind a representation span (identity for the reading itself).

    For a derivative, every mapping whose derived segment positively overlaps the span
    contributes its whole source segment: no finer alignment is inferred.
    """
    if mappings is None:
        return [list(span)]
    start, end = span
    spans = [list(m["source"]) for m in mappings
             if min(end, m["derived"][1]) > max(start, m["derived"][0])]
    return sorted(spans)


def _annotations(spans, annotations):
    hits = []
    for index, item in enumerate(annotations):
        a_start, a_end = item["span"]
        if any(min(a_end, s_end) > max(a_start, s_start) for s_start, s_end in spans):
            hits.append({"source_annotation_index": index, "annotation": deepcopy(item)})
    return hits


def _usable(records, source_ids, representation):
    """Validate every record first; return usable (record, text, mappings) and skips."""
    errors = []
    for record in records:
        problems = validate_record(record, source_ids)
        if problems:
            errors.append(str(record.get("record_id")) + ": " + "; ".join(problems))
    if errors:
        raise EvidenceError("Retrieval validation failed:\n" + "\n".join(errors))
    usable, skipped = [], []
    for record in records:
        if record["kind"] == "navigation" or record["reading"] is None:
            skipped.append({"record_id": record["record_id"], "reason": "no_reading"})
            continue
        text, mappings = _representation(record, representation)
        if text is None:
            skipped.append({"record_id": record["record_id"],
                            "reason": "representation_not_present"})
            continue
        usable.append((record, text, mappings))
    return usable, skipped


def _hit(record, text, mappings, span, window):
    start, end = span
    spans = _source_spans(span, mappings)
    hit = {
        "record_id": record["record_id"],
        "record_kind": record["kind"],
        "text_identifier": record["text_identifier"],
        "source_id": record["source"]["source_id"],
        "source_locator": deepcopy(record["source"]["locator"]),
        "mapping_status": record["mapping_status"],
        "reading_id": record["reading"]["reading_id"],
        "reading_version": record["reading"]["version"],
        "reading_sha256": record["reading"]["sha256"],
        "span": [start, end],
        "match": text[start:end],
        "left": text[max(0, start - window):start],
        "right": text[end:end + window],
        "source_spans": spans,
        "overlapping_annotations": _annotations(spans, record["reading"]["annotations"]),
    }
    if "fixture_notice" in record:
        hit["fixture_notice"] = record["fixture_notice"]
    return hit


def _envelope(method, parameters, representation, skipped, hits):
    return {
        "schema_version": "0.1-baseline-retrieval",
        "method": method,
        "parameters": parameters,
        "representation": representation or "reading",
        "coordinate_unit": "unicode_code_point",
        "boundaries": "zero_based_half_open",
        "scope_note": SCOPE_NOTE,
        "skipped_records": skipped,
        "hit_count": len(hits),
        "hits": hits,
    }


def kwic(records, source_ids, query, representation=None, window=20):
    """Every exact occurrence of query, overlapping ones included, in record order."""
    if not isinstance(query, str) or not query:
        raise EvidenceError("kwic requires a nonempty query string")
    if not isinstance(window, int) or isinstance(window, bool) or window < 0:
        raise EvidenceError("window must be a non-negative integer")
    usable, skipped = _usable(records, source_ids, representation)
    hits = []
    for record, text, mappings in usable:
        start = text.find(query)
        while start != -1:
            hits.append(_hit(record, text, mappings, (start, start + len(query)), window))
            start = text.find(query, start + 1)
    return _envelope("exact_kwic", {"query": query, "window": window},
                     representation, skipped, hits)


def segment_units(text, separators):
    """Maximal runs of non-separator code points, as [start, end) spans.

    The separators are a caller declaration for this run (for example the printed
    word divider), not scholarly segmentation; they are reported with every result.
    """
    units, start = [], None
    for index, char in enumerate(text):
        if char in separators:
            if start is not None:
                units.append((start, index))
                start = None
        elif start is None:
            start = index
    if start is not None:
        units.append((start, len(text)))
    return units


def edit_distance(a, b):
    """Levenshtein distance over code points (insert, delete, substitute; cost 1)."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1,
                               previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def char_ngrams(text, n, pad="\u0002"):
    """Multiset of overlapping code-point n-grams, with one boundary pad each side."""
    padded = pad + text + pad
    return Counter(padded[i:i + n] for i in range(len(padded) - n + 1))


def ngram_dice(a, b, n):
    """Dice coefficient of two n-gram multisets, in [0, 1]."""
    grams_a, grams_b = char_ngrams(a, n), char_ngrams(b, n)
    total = sum(grams_a.values()) + sum(grams_b.values())
    return 2 * sum((grams_a & grams_b).values()) / total if total else 0.0


def rank_units(records, source_ids, query, method, separators, representation=None,
               top_k=10, n=2, window=20):
    """Rank declared units by spelling similarity to query; ties break by record order
    then position, so runs are repeatable. Returns at most top_k hits."""
    if method not in METHODS:
        raise EvidenceError("method must be one of " + ", ".join(METHODS))
    if not isinstance(query, str) or not query:
        raise EvidenceError("rank_units requires a nonempty query string")
    if not isinstance(separators, str) or not separators:
        raise EvidenceError("separators must be a nonempty string of declared characters")
    for name, value, low in (("top_k", top_k, 1), ("n", n, 1), ("window", window, 0)):
        if not isinstance(value, int) or isinstance(value, bool) or value < low:
            raise EvidenceError(name + " must be an integer >= " + str(low))
    usable, skipped = _usable(records, source_ids, representation)
    scored = []
    for order, (record, text, mappings) in enumerate(usable):
        for start, end in segment_units(text, separators):
            unit = text[start:end]
            if method == "edit_distance":
                score = edit_distance(query, unit)
                key = (score, order, start)
            else:
                score = round(ngram_dice(query, unit, n), 6)
                key = (-score, order, start)
            scored.append((key, score, record, text, mappings, (start, end)))
    scored.sort(key=lambda item: item[0])
    hits = []
    for rank, (_, score, record, text, mappings, span) in enumerate(scored[:top_k], 1):
        hit = _hit(record, text, mappings, span, window)
        hit["rank"] = rank
        hit["score"] = score
        hits.append(hit)
    parameters = {"query": query, "separators": list(separators), "top_k": top_k,
                  "window": window, "candidate_units": len(scored),
                  "score_direction": "lower_is_closer" if method == "edit_distance"
                  else "higher_is_closer"}
    if method == "char_ngram_dice":
        parameters["n"] = n
    return _envelope(method, parameters, representation, skipped, hits)
