"""Tests for community vector aggregator."""

import tempfile
from pathlib import Path

import numpy as np
import pytest
import yaml

from communitymech.embedding.aggregator import CommunityVectorAggregator


def test_aggregator_mean_pooling():
    """Test mean pooling aggregation."""
    # Create mock embeddings
    embeddings = {
        "NCBITaxon:1": np.array([1.0, 2.0, 3.0]),
        "NCBITaxon:2": np.array([4.0, 5.0, 6.0]),
        "NCBITaxon:3": np.array([7.0, 8.0, 9.0]),
    }

    # Create mock YAML file
    yaml_content = """
name: Test Community
taxonomy:
  - taxon_term:
      term:
        id: NCBITaxon:1
        label: Taxon 1
  - taxon_term:
      term:
        id: NCBITaxon:2
        label: Taxon 2
"""

    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(yaml_content)
        yaml_path = f.name

    try:
        aggregator = CommunityVectorAggregator(embeddings)
        result = aggregator.aggregate_community(yaml_path, min_coverage=0.5)

        assert result is not None
        vector, metadata = result

        # Check mean pooling: (1+4)/2, (2+5)/2, (3+6)/2
        expected = np.array([2.5, 3.5, 4.5])
        np.testing.assert_array_almost_equal(vector, expected)

        # Check metadata
        assert metadata["num_taxa"] == 2
        assert metadata["coverage_pct"] == 100.0
        assert len(metadata["taxa_found"]) == 2
        assert len(metadata["taxa_missing"]) == 0

    finally:
        Path(yaml_path).unlink()


def test_aggregator_low_coverage():
    """Test that low coverage communities are skipped."""
    embeddings = {
        "NCBITaxon:1": np.array([1.0, 2.0, 3.0]),
    }

    yaml_content = """
name: Test Community
taxonomy:
  - taxon_term:
      term:
        id: NCBITaxon:1
        label: Taxon 1
  - taxon_term:
      term:
        id: NCBITaxon:2
        label: Taxon 2
  - taxon_term:
      term:
        id: NCBITaxon:3
        label: Taxon 3
"""

    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(yaml_content)
        yaml_path = f.name

    try:
        aggregator = CommunityVectorAggregator(embeddings)
        # Only 1/3 taxa have embeddings, below 0.5 threshold.
        result = aggregator.aggregate_community(yaml_path, min_coverage=0.5)

        assert result is None

    finally:
        Path(yaml_path).unlink()


def _community(tmp_path, *taxa):
    path = tmp_path / "example.yaml"
    taxonomy = [{"taxon_term": {"term": {"id": f"NCBITaxon:{n}"}}} for n in taxa]
    path.write_text(yaml.safe_dump({"taxonomy": taxonomy}))
    return str(path)


def test_missing_vector_is_not_a_host_at_the_coverage_boundary(tmp_path):
    aggregator = CommunityVectorAggregator({"NCBITaxon:1": np.array([2.0])})
    path = _community(tmp_path, 1, 2)
    result = aggregator.aggregate_community(path, min_coverage=0.5)
    assert result is not None
    _, metadata = result
    assert metadata["coverage_pct"] == 50.0
    assert metadata["taxa_missing"] == ["NCBITaxon:2"]
    assert metadata["taxa_excluded"] == []
    assert aggregator.aggregate_community(path, min_coverage=0.9) is None
    assert aggregator.aggregate_communities(str(tmp_path), min_coverage=0.9) == ({}, {})


@pytest.mark.parametrize("exclude_hosts", [True, False])
def test_coverage_counts_unique_declared_taxa(tmp_path, exclude_hosts):
    aggregator = CommunityVectorAggregator({"NCBITaxon:1": np.array([2.0])})
    path = _community(tmp_path, 1, 1, 2, 3, 2)
    result = aggregator.aggregate_community(path, min_coverage=1 / 3, exclude_hosts=exclude_hosts)
    assert result is not None
    _, metadata = result
    assert metadata["num_taxa"] == 3
    assert metadata["num_taxa_found"] == 1
    assert metadata["num_taxa_missing"] == 2
    assert metadata["taxa_found"] == ["NCBITaxon:1"]
    assert metadata["taxa_missing"] == ["NCBITaxon:2", "NCBITaxon:3"]
    assert metadata["coverage_pct"] == pytest.approx(100 / 3)
    assert (
        aggregator.aggregate_community(path, min_coverage=0.4, exclude_hosts=exclude_hosts) is None
    )


@pytest.mark.parametrize("taxa", [(), (2, 3)])
def test_no_vector_even_at_zero_threshold(tmp_path, taxa):
    aggregator = CommunityVectorAggregator({"NCBITaxon:1": np.array([2.0])})
    assert aggregator.aggregate_community(_community(tmp_path, *taxa), min_coverage=0) is None


@pytest.mark.parametrize(("method", "expected"), [("mean", [3.0, 5.0]), ("sum", [6.0, 10.0])])
def test_partial_coverage_pools_only_available_vectors(tmp_path, method, expected):
    aggregator = CommunityVectorAggregator(
        {"NCBITaxon:1": np.array([2.0, 4.0]), "NCBITaxon:2": np.array([4.0, 6.0])}
    )
    result = aggregator.aggregate_community(
        _community(tmp_path, 1, 2, 3), aggregation_method=method
    )
    assert result is not None
    np.testing.assert_array_equal(result[0], expected)
    assert result[1]["coverage_pct"] == pytest.approx(200 / 3)


@pytest.mark.parametrize(("method", "expected"), [("mean", [6.0, 2.0]), ("sum", [18.0, 6.0])])
def test_repeated_taxa_keep_their_weight_when_pooling(tmp_path, method, expected):
    """Coverage counts a repeated taxon once; the vector still includes every row."""
    aggregator = CommunityVectorAggregator(
        {"NCBITaxon:1": np.array([2.0, 4.0]), "NCBITaxon:2": np.array([8.0, 1.0])}
    )
    result = aggregator.aggregate_community(
        _community(tmp_path, 2, 1, 2, 3), aggregation_method=method
    )
    assert result is not None
    np.testing.assert_array_equal(result[0], expected)
    assert result[1]["coverage_pct"] == pytest.approx(200 / 3)


def test_extract_taxon_ids():
    """Test extraction of NCBITaxon IDs from YAML."""
    embeddings = {}
    aggregator = CommunityVectorAggregator(embeddings)

    yaml_data = {
        "taxonomy": [
            {"taxon_term": {"term": {"id": "NCBITaxon:562", "label": "E. coli"}}},
            {"taxon_term": {"term": {"id": "NCBITaxon:1280", "label": "S. aureus"}}},
        ]
    }

    taxon_ids = aggregator._extract_taxon_ids(yaml_data)

    assert len(taxon_ids) == 2
    assert "NCBITaxon:562" in taxon_ids
    assert "NCBITaxon:1280" in taxon_ids
