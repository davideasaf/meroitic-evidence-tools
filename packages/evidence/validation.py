"""Validate evidence provenance without inventing missing readings or meanings."""
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


DEFAULT_IDENTIFIER = r"[^\s]+(?: [^\s]+)*"


class EvidenceError(ValueError):
    """An evidence file or record violates the project contract."""


def _string(value):
    return isinstance(value, str) and bool(value.strip())


def _span(span, length):
    return (isinstance(span, list) and len(span) == 2
            and all(type(n) is int for n in span)
            and 0 <= span[0] < span[1] <= length)


def _alternate_location_errors(record, source_ids, identifier_pattern):
    """Check declared alternate pointers without adjudicating their contents."""
    if "alternate_source_locations" not in record:
        return []
    locations = record["alternate_source_locations"]
    if not isinstance(locations, list):
        return ["alternate_source_locations must be a list"]
    errors = []
    primary = record.get("source")
    primary = primary if isinstance(primary, dict) else {}
    primary_locator = primary.get("locator")
    primary_locator = primary_locator if isinstance(primary_locator, dict) else {}
    for index, location in enumerate(locations):
        prefix = f"alternate_source_locations[{index}]: "

        def require(condition, message):
            if not condition:
                errors.append(prefix + message)

        if not isinstance(location, dict):
            errors.append(prefix + "location must be an object")
            continue
        for key in ("source_id", "article_source_id"):
            sid = location.get(key)
            require(_string(sid) and sid in source_ids, key + " must be a known source ID")
        require(location.get("article_source_id") == primary.get("source_id"),
                "article_source_id must equal the primary source_id")
        url = location.get("url")
        absolute_http = False
        if _string(url):
            try:
                parsed = urlsplit(url)
                absolute_http = parsed.scheme in {"http", "https"} and bool(parsed.netloc)
            except ValueError:
                pass
        require(absolute_http, "url must be absolute HTTP(S)")
        digest = location.get("snapshot_sha256")
        require(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest) is not None,
                "snapshot_sha256 must be 64 lowercase hexadecimal characters")
        require(_string(location.get("review_scope")), "review_scope must be nonempty")
        locator = location.get("locator")
        require(isinstance(locator, dict), "locator must be an object")
        if not isinstance(locator, dict):
            continue
        for key in ("table", "printed_page", "text_identifier", "inscription_lines"):
            require(_string(locator.get(key)), "locator." + key + " must be a nonempty string")
        page = locator.get("viewer_page_one_based")
        require(type(page) is int and page > 0,
                "locator.viewer_page_one_based must be a positive integer, not a boolean")
        identifier = locator.get("text_identifier")
        require(_string(identifier) and re.fullmatch(identifier_pattern, identifier) is not None,
                "locator.text_identifier must match the identifier pattern")
        if record.get("text_identifier") is not None:
            require(identifier == record["text_identifier"],
                    "locator.text_identifier must match the primary text_identifier")
        for key in ("table", "inscription_lines"):
            if key in primary_locator:
                require(locator.get(key) == primary_locator[key],
                        "locator." + key + " must match the primary locator")
    return errors


def validate_record(record, source_ids, *, identifier_pattern=DEFAULT_IDENTIFIER):
    errors = []

    def require(condition, message):
        if not condition:
            errors.append(message)

    if not isinstance(record, dict):
        return ["record must be an object"]
    required = {"schema_version", "record_id", "kind", "text_identifier", "source",
                "mapping_status", "rights", "reading", "derivatives",
                "provenance", "evaluation", "review"}
    require(required <= record.keys(), "missing fields: " + ", ".join(sorted(required-record.keys())))
    rid = record.get("record_id")
    require(_string(rid) and re.fullmatch(r"[A-Z0-9][A-Z0-9._-]*", rid) is not None,
            "record_id must be a stable uppercase identifier")
    require(record.get("schema_version") == "0.1", "unsupported schema_version")
    kind = record.get("kind")
    require(kind in ("navigation", "reading", "technical_fixture"), "unsupported record kind")
    require(record.get("mapping_status") in ("candidate", "edition_linked", "expert_reviewed"),
            "mapping_status must retain its review level")
    identifier = record.get("text_identifier")
    require(identifier is None or (_string(identifier) and
            re.fullmatch(identifier_pattern, identifier) is not None),
            "text_identifier must be null or match the identifier pattern")
    source = record.get("source")
    require(isinstance(source, dict), "source must be an object")
    if isinstance(source, dict):
        require(_string(source.get("source_id")) and source.get("source_id") in source_ids, "source_id is not in the source register")
        url = source.get("url")
        require(_string(url) and urlsplit(url).scheme in {"http", "https"}
                and bool(urlsplit(url).netloc), "source URL must be absolute HTTP(S)")
        locator = source.get("locator")
        require(isinstance(locator, dict) and
                any(_string(v) for v in locator.values()), "source locator is required")
        digest = source.get("snapshot_sha256")
        require(digest is None or (isinstance(digest, str) and
                re.fullmatch(r"[0-9a-f]{64}", digest) is not None), "invalid source snapshot hash")
        require(_string(source.get("checked_date_utc")), "source check date is required")
    errors.extend(_alternate_location_errors(record, source_ids, identifier_pattern))
    review = record.get("review")
    require(isinstance(review, dict) and _string(review.get("status"))
            and _string(review.get("scope")), "review status and scope are required")
    if kind == "technical_fixture":
        require(record.get("fixture_notice") == "technical_test_only_not_ancient_evidence",
                "technical fixtures must be explicitly excluded from ancient evidence")

    reading = record.get("reading")
    rights = record.get("rights")
    require(isinstance(rights, dict), "rights must be an object")
    if isinstance(rights, dict):
        require(rights.get("local_text_processing") in ("permitted", "not_assessed", "not_permitted"),
                "local_text_processing rights status is required")
    if kind == "navigation":
        require(reading is None, "navigation records cannot contain a transcription")
    elif kind in ("reading", "technical_fixture"):
        require(isinstance(reading, dict), "reading records require a reading object")
    if reading is not None and isinstance(reading, dict):
        require(isinstance(rights, dict) and rights.get("local_text_processing") == "permitted"
                and _string(rights.get("permission_reference")),
                "text processing requires an explicit permission reference")
        text = reading.get("text")
        require(_string(text), "reading text must be nonempty")
        require(_string(reading.get("reading_id")) and _string(reading.get("version")),
                "reading_id and version are required")
        require(reading.get("coordinate_unit") == "unicode_code_point"
                and reading.get("boundaries") == "zero_based_half_open",
                "reading coordinates must be Unicode code points with zero-based half-open spans")
        if isinstance(text, str):
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            require(reading.get("sha256") == digest, "reading SHA-256 does not match its text")
            annotations = reading.get("annotations")
            require(isinstance(annotations, list), "annotations must be a list")
            if isinstance(annotations, list):
                for i, item in enumerate(annotations):
                    require(isinstance(item, dict) and item.get("kind") in ("uncertain", "restored", "other")
                            and _span(item.get("span"), len(text)),
                            "invalid reading annotation at index " + str(i))

    derivatives = record.get("derivatives")
    require(isinstance(derivatives, list), "derivatives must be a list")
    if isinstance(derivatives, list):
        derivative_ids = set()
        for i, item in enumerate(derivatives):
            if not isinstance(item, dict) or not isinstance(reading, dict):
                errors.append("derivatives require a source reading and objects")
                continue
            did = item.get("derivative_id")
            require(_string(did) and did not in derivative_ids, "derivative_id must be unique")
            if isinstance(did, str):
                derivative_ids.add(did)
            require(_string(item.get("transformation")), "derivative transformation is required")
            require(item.get("source_reading_sha256") == reading.get("sha256"),
                    "derivative is linked to the wrong immutable reading")
            text = item.get("text")
            mappings = item.get("span_mappings")
            require(isinstance(text, str) and isinstance(mappings, list),
                    "derivative text and span_mappings are required")
            if not isinstance(text, str) or not isinstance(mappings, list):
                continue
            cursor = 0
            source_text = reading.get("text")
            if not isinstance(source_text, str):
                continue
            for mapping in mappings:
                if not isinstance(mapping, dict):
                    errors.append("span mapping must be an object")
                    continue
                dspan, sspan = mapping.get("derived"), mapping.get("source")
                valid = _span(dspan, len(text)) and _span(sspan, len(source_text))
                require(valid, "span mapping is outside its reading")
                if valid:
                    require(dspan[0] == cursor, "derived mappings must cover each output code point once in order")
                    cursor = dspan[1]
            require(cursor == len(text), "derivative contains unmapped code points")

    lineage = record.get("provenance")
    require(isinstance(lineage, dict), "provenance must be an object")
    if isinstance(lineage, dict):
        synthetic = lineage.get("is_synthetic")
        require(type(synthetic) is bool, "is_synthetic must be boolean")
        for key in ("parent_record_ids", "donor_record_ids", "donor_inventory_versions"):
            value = lineage.get(key)
            require(isinstance(value, list) and all(_string(v) for v in value)
                    and len(set(value)) == len(value), key + " must contain unique strings")
        if synthetic is True:
            require(bool(lineage.get("parent_record_ids")) and _string(lineage.get("transformation")),
                    "synthetic records require parent IDs and a transformation")
            if lineage.get("transformation") == "name_substitution":
                require(bool(lineage.get("donor_record_ids")) and
                        bool(lineage.get("donor_inventory_versions")),
                        "name substitution requires donor IDs and inventory versions")
        elif synthetic is False:
            require(not lineage.get("parent_record_ids") and not lineage.get("donor_record_ids")
                    and not lineage.get("donor_inventory_versions") and lineage.get("transformation") is None,
                    "nonsynthetic records cannot silently carry synthetic ancestry")

    evaluation = record.get("evaluation")
    require(isinstance(evaluation, dict), "evaluation must be an object")
    if isinstance(evaluation, dict):
        split = evaluation.get("split")
        require(split in (None, "train", "development", "test"), "invalid evaluation split")
        group = evaluation.get("independence_group_id")
        require(group is None or _string(group), "invalid independence group")
        if split is not None:
            require(_string(group), "assigned split requires an independence group")
            require(kind != "navigation" and record.get("mapping_status") != "candidate",
                    "candidate/navigation records cannot enter evaluation")
            if isinstance(lineage, dict) and lineage.get("is_synthetic") is True:
                require(split == "train", "development and test records must be unaugmented")
    return errors


def validate_catalog(records, source_ids, *, identifier_pattern=DEFAULT_IDENTIFIER):
    errors = []
    by_id = {}
    for i, record in enumerate(records):
        problems = validate_record(record, source_ids, identifier_pattern=identifier_pattern)
        errors.extend("record " + str(i+1) + ": " + e for e in problems)
        if isinstance(record, dict) and isinstance(record.get("record_id"), str):
            rid = record["record_id"]
            if rid in by_id:
                errors.append("duplicate record_id: " + rid)
            by_id[rid] = record
    if errors:
        return errors
    groups = {}
    graph = {}
    for rid, record in by_id.items():
        evaluation = record["evaluation"]
        group, split = evaluation.get("independence_group_id"), evaluation.get("split")
        if group and split:
            if group in groups and groups[group] != split:
                errors.append("independence group crosses splits: " + group)
            groups[group] = split
        lineage = record["provenance"]
        inputs = lineage["parent_record_ids"] + lineage["donor_record_ids"]
        graph[rid] = inputs
        for contributor in inputs:
            if contributor not in by_id:
                errors.append(rid + ": unknown lineage contributor " + contributor)
            else:
                contributor_eval = by_id[contributor]["evaluation"]
                if split and contributor_eval.get("split") != split:
                    errors.append(rid + ": lineage contributor crosses split " + contributor)
                if (split and contributor in lineage["parent_record_ids"]
                        and contributor_eval.get("independence_group_id") != group):
                    errors.append(rid + ": synthetic record must retain its parent independence group")
    visiting, visited = set(), set()

    def visit(rid):
        if rid in visiting:
            errors.append("lineage cycle at " + rid)
            return
        if rid in visited or rid not in graph:
            return
        visiting.add(rid)
        for parent in graph[rid]:
            visit(parent)
        visiting.remove(rid)
        visited.add(rid)

    for rid in graph:
        visit(rid)
    return errors



def load_source_ids(path, seen=None):
    """Read an additive local registry while preserving the immutable base IDs."""
    path = Path(path).resolve()
    seen = set() if seen is None else seen
    if path in seen:
        raise EvidenceError("Source registry inheritance cycle: " + str(path))
    seen.add(path)
    document = json.loads(path.read_text(encoding="utf-8"))
    rows = document["sources"]
    ids = [row["id"] for row in rows]
    if not all(isinstance(sid, str) and sid for sid in ids) or len(ids) != len(set(ids)):
        raise EvidenceError("Invalid or duplicate source IDs in " + str(path))
    current = set(ids)
    base = document.get("extends")
    if base is not None:
        if not isinstance(base, str) or not base:
            raise EvidenceError("Invalid source registry extends path")
        inherited = load_source_ids(path.parent / base, seen)
        if inherited & current:
            raise EvidenceError("An extension attempts to replace an inherited source ID")
        current |= inherited
    return current

def load_catalog(path, source_ids, *, identifier_pattern=DEFAULT_IDENTIFIER):
    path = Path(path)
    records = []
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise EvidenceError(f"{path}: invalid JSON on line {number}: {exc.msg}") from exc
    errors = validate_catalog(records, source_ids, identifier_pattern=identifier_pattern)
    if errors:
        raise EvidenceError("\n".join(errors))
    return records
