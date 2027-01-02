import json

import yaml

from communitymech.record_content import FACETS, content_vector
from communitymech.render import CommunityRenderer


def test_record_content_checks_sections_that_will_display():
    assert content_vector({}) == "---"
    record = {
        "associated_datasets": [{"accession": "  ", "title": "Dataset title"}],
        "external_resources": [{"name": "", "resource_id": "ARCHIVE:1"}],
        "related_communities": [{"identifier": "CommunityMech:example"}],
    }
    assert content_vector(record) == "+++"
    record["associated_datasets"] = [{"accession": "ARCHIVE:2"}]
    record["external_resources"] = [{}]
    record["related_communities"] = []
    assert content_vector(record) == "+--"
    assert FACETS.matching({"datasets": "present", "related": "missing"})(content_vector(record))
    assert not FACETS.matching({"related": "unassessed"})(content_vector(record))


def test_documented_sections_match_detail_cards_and_counts(tmp_path, monkeypatch):
    renderer = CommunityRenderer()
    renderer._record_stems = {}
    monkeypatch.setattr(renderer, "_generate_embedding_maps", lambda *_: None)
    monkeypatch.setattr(renderer, "_generate_schema_and_404", lambda *_: None)
    fixtures = {
        "empty": ({}, "---"),
        "blank": (
            {
                "associated_datasets": [{}, {"title": "  "}],
                "external_resources": [None, {}],
                "related_communities": [{"identifier": " "}],
            },
            "---",
        ),
        "named": (
            {
                "associated_datasets": [{"accession": "ARCHIVE:17"}],
                "external_resources": [{"resource_id": 0}],
                "related_communities": [{"identifier": "example:related"}],
            },
            "+++",
        ),
        "containers": (
            {
                "associated_datasets": [{"accession": {}, "description": [[], {"nested": " "}]}],
                "external_resources": [{"resource_id": [], "evidence": [{}, []]}],
                "related_communities": [{"identifier": [{}]}],
            },
            "---",
        ),
        "notes": (
            {
                "associated_datasets": [{"description": "Dataset note"}],
                "external_resources": [{"description": "Resource note"}],
                "related_communities": [{"description": "Relationship note"}],
            },
            "+++",
        ),
    }
    paths = []
    for key, (fields, vector) in fixtures.items():
        source = tmp_path / (key + ".yaml")
        source.write_text(yaml.safe_dump({"id": key, "name": key, **fields}))
        detail = renderer.render_community(source)
        if key == "notes":
            assert all(
                note in detail for note in ("Dataset note", "Resource note", "Relationship note")
            )
        assert content_vector(fields) == vector
        for marker, code in zip(
            (
                "<h2>Associated Datasets</h2>",
                "<h2>External Resources</h2>",
                '<section id="related-communities">',
            ),
            vector,
            strict=True,
        ):
            assert (marker in detail) == (code == "+")
        paths.append(source)
    renderer._generate_index(paths, tmp_path / "docs/communities")
    html = (tmp_path / "docs/browser.html").read_text()
    for key, (_, vector) in fixtures.items():
        card = html.split(f'data-id="{key}"', 1)[1].split("</a>", 1)[0]
        assert f'data-content-vector="{vector}"' in card
        assert FACETS.strip(vector) in card
    assert FACETS.controls(FACETS.counts(row[1] for row in fixtures.values())) in html
    assert all(
        "content_vector" not in row
        for row in json.loads((tmp_path / "docs/communities.json").read_text())
    )


def test_browser_counts_taxonomic_map_coverage(tmp_path, monkeypatch):
    renderer = CommunityRenderer()
    monkeypatch.setattr(renderer, "_generate_schema_and_404", lambda *_: None)
    paths = [tmp_path / f"{name}.yaml" for name in ("one", "two")]
    for path in paths:
        path.write_text(yaml.safe_dump({"name": path.stem, "id": path.stem}))
    receipt = tmp_path / "taxonomic_coverage.json"
    page = tmp_path / "community_umap.html"
    page.write_text("pinned taxonomic layout")
    for count in (1, 2):
        rows = {path.stem: {"selected": i < count} for i, path in enumerate(paths)}
        rows["retired"] = {"selected": True}
        receipt.write_text(json.dumps({"communities": rows}))
        renderer._generate_index(paths, tmp_path / "communities")
        browser = (tmp_path / "browser.html").read_text()
        assert f"The taxonomic map and network each cover {count} of 2 communities" in browser
        assert 'href="community_graph.html"' in browser
        landing = (tmp_path / "index.html").read_text()
        assert f"The taxonomic map and network each cover {count} of 2 communities" in landing
        assert 'href="taxonomic_coverage.json"' in landing
        assert page.read_text() == "pinned taxonomic layout"


def test_retained_maps_distinguish_plotted_and_published_counts(tmp_path):
    from communitymech.visualization.umap_generator import UMAPVisualizationGenerator

    generator = UMAPVisualizationGenerator()
    for method, title in [
        ("PaCMAP", "Community Embedding Space"),
        ("Layout", "Community Graph Layout"),
    ]:
        path = tmp_path / f"{method}.html"
        generator._render_html(
            [{"id": "one"}, {"id": "two"}], path, projection_label=method, total_records=3
        )
        html = path.read_text()
        assert title in html
        assert "2 of 3 communities" in html
        assert "Knowledge Base (3 communities)" in html
        assert 'id="results-count">2</span> of 2' in html
