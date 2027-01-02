"""A lost YAML key must not silently move terms between interaction lists (#758)."""

import runpy

import pytest
import yaml

from communitymech.paths import REPO_ROOT


@pytest.fixture(scope="module")
def validate_one():
    return runpy.run_path(str(REPO_ROOT / "scripts" / "validate_strict.py"))["validate_one"]


@pytest.mark.parametrize(
    ("source", "destination", "expected"),
    [
        ("biological_processes", "metabolites", "CHEBI:"),
        ("metabolites", "biological_processes", "GO:"),
    ],
)
def test_strict_rejects_reparented_terms(tmp_path, validate_one, source, destination, expected):
    def item(curie, label):
        return {"preferred_term": label, "term": {"id": curie, "label": label}}

    interaction = {
        "name": "test",
        "metabolites": [item("CHEBI:15377", "water")],
        "biological_processes": [item("GO:0006113", "fermentation")],
    }
    record = {
        "id": "CommunityMech:000001",
        "name": "test",
        "ecological_interactions": [{"name": "control"}, interaction],
    }
    path = tmp_path / "record.yaml"

    def check():
        path.write_text(yaml.safe_dump(record))
        return validate_one(path)

    assert not check()
    interaction[destination].extend(interaction.pop(source))
    (error,) = check()
    assert error["category"] == "interaction_term_prefix"
    assert error["path"] == f"ecological_interactions[1].{destination}[1].term.id"
    assert expected in error["message"]
