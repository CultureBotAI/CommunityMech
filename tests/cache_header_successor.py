"""Follow the header-only successors without rewriting a review or its input hash."""

import json
import re
import subprocess
from pathlib import Path

import yaml
from historical_cache import assert_cache_digest
from m5_review_successor import digest, read_artifact

BASE = "d57b4de6d4eb7d4c9a7b2bc8ebb5660c965b32ec"
PROVENANCE = "reports/cache-headers-20270101/successor-provenance.json"


def corrections():
    data = json.loads((Path(__file__).resolve().parents[1] / PROVENANCE).read_bytes())
    assert data["source_baseline"] == BASE and data["independent_approval"] is False
    return data["cache_corrections"]


def source_bytes(raw, field):
    """Remove just the corrected field. Include both sides of a TXT section label."""
    if field == "section":
        pattern = rb"^===== (?:OPEN-ACCESS FULL TEXT|SELECTED OPEN-ACCESS FULL-TEXT EXCERPTS) \("
        assert len(re.findall(pattern, raw, re.M)) == 1
        return re.sub(pattern, b"(", raw, flags=re.M)
    if field == "Source":
        pattern = rb"^Source: (?:mBio|PLOS Biology), 2023\.$"
        assert len(re.findall(pattern, raw, re.M)) == 1
        return re.sub(pattern, b"", raw, flags=re.M)
    assert field in {"content_type", "authors"} and raw.startswith(b"---\n")
    header, end, body = raw.partition(b"\n---\n")
    assert end
    pattern = rb"^content_type: \w+$" if field == "content_type" else rb"^authors:(?:\n- [^\n]+)+"
    assert len(re.findall(pattern, header, re.M)) == 1
    return re.sub(pattern, b"", header, flags=re.M) + end + body


def check_receipt(root, path, row, expected, current):
    receipt = yaml.safe_load(read_artifact(root, row["receipt"]))
    assert receipt["target"]["path"] == path
    (event,) = receipt["events"]
    assert event["type"] == "EDIT" and event["outcome"] == "changed"
    assert expected in event["details"] and digest(current) in event["details"]


def before_licence_edit(root, path, row, previous, current):
    """Verify the version notes, then replay the first header correction from main."""
    successor = json.loads((root / PROVENANCE).with_name("licence-successor.json").read_bytes())
    assert successor["path"] == path
    assert successor["original_sha256"] == row["current_sha256"]
    assert digest(current) == successor["current_sha256"]
    header, body = current.split(b"\n---\n", 1)
    assert digest(body) == successor["article_body_sha256"] == row["article_body_sha256"]
    check_receipt(root, path, successor, row["current_sha256"], current)

    first = previous.replace(
        b"content_type: full_text_html\n",
        b"content_type: abstract_with_selected_author_manuscript_excerpts\n",
        1,
    )
    first_header = first.split(b"\n---\n", 1)[0]
    assert (
        header.split(b"\nprovider_lookup_note:", 1)[0]
        == first_header.split(b"\nfull_text_provider:", 1)[0]
    )
    return first


def reviewed_cache(root, path, expected, *, current=None):
    """Return review-time bytes only after verifying the entire chain to the live file."""
    row = corrections().get(path)
    if row is None:
        return assert_cache_digest(root, path, expected, current=current)
    current = (root / path).read_bytes() if current is None else current
    previous = subprocess.check_output(["git", "show", f"{BASE}:{path}"], cwd=root)
    assert digest(previous) == expected == row["original_sha256"], path
    if path == "references_cache/PMID_32855308.md":
        current = before_licence_edit(root, path, row, previous, current)
    field = row["allowed_header_change"]
    assert source_bytes(previous, field) == source_bytes(current, field), path
    body = (
        previous.split(b"\n---\n", 1)[1]
        if previous.startswith(b"---\n")
        else source_bytes(previous, field)
    )
    assert digest(body) == row["article_body_sha256"], path
    assert digest(current) == row["current_sha256"] != expected, path
    check_receipt(root, path, row, expected, current)
    return previous
