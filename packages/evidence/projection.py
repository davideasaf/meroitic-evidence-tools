"""Project explicit annotations conservatively through validated span mappings."""
from copy import deepcopy

from .validation import EvidenceError, validate_record


def _uncovered(span, intersections):
    """Subtract the union of clipped source intersections from one annotation."""
    cursor, end = span
    uncovered = []
    for start, stop in sorted(intersections):
        if cursor < start:
            uncovered.append([cursor, start])
        cursor = max(cursor, stop)
    if cursor < end:
        uncovered.append([cursor, end])
    return uncovered


def project_annotations(record, source_ids, derivative_id):
    """Return provenance metadata; do not normalize text or infer sign boundaries.

    Every mapping segment with a positive source overlap contributes its entire
    derived span, even for equal-length groups. The mapping supplies no finer
    character alignment. Coverage statuses describe source-span coverage only.
    Record validation checks structure and declared use; catalog lineage/splits
    and assessment of actual permission are separate responsibilities.
    """
    errors = validate_record(record, source_ids)
    if errors:
        raise EvidenceError("Annotation projection validation failed:\n" + "\n".join(errors))
    if record["kind"] == "navigation" or record["reading"] is None:
        raise EvidenceError("Annotation projection requires a source reading, not navigation")
    target = next((item for item in record["derivatives"]
                   if item["derivative_id"] == derivative_id), None)
    if target is None:
        raise EvidenceError("Unknown derivative_id: " + str(derivative_id))

    projections = []
    reading = record["reading"]
    for index, annotation in enumerate(reading["annotations"]):
        raw_start, raw_end = annotation["span"]
        segments = []
        intersections = []
        for mapping_index, mapping in enumerate(target["span_mappings"]):
            start = max(raw_start, mapping["source"][0])
            end = min(raw_end, mapping["source"][1])
            if start >= end:
                continue
            intersections.append([start, end])
            segments.append({
                "mapping_index": mapping_index,
                "source_mapping_span": list(mapping["source"]),
                "derived_span": list(mapping["derived"]),
                "source_intersection_span": [start, end],
            })
        uncovered = _uncovered(annotation["span"], intersections)
        status = ("no_mapped_output" if not segments else
                  "partially_mapped" if uncovered else "fully_mapped")
        projections.append({
            "source_annotation_index": index,
            "source_annotation": deepcopy(annotation),
            "kind": annotation["kind"],
            "raw_span": list(annotation["span"]),
            "output_segments": segments,
            "uncovered_source_spans": uncovered,
            "status": status,
        })

    result = {
        "schema_version": "0.1-annotation-projection",
        "record_id": record["record_id"],
        "record_kind": record["kind"],
        "mapping_status": record["mapping_status"],
        "source_id": record["source"]["source_id"],
        "source_reading": {key: reading[key] for key in ("reading_id", "version", "sha256")},
        "derivative_id": target["derivative_id"],
        "coordinate_unit": "unicode_code_point",
        "boundaries": "zero_based_half_open",
        "projection_rule": "Entire derived mapping segments with strictly positive source-span overlap; no within-segment character alignment is inferred.",
        "status_scope": "Source annotation span coverage only; absence of mapped output has no inferred cause or linguistic interpretation.",
        "annotations": projections,
    }
    if "fixture_notice" in record:
        result["fixture_notice"] = deepcopy(record["fixture_notice"])
    return result
