"""The maintained static detail shell keeps every table keyboard-accessible."""

import re
from html.parser import HTMLParser
from pathlib import Path

import yaml

from communitymech.render import CommunityRenderer


class TableParents(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.divs = []
        self.tables = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            self.divs.append(dict(attrs))
        elif tag == "table":
            self.tables.append(self.divs[-1] if self.divs else {})

    def handle_endtag(self, tag):
        if tag == "div":
            self.divs.pop()


def test_all_record_table_families_have_named_keyboard_scroll_regions():
    root = Path(__file__).resolve().parents[1]
    community = yaml.safe_load(
        (root / "kb/communities/AMD_Acidophile_Heterotroph_Network.yaml").read_text()
    )
    community["associated_datasets"] = [
        {"title": "Study", "accession": "PRJNA123", "url": "https://example.org/study"}
    ]
    community["external_resources"] = [
        {"name": "Resource", "resource_id": "RESOURCE:123", "url": "https://example.org/source"}
    ]
    community["growth_media"] = [
        {"name": 'Medium "A" <B>', "composition": [{"name": "Glucose", "concentration": 1}]}
    ]
    html = (
        CommunityRenderer()
        .env.get_template("community.html")
        .render(community=community, source_file="fixture.yaml")
    )
    parents = TableParents(html).tables
    assert len(parents) == 5
    assert [p.get("aria-label") for p in parents] == [
        "Taxonomy",
        "Associated Datasets",
        "External Resources",
        "Environmental Factors",
        'Medium "A" <B> composition',
    ]
    for parent in parents:
        assert parent.get("class") == "table-scroll"
        assert parent.get("role") == "region"
        assert parent.get("tabindex") == "0"
    # These remain ordinary populated HTML tables, available without JavaScript.
    for value in ["NCBITaxon:62140", "PRJNA123", "RESOURCE:123", "Glucose"]:
        assert value in html
    assert 'href="https://example.org/study"' in html
    assert 'href="https://example.org/source"' in html


def render_phone_record():
    root = Path(__file__).resolve().parents[1]
    path = root / "kb/communities/Pelotomaculum_Methanothermobacter_Syntrophy.yaml"
    community = yaml.safe_load(path.read_text())
    community["external_resources"] = [
        {
            "name": "Article",
            "resource_id": "PMID:12345678",
            "url": "https://pubmed.ncbi.nlm.nih.gov/12345678/",
        }
    ]
    return (
        CommunityRenderer()
        .env.get_template("community.html")
        .render(community=community, source_file=path.name)
    )


def test_phone_titles_keep_whole_words_and_only_links_can_break_inside_words():
    html = render_phone_record()
    assert "<h1>Pelotomaculum-Methanothermobacter Syntrophic Consortium</h1>" in html
    css = html.split("<style>", 1)[1].split("</style>", 1)[0]
    assert "overflow-wrap: anywhere" not in css
    assert re.search(r'\ba\[href\^="http"\]\s*\{[^}]*overflow-wrap: break-word', css)
    assert re.search(
        r"@media\s*\(max-width: 40rem\)\s*\{\s*h1\s*\{[^}]*font-size: clamp\([^)]*1\.5rem\)", css
    )


def test_table_link_focus_reveals_the_whole_publication_identifier():
    html = render_phone_record()
    assert 'aria-label="External Resources"' in html
    assert ">PMID:12345678</a>" in html
    assert "addEventListener('focusin'" in html
    assert "event.target.matches('.table-scroll a')" in html
    assert "event.target.scrollIntoView({block: 'nearest', inline: 'nearest'})" in html
