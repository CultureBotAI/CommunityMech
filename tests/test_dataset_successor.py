"""Keep each dataset edit bound to its prior graph decision and its edit log."""

import hashlib
from pathlib import Path

import yaml
from dataset_successor import ROOT, dataset_chains, dataset_digest, dataset_reviews
from gtdb_successor import reviewed_bytes


def test_dataset_edits_preserve_graph_decisions_and_current_bytes():
    revisions = dataset_chains()
    assert revisions
    for identifier, chain in revisions.items():
        row = chain[0]
        parent = ROOT / row["supersedes_review"]["review_file"]
        records = yaml.safe_load(parent.read_text())["records"]
        (previous,) = [item for item in records if item["id"] == identifier]
        assert previous["review_file"] == str(parent.relative_to(ROOT))
        raw = reviewed_bytes(ROOT / row["path"])
        assert hashlib.sha256(raw).hexdigest() == dataset_digest(previous)
        doc = yaml.safe_load(raw)
        assert doc["id"] == identifier
        events = [
            event for event in doc["curation_history"] if event["action"] == "CURATE_DATASET_LINKS"
        ]
        histories = [file for decision in chain for file in decision["history_files"]]
        assert events and events == doc["curation_history"][-len(events) :]
        assert len(events) == len(histories) == len(set(histories))
        offset = 0
        for decision in chain:
            count = decision["curation_events_added"]
            assert count == len(decision["history_files"]) > 0
            offset += count
            assert events[offset - 1]["changes"] == decision["summary"]
        for event, history in zip(events, histories, strict=True):
            assert event["llm_assisted"]
            receipt = yaml.safe_load((ROOT / history).read_text())
            assert receipt["target"]["path"] == row["path"]
            (edit,) = receipt["events"]
            assert edit["type"] == "EDIT"
            assert edit["summary"] == event["changes"]


def test_publication_successors_separate_papers_from_data():
    for row in dataset_reviews().values():
        if not Path(row["review_file"]).name.startswith("20270102-publication-"):
            continue
        doc = yaml.safe_load((ROOT / row["path"]).read_bytes())
        papers = [
            item
            for item in doc["external_resources"]
            if item["resource_id"].startswith(("PMID:", "doi:"))
        ]
        assert papers
        assert len({p["resource_id"] for p in papers}) == len(papers)
        for paper in papers:
            assert paper["resource_id"] in {e["reference"] for e in paper["evidence"]}
        for data in doc.get("associated_datasets", []):
            assert not data["accession"].startswith(("PMID:", "PMID-", "doi:"))


def test_cembio_deposit_and_papers_are_distinct_from_model_evidence():
    row = dataset_reviews()["CommunityMech:000159"]
    doc = yaml.safe_load((ROOT / row["path"]).read_bytes())
    datasets = {item["accession"]: item["evidence"] for item in doc["associated_datasets"]}
    resources = {item["resource_id"]: item["evidence"] for item in doc["external_resources"]}
    assert datasets["PRJEB37895"][0]["evidence_source"] == "OTHER"
    assert datasets["10.25387/g3.12580454"][1]["evidence_source"] == "COMPUTATIONAL"
    for ref in ("PMID:32669368", "PMID:38228683"):
        assert resources[ref][0]["evidence_source"] == "OTHER"


def test_genome_project_and_chromosome_cite_the_same_identification():
    row = dataset_reviews()["CommunityMech:000158"]
    doc = yaml.safe_load((ROOT / row["path"]).read_bytes())
    evidence = {d["accession"]: d["evidence"][0] for d in doc["associated_datasets"]}
    project, chromosome = evidence["PRJNA29071"], evidence["CP001107.1"]
    assert project["snippet"] == chromosome["snippet"]
    assert project["evidence_source"] == chromosome["evidence_source"] == "OTHER"


def test_anammox_article_title_is_bibliographic():
    row = dataset_reviews()["CommunityMech:000146"]
    doc = yaml.safe_load((ROOT / row["path"]).read_bytes())
    paper = next(
        item
        for item in doc["external_resources"]
        if item["resource_id"] == "doi:10.1038/ncomms15416"
    )
    assert paper["evidence"][0]["evidence_source"] == "OTHER"
    assert any(
        event["evidence_source"] == "COMPUTATIONAL"
        for edge in doc["ecological_interactions"]
        for event in edge.get("evidence", [])
    )
