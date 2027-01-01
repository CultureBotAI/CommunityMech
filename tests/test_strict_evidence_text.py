"""Strict evidence text checks for every EvidenceItem owner (#1983)."""

import importlib.util
from pathlib import Path

import pytest
import yaml

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/validate_strict.py"
SPEC = importlib.util.spec_from_file_location("validate_strict", SCRIPT)
strict = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(strict)

ITEM = {
    "reference": "PMID:12345678",
    "snippet": "A verbatim test fixture passage.",
    "supports": "SUPPORT",
    "evidence_source": "IN_VITRO",
}
TAXON = {"preferred_term": "test", "term": {"id": "NCBITaxon:2", "label": "Bacteria"}}
OWNERS = {
    "TaxonomicComposition": {"taxon_term": TAXON},
    "EcologicalInteraction": {"name": "test"},
    "EnvironmentalFactor": {"name": "test"},
    "GrowthMedia": {"name": "test"},
    "RelatedMedia": {"preferred_term": "test"},
    "RelatedIngredient": {"preferred_term": "test"},
    "ExternalResource": {"name": "test", "repository": "KBASE", "resource_id": "x", "url": "x"},
    "CounterSelection": {"criterion": "test"},
    "CommunityEngineeringDesign": {},
    "CultivationSetup": {},
    "CommunityRelation": {
        "identifier": "CommunityMech:000001",
        "relation": "SAME_STUDY_AS",
        "basis": "SOURCE_STATEMENT",
    },
    "HostDescriptor": TAXON,
    "SoilDescriptor": {"preferred_term": "test"},
    "GeneAnnotation": {"gene_id": "test"},
}


@pytest.mark.parametrize("owner", OWNERS)
@pytest.mark.parametrize("field", ["reference", "snippet"])
def test_required_text_at_each_evidence_attachment(owner, field):
    def errors(item):
        data = {**OWNERS[owner], "evidence": [item]}
        return strict._get_validator().validate(data, target_class=owner).results

    assert not errors(ITEM)
    omitted = ITEM.copy()
    del omitted[field]
    for invalid in (omitted, {**ITEM, field: None}):
        (result,) = errors(invalid)
        assert field in result.message and "/evidence/0" in result.message
    assert not errors(ITEM)


@pytest.mark.parametrize(
    ("field", "value", "category"),
    [
        ("reference", None, "type_mismatch"),
        ("snippet", None, "type_mismatch"),
        ("snippet", "", "pattern_mismatch"),
        ("snippet", "   ", "pattern_mismatch"),
    ],
)
def test_strict_interaction_and_optional_discussion_text(tmp_path, field, value, category):
    path = tmp_path / "community.yaml"
    record = {
        "id": "CommunityMech:000001",
        "name": "test",
        "discussions": [
            {"discussion_id": "x", "prompt": "test", "evidence": [{"reference": "PMID:12345678"}]}
        ],
    }

    def check(item):
        record["ecological_interactions"] = [{"name": "test", "evidence": [item]}]
        path.write_text(yaml.safe_dump(record))
        return strict.validate_one(path)

    assert not check(ITEM)
    (row,) = check({**ITEM, field: value})
    assert row["category"] == category
    assert f"/ecological_interactions/0/evidence/0/{field}" in row["message"]
    assert not check({**ITEM, "snippet": "  X  "})
