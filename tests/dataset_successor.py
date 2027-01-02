"""Follow an explicit resource-only successor of a historical graph review."""

from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def dataset_reviews():
    reviews = {}
    folder = ROOT / "reports/causal_graph_review/decisions"
    ledgers = sorted(folder.glob("20270101-dataset-links-*.yaml"))
    ledgers.extend(sorted(folder.glob("20270102-publication-*.yaml")))
    for path in ledgers:
        ledger = yaml.safe_load(path.read_text())
        assert ledger["independent_approval"] is False
        for row in ledger["records"]:
            assert row["review_file"] == str(path.relative_to(ROOT))
            assert row["id"] not in reviews
            reviews[row["id"]] = row
    return reviews


def dataset_digest(previous):
    """Keep the original digest check for every record outside this correction."""
    current = dataset_reviews().get(previous["id"])
    if current is None:
        return previous["record_sha256"]
    assert current["path"] == previous["path"]
    assert current["supersedes_review"] == {
        "review_file": previous["review_file"],
        "record_sha256": previous["record_sha256"],
    }
    assert current["original_sha256"] == previous["record_sha256"]
    for key in ("status", "node_decisions", "edges_after", "references"):
        assert current.get(key) == previous.get(key)
    return current["record_sha256"]
