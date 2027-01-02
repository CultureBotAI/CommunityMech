"""Follow an explicit resource-only successor of a historical graph review."""

from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def dataset_chains():
    """Read the dated decisions in order. Each later row must name the preceding one."""
    reviews = {}
    folder = ROOT / "reports/causal_graph_review/decisions"
    ledgers = sorted(folder.glob("20270101-dataset-links-*.yaml"))
    ledgers.extend(sorted(folder.glob("20270102-publication-*.yaml")))
    ledgers.append(folder / "20270102-resource-copyedit-chk0059.yaml")
    for path in ledgers:
        ledger = yaml.safe_load(path.read_text())
        assert ledger["independent_approval"] is False
        for row in ledger["records"]:
            assert row["review_file"] == str(path.relative_to(ROOT))
            chain = reviews.setdefault(row["id"], [])
            if chain:
                assert row["supersedes_review"]["review_file"] == chain[-1]["review_file"]
            chain.append(row)
    return reviews


def dataset_reviews():
    return {key: chain[-1] for key, chain in dataset_chains().items()}


def dataset_digest(previous):
    """Verify every hop starting at the historical review, or keep its digest unchanged."""
    for current in dataset_chains().get(previous["id"], []):
        assert current["path"] == previous["path"]
        assert current["supersedes_review"] == {
            "review_file": previous["review_file"],
            "record_sha256": previous["record_sha256"],
        }
        assert current["original_sha256"] == previous["record_sha256"]
        for key in ("status", "node_decisions", "edges_after", "references"):
            assert current.get(key) == previous.get(key)
        assert current["edges_before"] == previous.get("edges_after", [])
        previous = current
    return previous["record_sha256"]
