"""Check published CommunityMech projections offline, including failed inputs (#900, #936)."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

from communitymech.embedding.graph_layout import _coordinates
from communitymech.paths import DOCS, REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "scripts"))
from adhoc import community_embedding_references as refs  # noqa: E402


def test_published_reference_and_selection():
    specs = json.loads(refs.REFERENCES.read_text())
    report = json.loads((DOCS / "taxonomic_coverage.json").read_text())
    spec = specs["taxonomic"]
    refs.check_receipt(report, specs)
    with pytest.raises(ValueError, match="receipt mismatch"):
        refs.check_receipt(dict(report, community_count=0), specs)
    refs.check_receipt(report, specs)
    for name in ("text", "protein"):
        refs.check_projection(specs[name], protein=name == "protein")
        with pytest.raises(ValueError, match="Unreviewed projection"):
            refs.check_projection(
                dict(specs[name], projection_sha256="bad"), protein=name == "protein"
            )
        refs.check_projection(specs[name], protein=name == "protein")
    assert report["source_sha256"] == spec["sha256"]
    assert report["model"] == spec["model"]
    assert report["dimensions"] == spec["dimensions"]
    assert report["min_coverage"] == refs.MIN_COVERAGE == 0.5
    coverage = report["communities"]
    assert report["community_count"] == len(coverage)
    assert report["selected_count"] == sum(row["selected"] for row in coverage.values())
    for row in coverage.values():
        declared, matched = row["declared"], row["matched"]
        assert sorted(set(declared)) == declared
        assert sorted(set(matched)) == matched
        assert set(matched) <= set(declared)
        assert row["selected"] == (bool(matched) and len(matched) * 2 >= len(declared))

    for method, name in refs.MAPS.items():
        path = DOCS / name
        assert report["pages"][name] == {"method": method, "sha256": refs.digest(path)}
        points = refs.check_page(path, coverage, DOCS)
        assert len(points) == report["selected_count"]
        assert f"{len(points)} of {len(coverage)} communities" in path.read_text()
        assert 'href="taxonomic_coverage.json"' in path.read_text()


def test_verified_reader_and_duplicate_pooling(tmp_path):
    path = tmp_path / "source.tsv.gz"
    contents = b"NCBITaxon:1\t1\t2\nNCBITaxon:2\t4\t5\nother\t7\t8\n"
    path.write_bytes(gzip.compress(contents))
    spec = {"dimensions": 2, "bytes": path.stat().st_size, "sha256": refs.digest(path)}
    ids = ["NCBITaxon:1", "NCBITaxon:1", "NCBITaxon:2", "NCBITaxon:3", "NCBITaxon:4"]
    for name, declared in [("half", ids), ("below", [*ids, "NCBITaxon:5"])]:
        record = {"taxonomy": [{"taxon_term": {"term": {"id": key}}} for key in declared]}
        (tmp_path / f"{name}.yaml").write_text(yaml.safe_dump(record))

    (tmp_path / "absent.yaml").write_text("name: No declarations\n")
    records = refs.load_taxonomy(tmp_path)
    vectors = refs.taxon_vectors(path, set(ids), spec)
    matrix, metadata, coverage = refs.reference_matrix(tmp_path, records, vectors)
    assert set(matrix) == {"half"}
    np.testing.assert_equal(matrix["half"], [2, 3])
    assert metadata["half"]["coverage_pct"] == 50
    assert coverage["below"]["selected"] is False
    assert coverage["absent"] == {"declared": [], "matched": [], "selected": False}
    with pytest.raises(ValueError, match="Wrong source"):
        refs.taxon_vectors(path, set(ids), dict(spec, sha256=hashlib.sha256(b"bad").hexdigest()))
    with pytest.raises(ValueError, match="invalid vector"):
        refs.taxon_vectors(path, set(ids), dict(spec, dimensions=3))
    assert len(refs.taxon_vectors(path, set(ids), spec)) == 2


def test_protein_projection_must_match_vectors(tmp_path):
    path = tmp_path / "protein.npz"
    np.savez(path, model="fixture", accessions=["A", "B"], embeddings=np.eye(2))
    projection = tmp_path / "protein.json"
    rows = [
        {"accession": key, "neighbors": [{"accession": other, "sim": 0.0}]}
        for key, other in (("A", "B"), ("B", "A"))
    ]

    def verify():
        projection.write_text(
            json.dumps({"model": "fixture", "dim": 2, "count": 2, "records": rows})
        )
        spec = {
            "model": "fixture",
            "projection": str(projection),
            "projection_sha256": refs.digest(projection),
            "bytes": path.stat().st_size,
            "sha256": refs.digest(path),
            "dimensions": 2,
            "rows": 2,
        }
        refs.check_npz(path, spec, protein=True)

    verify()
    rows[0]["neighbors"][0]["sim"] = 1.0
    with pytest.raises(ValueError, match="Similarity"):
        verify()
    rows[0]["neighbors"][0]["sim"] = 0.0
    verify()


def test_graphviz_requires_every_coordinate_once():
    output = "node 1 1 2\nnode 0 0 0\n"
    np.testing.assert_equal(_coordinates(output, 2), [[0, 0], [1, 2]])
    for broken in (output[:11], output + output, output.replace("1 2", "1 nan"), "node -1 0 0"):
        with pytest.raises(ValueError):
            _coordinates(broken, 2)
    np.testing.assert_equal(_coordinates(output, 2), [[0, 0], [1, 2]])


def test_published_data_rejects_drift(tmp_path: Path):
    page = tmp_path / "fixture.html"
    coverage = json.loads((DOCS / "taxonomic_coverage.json").read_text())["communities"]
    original = refs.check_page(DOCS / refs.MAPS["pacmap"], coverage, DOCS)
    for changes, reason in [
        ({"url": "browser.html"}, "route"),
        ({"id": "missing"}, "selection"),
        ({"num_taxa_found": -1}, "counts"),
        ({"umap_x": float("nan")}, "projection"),
    ]:
        mutated = [dict(original[0], **changes), *original[1:]]
        page.write_text("const communityData = " + json.dumps(mutated))
        with pytest.raises(ValueError, match=reason):
            refs.check_page(page, coverage, DOCS)
    page.write_text("const communityData = " + json.dumps(original))
    assert refs.check_page(page, coverage, DOCS) == original
