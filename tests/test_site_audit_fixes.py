"""Regression contracts for public links, scientific scope, and mobile controls."""

import json
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit

import pytest
import yaml
from jinja2 import Environment, FileSystemLoader

from communitymech import paths
from communitymech.render import CommunityRenderer, main, reference_link, reference_url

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


def test_published_links_use_verified_routes():
    # Pages uploads docs/ from a clean checkout. Local exports such as the
    # ignored docs/data.js cannot satisfy a link in that artifact (#3058).
    docs = ROOT / "docs"
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=docs, text=True)
    files = set(tracked.rstrip("\0").split("\0"))
    assert "index.html" in files
    site = "https://culturebotai.github.io/CommunityMech/"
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
            target = urljoin(page_url, href)
            if target.startswith(site):
                local = unquote(urlsplit(target).path.removeprefix("/CommunityMech/"))
                if not local or local.endswith("/"):
                    local += "index.html"
                assert local in files, (path, href, "not published in docs/")
                return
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

    for name in sorted(files):
        if not name.endswith(".html"):
            continue
        path = docs / name
        page_url = site + quote(name)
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


def test_ecological_state_distinguishes_missing_from_asserted_values():
    template = CommunityRenderer().env.get_template("community.html")

    def state_markup(**fields):
        page = template.render(community={"name": "Sample", **fields}, related_pages={})
        return page.split("Ecological State</span>", 1)[1].split("</div>", 1)[0]

    for state, badge in (("STABLE", "badge-natural"), ("ENGINEERED", "badge-engineered")):
        markup = state_markup(ecological_state=state)
        assert state in markup and badge in markup
    for markup in (state_markup(), state_markup(ecological_state=None)):
        assert "Not specified" in markup
        assert "badge" not in markup


def test_related_links_follow_published_community_pages(tmp_path, monkeypatch):
    published = tmp_path / "communities"
    isolates = tmp_path / "isolates"
    published.mkdir()
    isolates.mkdir()
    monkeypatch.setattr(paths, "KB_COMMUNITIES", published)
    monkeypatch.setattr(paths, "DATA_ISOLATES", isolates)
    source = published / "source.yaml"
    target = "CommunityMech:900002"
    isolate = "CommunityMech:900003"
    source.write_text(
        yaml.safe_dump(
            {
                "id": "CommunityMech:900001",
                "name": "Source",
                "related_communities": [
                    {"identifier": rid, "relation": "SAME_STUDY_AS", "basis": "SOURCE_STATEMENT"}
                    for rid in [target, isolate]
                ],
            }
        )
    )
    (published / "target.yaml").write_text(yaml.safe_dump({"id": target, "name": "Target"}))
    (isolates / "isolate.yaml").write_text(yaml.safe_dump({"id": isolate, "name": "Isolate"}))

    renderer = CommunityRenderer()
    page = renderer.render_community(source)
    assert f'<a href="target.html">{target}</a>' in page
    assert isolate in page

    # A later preview must not reuse a link after its target loses its name.
    (published / "target.yaml").write_text(yaml.safe_dump({"id": target, "name": 77}))
    preview = renderer.render_community(source)
    assert target in preview and "target.html" not in preview

    # A different build can publish a different subset, even with a warm renderer.
    subset = tmp_path / "subset"
    subset.mkdir()
    (subset / source.name).write_text(source.read_text())
    (subset / "local.yaml").write_text(yaml.safe_dump({"id": isolate, "name": "Local"}))
    output = tmp_path / "site" / "communities"
    monkeypatch.setattr(renderer, "_generate_index", lambda *_: None)
    assert renderer.render_all(subset, output) == []
    subset_page = (output / "source.html").read_text()
    assert "isolate.html" not in page
    assert target in subset_page and "target.html" not in subset_page
    assert f'<a href="local.html">{isolate}</a>' in subset_page
    assert (output / "local.html").is_file()


def test_taxonmech_record_route_in_taxonomy_and_cross_mech_links():
    template = CommunityRenderer().env.get_template("community.html")
    taxon = {"preferred_term": "Example", "term": {"id": "NCBITaxon:562", "label": "Example"}}
    page = template.render(
        community={"name": "Example", "taxonomy": [{"taxon_term": taxon}]},
        related_pages={},
    )
    address = 'href="https://culturebotai.github.io/TaxonMech/pages/taxon.html?id=NCBITaxon%3A562"'
    taxonomy = page.split("<h2>Taxonomy</h2>", 1)[1].split("</table>", 1)[0]
    cross_mech = page.split('<section class="cross-mech-section">', 1)[1].split("</section>", 1)[0]
    assert address in taxonomy
    assert address in cross_mech
    assert "/TaxonMech/taxa/" not in page


@pytest.mark.parametrize(
    "number,published",
    [
        pytest.param("562", True, id="published"),
        pytest.param("2", False, id="absent-from-bucket-0000"),
        pytest.param("10239", False, id="unpublished-bucket-0010"),
    ],
)
def test_taxonmech_publication_controls_both_link_locations(number, published):
    identifier = f"NCBITaxon:{number}"
    taxon = {"taxon_term": {"term": {"id": identifier, "label": "Example"}}}
    page = (
        CommunityRenderer()
        .env.get_template("community.html")
        .render(community={"name": "Example", "taxonomy": [taxon]}, related_pages={})
    )
    taxonomy = page.split("<h2>Taxonomy</h2>", 1)[1].split("</table>", 1)[0]
    cross_mech = page.split('<section class="cross-mech-section">', 1)[1].split("</section>", 1)[0]
    assert f'Taxonomy/Browser/wwwtax.cgi?id={number}"' in taxonomy
    for section in (taxonomy, cross_mech):
        if published:
            assert f'/TaxonMech/pages/taxon.html?id=NCBITaxon%3A{number}"' in section
        else:
            assert "/TaxonMech/" not in section
            assert identifier in re.sub(r"<a\b[^>]*>.*?</a>", "", section, flags=re.S)


def test_ncbi_links_name_each_taxon_without_a_taxonmech_page():
    numbers = ("2", "10239")
    taxonomy = [
        {"taxon_term": {"term": {"id": f"NCBITaxon:{number}", "label": "Example"}}}
        for number in numbers
    ]
    template = CommunityRenderer().env.get_template("community.html")
    page = template.render(community={"name": "Example", "taxonomy": taxonomy}, related_pages={})
    base = "https://www.ncbi.nlm.nih.gov/Taxonomy/Browser/wwwtax.cgi?id="
    links = []

    class TaxonomyLinks(HTMLParser):
        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            href = attributes.get("href") or ""
            if tag == "a" and href.startswith(base):
                links.append((href, attributes.get("aria-label")))

    parser = TaxonomyLinks()
    parser.feed(page)
    parser.close()
    assert links == [(base + n, f"NCBI Taxonomy NCBITaxon:{n}") for n in numbers]


def test_published_taxa_require_an_exact_index_destination(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from refresh_taxonmech_links import published_ids

    index = [
        {"identifier": "NCBITaxon:562", "page": "taxon.html?id=NCBITaxon:562"},
        {"identifier": "NCBITaxon:2", "page": "taxon.html?id=NCBITaxon:562"},
        {"identifier": "NCBITaxon:42", "page": "taxon.html?id=NCBITaxon:42"},
    ]
    assert published_ids(index, {"NCBITaxon:562", "NCBITaxon:2", "NCBITaxon:10239"}) == {
        "NCBITaxon:562"
    }


@pytest.mark.parametrize(
    "stem,encoded",
    [("name #1", "name%20%231"), ("name%23", "name%2523")],
)
def test_related_community_filename_is_one_encoded_segment(tmp_path, monkeypatch, stem, encoded):
    target = "CommunityMech:900002"
    source = {
        "id": "CommunityMech:900001",
        "name": "Source",
        "related_communities": [
            {"identifier": target, "relation": "SAME_STUDY_AS", "basis": "SOURCE_STATEMENT"}
        ],
    }
    (tmp_path / "source.yaml").write_text(yaml.safe_dump(source))
    (tmp_path / f"{stem}.yaml").write_text(yaml.safe_dump({"id": target, "name": "Target"}))
    renderer = CommunityRenderer()
    monkeypatch.setattr(renderer, "_generate_index", lambda *_: None)
    output = tmp_path / "site" / "communities"
    assert renderer.render_all(tmp_path, output) == []
    html = (output / "source.html").read_text()
    link = re.search(rf'<a href="([^"]+)">{target}</a>', html)
    assert link and link[1] == f"{encoded}.html"
    url = urlsplit(link[1])
    assert not url.query and not url.fragment
    destination = output / unquote(url.path)
    assert destination.name == f"{stem}.html" and destination.is_file()


@pytest.mark.parametrize("preview", [False, True], ids=["site", "preview"])
def test_bad_sources_do_not_block_community_pages(tmp_path, monkeypatch, capsys, preview):
    sources = tmp_path / "records"
    sources.mkdir()
    monkeypatch.setattr(paths, "KB_COMMUNITIES", sources)
    output = tmp_path / "site" / "communities"
    bad_id = "CommunityMech:900002"
    good = sources / "good.yaml"
    good.write_text(
        yaml.safe_dump(
            {
                "id": "CommunityMech:900001",
                "name": "Good",
                "related_communities": [
                    {"identifier": bad_id, "relation": "SAME_STUDY_AS", "basis": "SOURCE_STATEMENT"}
                ],
            }
        )
    )
    (sources / "list.yaml").write_text("- not a mapping\n")
    (sources / "malformed.yaml").write_text("id: [broken\n")
    unreadable = sources / "unreadable.yaml"
    unreadable.write_text(yaml.safe_dump({"id": bad_id, "name": "Unreadable"}))
    original_open = open

    def deny_one_file(file, *args, **kwargs):
        if file == unreadable:
            raise PermissionError("fixture read denied")
        return original_open(file, *args, **kwargs)

    # Exercise both Path.open and open, even when the test runner can read mode 000.
    monkeypatch.setattr("io.open", deny_one_file)
    monkeypatch.setattr("builtins.open", deny_one_file)
    renderer = CommunityRenderer()
    if preview:
        html = renderer.render_community(good)
    else:
        failures = renderer.render_all(sources, output)
        assert failures == ["list.yaml", "malformed.yaml", "unreadable.yaml"]
        log = capsys.readouterr().out
        assert all(f"{name}:" in log for name in failures)
        assert "fixture read denied" in log
        assert [p.name for p in output.iterdir() if p.suffix == ".html"] == ["good.html"]
        rows = json.loads((output.parent / "communities.json").read_text())
        assert [row["id"] for row in rows] == ["good"]
        html = (output / "good.html").read_text()
    assert bad_id in html and "unreadable.html" not in html


def test_related_link_is_removed_when_the_target_fails_after_discovery(tmp_path, monkeypatch):
    target = "CommunityMech:900002"
    (tmp_path / "first.yaml").write_text(
        yaml.safe_dump(
            {
                "id": "CommunityMech:900001",
                "name": "Source",
                "related_communities": [
                    {"identifier": target, "relation": "SAME_STUDY_AS", "basis": "SOURCE_STATEMENT"}
                ],
            }
        )
    )
    (tmp_path / "target.yaml").write_text(yaml.safe_dump({"id": target, "name": "Target"}))
    output = tmp_path / "site" / "communities"
    renderer = CommunityRenderer()
    render = renderer.render_community

    def fail_target(path, *args, **kwargs):
        if path.stem == "target":
            raise OSError("cannot write target")
        return render(path, *args, **kwargs)

    monkeypatch.setattr(renderer, "render_community", fail_target)
    assert renderer.render_all(tmp_path, output) == ["target.yaml"]
    assert not (output / "target.html").exists()
    html = (output / "first.html").read_text()
    assert target in html and "target.html" not in html


@pytest.mark.parametrize("name_field", ["", "name:", "name: '   '", "name: 77", "name: [Bad]"])
@pytest.mark.parametrize("existing", [False, True])
def test_single_file_rejects_invalid_name_before_writing(
    tmp_path, monkeypatch, capsys, name_field, existing
):
    source = tmp_path / "middle.yaml"
    source.write_text(f"id: CommunityMech:900002\n{name_field}\n")
    output = tmp_path / "site" / "communities"
    output.mkdir(parents=True)
    page = output / "middle.html"
    if existing:
        page.write_bytes(b"previous page\r\n")
    monkeypatch.setattr(sys, "argv", ["render", str(source), "--output-dir", str(output)])

    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 1
    message = capsys.readouterr().err
    assert "middle.yaml: name must be a nonblank string" in message
    if existing:
        assert page.read_bytes() == b"previous page\r\n"
        assert "middle.html remains on disk and is out of date" in message
    else:
        assert not page.exists()
        assert "out of date" not in message


@pytest.mark.parametrize(
    "bad_yaml,preview",
    [
        pytest.param("flag: !!bool maybe", False, id="boolean-site"),
        pytest.param("flag: !!bool maybe", True, id="boolean-preview"),
        pytest.param("date: !!timestamp never", False, id="timestamp-site"),
        pytest.param("date: !!timestamp never", True, id="timestamp-preview"),
        pytest.param("{}", False, id="empty-mapping"),
        pytest.param("id: CommunityMech:900002", False, id="missing-name"),
        pytest.param("id: CommunityMech:900002\nname:", False, id="null-name"),
        pytest.param("id: CommunityMech:900002\nname: ''", False, id="empty-name"),
        pytest.param("id: CommunityMech:900002\nname: 77", False, id="numeric-name"),
        pytest.param("id: CommunityMech:900002\nname: [Bad]", False, id="list-name"),
        pytest.param("id: CommunityMech:900002\nname: '   '", False, id="spaces-only-name"),
        pytest.param("id: CommunityMech:900002\nname: 77", True, id="numeric-name-preview"),
    ],
)
def test_bad_neighbor_is_isolated_before_publication(
    tmp_path, monkeypatch, capsys, bad_yaml, preview
):
    monkeypatch.setattr(paths, "KB_COMMUNITIES", tmp_path)
    bad_id = "CommunityMech:900002"
    good = tmp_path / "good.yaml"
    good.write_text(
        "id: CommunityMech:900001\nname: Good\nrelated_communities:\n"
        f"- identifier: {bad_id}\n  relation: SAME_STUDY_AS\n  basis: SOURCE_STATEMENT\n"
    )
    if "!!" in bad_yaml:
        bad_yaml = f"id: {bad_id}\nname: Bad\n{bad_yaml}"
    (tmp_path / "bad.yaml").write_text(bad_yaml + "\n")
    renderer = CommunityRenderer()
    if preview:
        html = renderer.render_community(good)
    else:
        output = tmp_path / "site" / "communities"
        output.mkdir(parents=True)
        (output / "bad.html").write_text("previous page")
        assert renderer.render_all(tmp_path, output) == ["bad.yaml"]
        log = capsys.readouterr().out
        assert log.count("✗ bad.yaml:") == 1 and "Rendered 1 communities" in log
        assert (output / "bad.html").read_text() == "previous page"
        rows = json.loads((output.parent / "communities.json").read_text())
        assert [row["id"] for row in rows] == ["good"]
        assert bad_id not in (output.parent / "tree.html").read_text()
        html = (output / "good.html").read_text()
    assert bad_id in html and "bad.html" not in html


def test_page_and_index_share_one_read_per_source(tmp_path, monkeypatch):
    first = tmp_path / "first.yaml"
    second = tmp_path / "second.yaml"
    first.write_text("id: CommunityMech:900001\nname: First\n")
    second.write_text("id: CommunityMech:900002\nname: Second\n")
    reads = {first: 0, second: 0}
    original_open = open

    def deny_third_read(file, *args, **kwargs):
        if file in reads:
            reads[file] += 1
            if file == second and reads[file] == 3:
                raise PermissionError("denied on third read")
        return original_open(file, *args, **kwargs)

    monkeypatch.setattr("io.open", deny_third_read)
    monkeypatch.setattr("builtins.open", deny_third_read)
    output = tmp_path / "site" / "communities"
    assert CommunityRenderer().render_all(tmp_path, output) == []
    assert reads == {first: 1, second: 1}
    assert (output / "first.html").is_file() and (output / "second.html").is_file()
    rows = json.loads((output.parent / "communities.json").read_text())
    assert [row["name"] for row in rows] == ["First", "Second"]
