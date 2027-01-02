from html.parser import HTMLParser
from pathlib import Path


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.items = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.items.append((tag, dict(attrs)))

    def find(self, tag=None, **attrs):
        return [
            a
            for t, a in self.items
            if (tag is None or t == tag)
            and all(a.get(k.rstrip("_").replace("_", "-")) == v for k, v in attrs.items())
        ]


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = "https://culturebotai.github.io/mechs/"


def test_browser_has_keyboard_disclosures_labels_and_result_status():
    from communitymech.render import CommunityRenderer

    html = CommunityRenderer().env.get_template("index.html").render(communities=[])
    dom = Elements(html)
    assert dom.find("label", for_="search")  # explicit persistent search name
    assert dom.find(role="status", aria_live="polite", aria_atomic="true")
    disclosures = [a for tag, a in dom.items if "aria-controls" in a]
    assert len(disclosures) == 5
    for control in disclosures:
        assert dom.find("button", aria_controls=control["aria-controls"])
        assert control["aria-expanded"] in {"true", "false"}
        assert dom.find(id=control["aria-controls"])
    assert dom.find("a", href=DIRECTORY)


def test_category_stat_uses_the_same_input_population_as_the_browser(tmp_path):
    import yaml

    from communitymech.render import CommunityRenderer

    records = []
    for i, category in enumerate(["AMD", "AMD", "OTHER", ""]):
        path = tmp_path / f"community-{i}.yaml"
        path.write_text(
            yaml.safe_dump({"id": str(i), "name": str(i), "community_category": category})
        )
        records.append(path)
    CommunityRenderer()._generate_index(records, tmp_path / "docs" / "communities")
    landing = (tmp_path / "docs" / "index.html").read_text()
    assert "<b>2</b><span>categories</span>" in landing
    assert "<b>4</b>" in landing
    assert DIRECTORY in landing


def test_browser_javascript_parses(tmp_path):
    import re
    import shutil
    import subprocess

    import pytest

    from communitymech.render import CommunityRenderer

    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is required for the browser JavaScript syntax check")
    html = CommunityRenderer().env.get_template("index.html").render(communities=[])
    scripts = re.findall(r"<script(?:\s[^>]*)?>(.*?)</script>", html, re.DOTALL)
    assert scripts
    for number, script in enumerate(scripts):
        source = tmp_path / f"inline-{number}.js"
        source.write_text(script)
        checked = subprocess.run([node, "--check", str(source)], capture_output=True, text=True)
        assert checked.returncode == 0, checked.stderr


def test_schema_and_example_tables_have_named_keyboard_scroll_regions():
    import re

    for name in ("schema.html", "examples/growth_media_example.html"):
        html = (ROOT / "docs" / name).read_text()
        dom = Elements(html)
        tables = [i for i, (tag, _) in enumerate(dom.items) if tag == "table"]
        assert len(tables) == 3, name
        for i in tables:
            tag, attrs = dom.items[i - 1]
            assert tag == "div" and attrs.get("class") == "table-scroll", name
            assert attrs.get("tabindex") == "0" and attrs.get("role") == "region"
            assert attrs.get("aria-label") or dom.find(id=attrs["aria-labelledby"])
        assert re.search(r"\.table-scroll\s*\{[^}]*overflow-x:\s*auto", html)


def test_taxonomic_map_tables_keep_words_intact_in_keyboard_scroll_regions():
    import re

    for name in ("community_umap.html", "community_graph.html"):
        html = (ROOT / "docs" / name).read_text()
        dom = Elements(html)
        table = next(i for i, item in enumerate(dom.items) if item[0] == "table")
        tag, frame = dom.items[table - 1]
        assert tag == "div" and frame.get("class") == "data-table-wrap"
        assert frame.get("tabindex") == "0" and frame.get("role") == "region"
        assert frame.get("aria-label")
        assert re.search(r"\.data-table-wrap\s*\{[^}]*overflow-x:\s*auto", html)
        rule = re.search(r"#data-table\s*\{([^}]+)\}", html)
        assert rule and "overflow-wrap: normal" in rule[1]
        minimum = re.search(r"min-width:\s*(\d+)rem", rule[1])
        assert minimum and int(minimum[1]) >= 60


def test_download_summary_matches_export_fields_and_links_to_complete_records():
    import csv
    import json

    docs = ROOT / "docs"
    rows = json.loads((docs / "communities.json").read_text())
    with (docs / "communities.tsv").open(newline="") as stream:
        columns = next(csv.reader(stream, delimiter="\t"))
    assert len(columns) == 9 and all(row.keys() == set(columns) for row in rows)
    landing = (docs / "index.html").read_text()
    assert f"{len(rows)} communities in nine fields" in landing
    assert "complete YAML records" in landing
    assert Elements(landing).find(
        "a", href="https://github.com/CultureBotAI/CommunityMech/tree/main/kb/communities"
    )


def test_error_page_labels_the_download_as_a_summary():
    assert "Download community summaries" in (ROOT / "docs" / "404.html").read_text()
