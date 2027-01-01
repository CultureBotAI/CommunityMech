"""Regression cases for the microbial roster and its external host."""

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
