"""Read the exact bytes reviewed before the GTDB provenance correction."""

from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "reports/causal_graph_review/decisions/20270101-gtdb-provenance.yaml"
OLD = "kg-microbe NCBI2GTDB.tsv.gz; GTDB release latest (built 2026-07-25)"
NEW = "kg-microbe NCBI2GTDB.tsv.gz sha256:761d5537a7edb4b0 (file mtime 2026-07-25)"


@lru_cache(maxsize=1)
def gtdb_reviews():
    ledger = yaml.safe_load(LEDGER.read_text())
    assert ledger["review_mode"] == "gtdb_mapping_provenance_only"
    assert ledger["scientific_review"] is False and ledger["independent_approval"] is False
    rows = ledger["records"]
    by_path = {row["path"]: row for row in rows}
    assert len(by_path) == len(rows) == len({row["id"] for row in rows})
    return by_path


def before_correction(raw, row):
    """Undo only the named source prefixes and the one recorded event, then verify the old pin."""
    assert sha256(raw).hexdigest() == row["record_sha256"], "current digest"
    doc = yaml.safe_load(raw)
    assert doc["id"] == row["id"]
    (history,) = row["history_files"]
    receipt = yaml.safe_load((ROOT / history).read_bytes())
    assert receipt["target"]["path"] == row["path"]
    (edit,) = receipt["events"]
    assert edit["type"] == "EDIT" and edit["sections"] == ["taxonomy"]
    assert edit["summary"] == row["summary"]
    event = doc["curation_history"].pop()
    assert event == {
        "timestamp": receipt["session"]["timestamp"],
        "curator": "codex",
        "action": "CORRECT_GTDB_PROVENANCE",
        "changes": row["summary"],
        "llm_assisted": True,
    }
    indices = row["mapping_indices"]
    assert indices and indices == sorted(set(indices))
    for index in indices:
        block = doc["taxonomy"][index]["taxon_term"]["gtdb_classification"]
        source = block["mapping_source"]
        assert source.startswith(NEW)
        block["mapping_source"] = OLD + source[len(NEW) :]

    # Recover exact bytes, including prior whitespace, without relying on Git ancestry.
    addition = yaml.safe_dump([event], sort_keys=False, allow_unicode=True, width=110).encode()
    assert raw.count(addition) == 1
    previous = raw.replace(addition, b"").replace(
        f"mapping_source: {NEW}".encode(), f"mapping_source: {OLD}".encode()
    )
    assert yaml.safe_load(previous) == doc
    old_hash = row["supersedes_review"]["record_sha256"]
    assert sha256(previous).hexdigest() == old_hash == row["original_sha256"], "predecessor digest"
    assert edit["details"].endswith(
        f"Record SHA-256 before {old_hash} and after {row['record_sha256']}."
    )
    return previous


def reviewed_bytes(path):
    """Leave the original check untouched for every path without a GTDB successor."""
    raw = path.read_bytes()
    row = gtdb_reviews().get(str(path.relative_to(ROOT)))
    return raw if row is None else before_correction(raw, row)
