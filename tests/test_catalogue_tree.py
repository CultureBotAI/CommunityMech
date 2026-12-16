"""The published tree preserves native record identity, categories and links."""

import json
import re
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_tree_agrees_with_the_catalogue():
    site = ROOT / "docs"
    html = (site / "tree.html").read_text(encoding="utf-8")
    match = re.search(r'<script id="tree-records" type="application/json">(.*?)</script>', html, re.S)
    assert match
    rows = json.loads(match[1])
    indexed = {row["id"]: row for row in rows}
    assert len(indexed) == len(rows)
    sources = set()
    for source in (ROOT / "kb/communities").glob("*.yaml"):
        record = yaml.load(source.read_bytes(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
        identifier = record["id"]
        assert identifier not in sources
        sources.add(identifier)
        row = indexed[identifier]
        assert row["label"] == record["name"]
        assert row["categories"] == [record.get("community_category") or "Unassigned category"]
        assert (site / row["url"]).is_file()
    assert sources == indexed.keys()
