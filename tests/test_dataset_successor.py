"""Keep each dataset edit bound to its prior graph decision and its edit log."""

import hashlib

import yaml
from dataset_successor import ROOT, dataset_digest, dataset_reviews
from gtdb_successor import reviewed_bytes


def before_avena_summary(raw, previous):
    """Check the #2303 decision and undo only its summary edit and log entry."""
    ledger = ROOT / "reports/causal_graph_review/decisions/20270102-avena-host-summary.yaml"
    (row,) = yaml.safe_load(ledger.read_text())["records"]
    assert row["review_file"] == str(ledger.relative_to(ROOT))
    assert row["record_sha256"] == hashlib.sha256(raw).hexdigest()
    assert row["supersedes_review"] == {
        key: previous[key] for key in ("review_file", "record_sha256")
    }
    for key in ("id", "path", "status", "node_decisions", "edges_after", "references"):
        assert row[key] == previous[key]
    (history,) = row["history_files"]
    receipt = yaml.safe_load((ROOT / history).read_text())
    event = yaml.safe_load(raw)["curation_history"][-1]
    assert event["action"] == "CORRECT_HOST_SUMMARY"
    assert event["changes"] == row["summary"] == receipt["events"][0]["summary"]
    assert event["timestamp"] == receipt["session"]["timestamp"]
    end = yaml.safe_dump([event], sort_keys=False, allow_unicode=True, width=110).encode()
    assert raw.endswith(end)
    start = raw.index(b"  turnover of plant-derived carbon in soil.")
    stop = raw.index(b"  Heavily 13C-labeled bacterial genes", start)
    original = (
        b"  turnover of plant-derived carbon in soil. CRISPR spacer targeting linked one\n"
        b"  phage to a Burkholderiales host predicted to be a plant pathogen and another\n"
        b"  to a Catenulispora sp. predicted to be a plant growth-promoting bacterium.\n"
    )
    return raw[:start] + original + raw[stop : -len(end)]


def test_dataset_edits_preserve_graph_decisions_and_current_bytes():
    revisions = dataset_reviews()
    assert revisions
    for identifier, row in revisions.items():
        parent = ROOT / row["supersedes_review"]["review_file"]
        records = yaml.safe_load(parent.read_text())["records"]
        (previous,) = [item for item in records if item["id"] == identifier]
        assert previous["review_file"] == str(parent.relative_to(ROOT))
        raw = reviewed_bytes(ROOT / row["path"])
        if identifier == "CommunityMech:000236":
            raw = before_avena_summary(raw, row)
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
