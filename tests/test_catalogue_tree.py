"""The published tree preserves native record identity, categories and links."""

import json
import re
from pathlib import Path
from urllib.parse import quote, unquote

import yaml

from communitymech.render import CommunityRenderer

ROOT = Path(__file__).resolve().parents[1]


def test_tree_agrees_with_the_catalogue():
    site = ROOT / "docs"
    html = (site / "tree.html").read_text(encoding="utf-8")
    match = re.search(
        r'<script id="tree-records" type="application/json">(.*?)</script>', html, re.S
    )
    assert match
    rows = json.loads(match[1])
    indexed = {row["id"]: row for row in rows}
    assert len(indexed) == len(rows)
    sources = set()
    paths = list((ROOT / "kb/communities").glob("*.yaml"))
    catalogue = json.loads((site / "communities.json").read_text(encoding="utf-8"))
    assert len(paths) == len(catalogue)
    assert {path.stem for path in paths} == {entry["id"] for entry in catalogue}
    for source in paths:
        record = yaml.safe_load(source.read_bytes())
        identifier = record["id"]
        assert identifier not in sources
        sources.add(identifier)
        row = indexed[identifier]
        assert row["label"] == record["name"]
        assert row["categories"] == [record.get("community_category") or "Unassigned category"]
        assert row["url"] == f"communities/{quote(source.stem)}.html"
        assert (site / unquote(row["url"])).is_file()
    assert sources == indexed.keys()


def test_tree_link_uses_the_actual_output_directory_and_escapes_names(tmp_path):
    source = tmp_path / "name #1.yaml"
    source.write_text("id: 'CommunityMech:example'\nname: Example\n")
    output = tmp_path / "alternate records"
    output.mkdir()
    renderer = CommunityRenderer()
    renderer.render_community(source, output / "name #1.html")
    renderer._generate_index([source], output)
    html = (tmp_path / "tree.html").read_text()
    payload = re.search(
        r'<script id="tree-records" type="application/json">(.*?)</script>', html, re.S
    )
    assert payload
    url = json.loads(payload[1])[0]["url"]
    assert url == "alternate%20records/name%20%231.html"
    assert (tmp_path / unquote(url)).is_file()


def test_tree_order_and_current_directory_links(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first, second = Path("Zulu.yaml"), Path("Alpha.yaml")
    first.write_text("id: 'CommunityMech:2'\nname: Zulu\n")
    second.write_text("id: 'CommunityMech:1'\nname: alpha\n")
    renderer = CommunityRenderer()

    def render(sources):
        renderer._generate_index(sources, Path("."))
        html = Path("tree.html").read_text()
        payload = re.search(
            r'<script id="tree-records" type="application/json">(.*?)</script>', html, re.S
        )
        assert payload
        return json.loads(payload[1])

    rows = render([first, second])
    assert rows == render([second, first]) == render(iter([first, second]))
    assert [row["url"] for row in rows] == ["Alpha.html", "Zulu.html"]
