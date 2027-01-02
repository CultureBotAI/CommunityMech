"""A provenance-only successor preserves its immediate predecessor's graph decision."""

import re
from hashlib import sha256

import pytest
import yaml
from gtdb_successor import LEDGER, ROOT, before_correction, gtdb_reviews, reviewed_bytes
from m5_review_successor import PROVENANCE, current_record_sha256


def test_gtdb_changes_follow_the_current_review_and_preserve_its_scope():
    rows = gtdb_reviews()
    assert len(rows) == 25
    assert sum(len(row["mapping_indices"]) for row in rows.values()) == 56
    for path, row in rows.items():
        assert row["review_file"] == str(LEDGER.relative_to(ROOT))
        assert "No new scientific review" in row["scope"]
        assert row["curation_events_added"] == 1
        link = row["supersedes_review"]
        parent = yaml.safe_load((ROOT / link["review_file"]).read_bytes())
        (prior,) = [r for r in parent["records"] if r["id"] == row["id"]]
        assert link == {key: prior[key] for key in ("review_file", "record_sha256")}
        for key in ("path", "status", "node_decisions", "edges_after", "references"):
            assert row[key] == prior[key]
        assert row["edges_before"] == prior["edges_after"]
        assert sha256(reviewed_bytes(ROOT / path)).hexdigest() == prior["record_sha256"]


def test_an_altered_genome_count_fails_even_if_the_new_digest_is_recomputed():
    for path, row in gtdb_reviews().items():
        raw = (ROOT / path).read_bytes()
        before_correction(raw, row)
        changed, count = re.subn(
            rb"(?m)^( +total_genomes: )(\d+)$",
            lambda m: m[1] + str(int(m[2]) + 1).encode(),
            raw,
            count=1,
        )
        assert count == 1 and changed != raw
        with pytest.raises(AssertionError, match="current digest"):
            before_correction(changed, row)
        repinned = {**row, "record_sha256": sha256(changed).hexdigest()}
        with pytest.raises(AssertionError, match="predecessor digest"):
            before_correction(changed, repinned)


@pytest.mark.parametrize(
    "batch, expected",
    [(23, ["CommunityMech:000195"]), (141, ["CommunityMech:000515", "CommunityMech:000516"])],
)
def test_index_uses_the_existing_m5_receipts(batch, expected):
    path = LEDGER.parent / f"20270101-batch{batch}-m5-provenance.yaml"
    ledger = yaml.safe_load(path.read_text())
    assert ledger["review_mode"] == "existing_m5_receipt"
    assert ledger["scientific_review"] is False and ledger["independent_approval"] is False
    rows = ledger["records"]
    assert sorted(row["id"] for row in rows) == expected
    for row in rows:
        assert row["provenance"] == PROVENANCE
        link = row["supersedes_review"]
        ledger_path = ROOT / link["review_file"]
        parent = yaml.safe_load(ledger_path.read_text())
        (prior,) = [r for r in parent["records"] if r["id"] == row["id"]]
        assert link == {key: prior[key] for key in ("review_file", "record_sha256")}
        assert row["original_sha256"] == prior["record_sha256"]
        before = reviewed_bytes(ROOT / row["path"])
        assert row["record_sha256"] == current_record_sha256(
            ROOT, ledger_path, prior, current=before
        )
        for key in ("path", "status", "node_decisions", "edges_after", "references"):
            assert row[key] == prior[key]
        assert row["edges_before"] == prior["edges_after"]
