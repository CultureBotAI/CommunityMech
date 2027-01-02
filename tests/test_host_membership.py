"""Regression cases for the microbial roster and its external host."""

import pytest
import yaml

from communitymech.paths import record_path


def _record(name, host, members):
    doc = yaml.safe_load(record_path(name + ".yaml").read_text(encoding="utf-8"))
    assert [t["taxon_term"]["term"]["id"] for t in doc["taxonomy"]] == members
    assert doc["host"]["term"]["id"] == host
    assert doc["host"]["evidence"]
    for edge in doc["ecological_interactions"]:
        for role in ("source_taxon", "target_taxon"):
            assert edge.get(role, {}).get("term", {}).get("id") != host
        assert all(t["term"]["id"] != host for t in edge.get("participating_taxa", []))
    return doc


def test_hela_is_the_assay_host():
    members = ["NCBITaxon:1685", "NCBITaxon:5722"]
    doc = _record("Bifidobacterium_Trichomonas_Vaginal_Coculture", "NCBITaxon:9606", members)
    assert "HeLa" in doc["host"]["preferred_term"]
    edges = doc["ecological_interactions"]
    assert len(edges) == 6
    assert sum(len(e.get("downstream", [])) for e in edges) == 3
    (assay,) = [edge for edge in edges if "HeLa" in edge["name"]]
    assert assay["host_participation"] == "HOST_IS_TARGET"
    assert [t["term"]["id"] for t in assay["participating_taxa"]] == members


@pytest.mark.parametrize(
    "name, host, partner",
    [
        (
            "BioModels_MODEL1806250003_Spittlebug_Sulcia_Sodalis",
            "NCBITaxon:36667",
            "NCBITaxon:84565",
        ),
        (
            "BioModels_MODEL1806250004_Sharpshooter_Sulcia_Baumannia",
            "NCBITaxon:236401",
            "NCBITaxon:186490",
        ),
        (
            "BioModels_MODEL1806250005_Cicada_Sulcia_Hodgkinia",
            "NCBITaxon:1699721",
            "NCBITaxon:573657",
        ),
    ],
)
def test_biomodels_insect_is_the_host(name, host, partner):
    members = ["NCBITaxon:336809", partner]
    doc = _record(name, host, members)
    edges = doc["ecological_interactions"]
    assert len(edges) == 3
    for edge, expected in zip(edges, [[members[0]], [partner], members], strict=True):
        assert edge["scope"] == "COMMUNITY_LEVEL"
        assert edge["host_participation"] == "RECIPROCAL"
        assert [t["term"]["id"] for t in edge["participating_taxa"]] == expected
        assert not edge.get("downstream")
