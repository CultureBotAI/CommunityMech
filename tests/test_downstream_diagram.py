"""Public record diagrams show precisely the reviewed, named downstream links."""

import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

from communitymech.downstream_diagram import (
    PUBLISHED,
    downstream_diagram,
    downstream_pairs,
    fingerprint,
)
from communitymech.render import CommunityRenderer


def test_diagram_uses_native_direction_and_escapes_labels(tmp_path, monkeypatch):
    record = {
        "id": "test",
        "name": "Example",
        "ecological_interactions": [
            {"name": "A < B", "downstream": [{"target": "Receiver"}]},
            {"name": "C & D", "downstream": [{"target": "Receiver"}]},
            {"name": "Receiver"},
        ],
    }
    pairs = [("A < B", "Receiver"), ("C & D", "Receiver")]
    monkeypatch.setitem(PUBLISHED, "test", fingerprint(pairs))
    source = tmp_path / "example.yaml"
    source.write_text(yaml.safe_dump(record))
    html = CommunityRenderer().render_community(source)
    section = html.split('<h3 id="downstream-heading">', 1)[1]
    svg = "<svg " + section.split("<svg ", 1)[1].split("</svg>", 1)[0] + "</svg>"
    diagram = ET.fromstring(svg)  # noqa: S314 -- rendered only from the literal fixture above
    edges = [p for p in diagram.iter() if p.get("class") == "downstream-edge"]
    assert [(p.get("data-source"), p.get("data-target")) for p in edges] == pairs
    assert all(p.get("marker-end") == "url(#downstream-arrow)" for p in edges)
    assert sum(node.get("class") == "downstream-node" for node in diagram.iter()) == 3
    assert "Downstream Effects:" in html
    record["ecological_interactions"][0]["downstream"] = []
    assert downstream_diagram(record) is None
    assert downstream_diagram({**record, "id": "unselected"}) is None


def test_ambiguous_or_dangling_targets_are_not_visualized():
    assert downstream_pairs([{"name": "A", "downstream": [{"target": "B"}]}]) == []
    assert (
        downstream_pairs(
            [{"name": "A", "downstream": [{"target": "B"}]}, {"name": "B"}, {"name": "B"}]
        )
        == []
    )


def test_deployed_example_keeps_the_two_asserted_edges():
    root = Path(__file__).resolve().parents[1]
    name = "California_Grassland_Precipitation_Legacy_Soil_Community"
    path = root / "kb" / "communities" / f"{name}.yaml"
    pairs = downstream_pairs(yaml.safe_load(path.read_text())["ecological_interactions"])
    html = (root / "docs" / "communities" / f"{name}.html").read_text()
    assert len(pairs) == html.count('class="downstream-edge"') == 2
