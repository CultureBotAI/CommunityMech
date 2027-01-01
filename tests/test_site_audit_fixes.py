"""Regression contracts for public links, scientific scope, and mobile controls."""

import json
import re
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader

from communitymech.render import CommunityRenderer, reference_link, reference_url

ROOT = Path(__file__).resolve().parents[1]


def test_reference_resolvers_preserve_pinned_github_paths_and_identifiers():
    github = "GITHUB:owner/repository/blob/abc123/script.py"
    assert reference_url(github) == "https://github.com/owner/repository/blob/abc123/script.py"
    assert (
        reference_url("doi:10.21203/rs.3.rs-7812930/v1")
        == "https://doi.org/10.21203/rs.3.rs-7812930/v1"
    )
    assert reference_url("PMID:38515239") == "https://pubmed.ncbi.nlm.nih.gov/38515239/"
    assert reference_url("CultureMech:003277").endswith("/pages/normalized/003277.html")
    assert reference_url("CultureMech:uncertain") == ""
    assert reference_url("CultureMech:999999") == ""
    assert "unresolved" in reference_link("CultureMech:999999")
    assert "href=" not in reference_link("javascript:alert(1)")
    assert "<script>" not in reference_link("<script>")


def test_rendered_record_exposes_distinct_curated_and_ontology_names_and_source_links():
    renderer = CommunityRenderer()
    html = renderer.render_community(
        ROOT / "kb/communities/ANME_SRB_Marine_Methane_Seep_Consortium.yaml"
    )
    assert "anaerobic methanotrophic archaea" in html
    assert "ontology label: Archaea" in html and "ontology label: sediment" in html
    html = renderer.render_community(ROOT / "kb/communities/Copper_Biomining_Heap_Leach.yaml")
    assert "CultureMech/pages/normalized/003277.html" in html
    assert "CultureMech/tree/main/kb/media/" not in html
    html = renderer.render_community(ROOT / "kb/communities/SPRUCE_Peatland_Warming_Community.yaml")
    assert "https://pubmed.ncbi.nlm.nih.gov/38515239/" in html
    html = renderer.render_community(
        ROOT / "kb/communities/Bacillales_Lignin_Degrading_LDSynCom.yaml"
    )
    assert "https://github.com/Xinming9606/lignin_SynCom_proteomics/blob/" in html


def test_community_level_scope_never_infers_edges_from_membership():
    html = CommunityRenderer().render_community(
        ROOT / "kb/communities/Amsterdam_10Species_Gut_Invasion_SynCom.yaml"
    )
    assert "membership alone does not imply an interaction" in html
    assert "No participant links are asserted" in html
    assert "The network could not be loaded" in html
    # This record has no participant assertions; a UI fix must not manufacture them.
    assert "links.push(" not in html


def test_browser_sort_is_case_insensitive_with_deterministic_ties(tmp_path):
    paths = []
    for i, name in enumerate(["Zymomonas", "hCom2", "mCAFEs", "HCOM2"]):
        p = tmp_path / f"{i}.yaml"
        p.write_text(yaml.safe_dump({"id": str(i), "name": name}))
        paths.append(p)
    CommunityRenderer()._generate_index(paths, tmp_path / "docs/communities")
    html = (tmp_path / "docs/browser.html").read_text()
    names = re.findall(r'class="community-card"[\s\S]*?<h2>([^<]+)</h2>', html)
    assert names == ["hCom2", "HCOM2", "mCAFEs", "Zymomonas"]
    assert html.index('id="results-count"') > html.index('class="content-area"')


def test_retained_map_fallback_is_initialized_before_plot_dependency():
    template = Environment(
        loader=FileSystemLoader(ROOT / "src/communitymech/templates"), autoescape=True
    ).get_template("community_umap.html")
    html = template.render(
        community_data_json=json.dumps(
            [{"id": "one", "name": "One", "url": "communities/One.html"}]
        ),
        num_communities=1,
        projection_label="PaCMAP",
    )
    assert (
        html.index("function buildDataTable")
        < html.index("if (typeof d3 === 'undefined')")
        < html.index("d3.symbolCircle")
    )
    assert '<label for="search">Search communities</label>' in html
    assert 'href="https://culturebotai.github.io/mechs/"' in html
    assert "complete plotted dataset in the table" in html


def test_missing_canonical_label_and_unknown_recipe_have_explicit_states(tmp_path):
    source = yaml.safe_load(
        (ROOT / "kb/communities/ANME_SRB_Marine_Methane_Seep_Consortium.yaml").read_text()
    )
    source["environment_term"]["term"].pop("label", None)
    source["growth_media"] = [{"name": "Unresolved test", "culturemech_id": "CultureMech:999999"}]
    path = tmp_path / "unknown.yaml"
    path.write_text(yaml.safe_dump(source))
    html = CommunityRenderer().render_community(path)
    assert "ontology label unavailable" in html
    assert "CultureMech record link unresolved" in html
    assert "/999999.html" not in html


def test_published_sibling_links_use_verified_routes():
    from html.parser import HTMLParser
    from urllib.parse import unquote, urlsplit

    published = set((ROOT / "conf/taxonmech_published_ids.txt").read_text().splitlines())
    routes = re.compile(
        r"(?:CultureMech|MediaIngredientMech|TraitMech|proteintraitsmech|TaxonMech|"
        r"HabitatMech|CMMMech|PathwayMech)/"
        r"|MediaIngredientMech/browser\.html\?q=[^&#\s]+"
        r"|(?:HabitatMech|CMMMech|PathwayMech)/pages/browse\.html\?q=[^&#\s]+"
        r"|CultureMech/pages/normalized/\d{6}\.html"
        r"|TaxonMech/pages/taxon\.html\?id=(NCBITaxon%3A\d+)"
    )
    seen = set()

    class Links(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag != "a":
                return
            href = dict(attrs).get("href") or ""
            url = urlsplit(href)
            if url.hostname not in (None, "culturebotai.github.io"):
                return
            if not url.path.startswith("/"):
                return
            project = url.path.lstrip("/").partition("/")[0]
            if not project.lower().endswith("mech") or project == "CommunityMech":
                return
            match = routes.fullmatch(href.removeprefix("https://culturebotai.github.io/"))
            assert match, (path, href)
            if match[1]:
                assert unquote(match[1]) in published, (path, href)
            seen.add(url.path)

    for path in (ROOT / "docs").rglob("*.html"):
        parser = Links()
        parser.feed(path.read_text(encoding="utf-8"))
        parser.close()
    assert "/TaxonMech/pages/taxon.html" in seen
    assert "/MediaIngredientMech/browser.html" in seen

    # Exercise both locations even if the committed pages have not been rebuilt yet.
    page = (
        CommunityRenderer()
        .env.get_template("community.html")
        .render(
            community={
                "name": "Example",
                "taxonomy": [
                    {"taxon_term": {"term": {"id": f"NCBITaxon:{number}", "label": "Example"}}}
                    for number in ("562", "2")
                ],
                "environment_term": {"term": {"id": "ENVO:1", "label": "A & B + 5%"}},
            },
            related_pages={},
        )
    )
    assert 'wwwtax.cgi?id=2"' in page
    assert page.count("HabitatMech/pages/browse.html?q=A%20%26%20B%20%2B%205%25") == 2
    taxonomy, badges = page.split('<section class="cross-mech-section">')
    for section in (taxonomy, badges):
        assert re.findall(r'/TaxonMech/([^"]+)', section) == ["pages/taxon.html?id=NCBITaxon%3A562"]
