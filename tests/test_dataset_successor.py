"""Keep each dataset edit bound to its prior graph decision and its edit log."""

import hashlib

import yaml
from dataset_successor import ROOT, dataset_digest, dataset_reviews
from gtdb_successor import reviewed_bytes


def test_dataset_edits_preserve_graph_decisions_and_current_bytes():
    revisions = dataset_reviews()
    assert revisions
    for identifier, row in revisions.items():
        parent = ROOT / row["supersedes_review"]["review_file"]
        records = yaml.safe_load(parent.read_text())["records"]
        (previous,) = [item for item in records if item["id"] == identifier]
        assert previous["review_file"] == str(parent.relative_to(ROOT))
        raw = reviewed_bytes(ROOT / row["path"])
        assert hashlib.sha256(raw).hexdigest() == dataset_digest(previous)
        assert row["edges_before"] == previous.get("edges_after", [])
        doc = yaml.safe_load(raw)
        assert doc["id"] == identifier
        events = [
            event for event in doc["curation_history"] if event["action"] == "CURATE_DATASET_LINKS"
        ]
        histories = row["history_files"]
        assert events and events == doc["curation_history"][-len(events) :]
        assert events[-1]["changes"] == row["summary"]
        assert len(events) == row["curation_events_added"] == len(histories)
        assert len(set(histories)) == len(histories)
        for event, history in zip(events, histories, strict=True):
            assert event["llm_assisted"]
            receipt = yaml.safe_load((ROOT / history).read_text())
            assert receipt["target"]["path"] == row["path"]
            (edit,) = receipt["events"]
            assert edit["type"] == "EDIT"
            assert edit["summary"] == event["changes"]
