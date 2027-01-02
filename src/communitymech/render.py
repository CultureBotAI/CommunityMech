"""
HTML rendering for CommunityMech community pages.

Generates individual HTML pages for each community with full metadata,
taxonomy, ecological interactions, and evidence.
"""

import json
import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from communitymech import paths
from communitymech.downstream_diagram import downstream_diagram
from communitymech.paths import DOCS
from communitymech.record_content import (
    FACETS,
    configure_browser,
    content_vector,
    populated_sections,
)


@lru_cache(maxsize=1)
def culturemech_links() -> dict[str, str]:
    return json.loads(Path(__file__).with_name("culturemech-record-links.json").read_text())[
        "links"
    ]


def reference_url(reference: str | None) -> str:
    value = str(reference or "")
    if value.startswith(("https://", "http://")):
        return value
    if re.fullmatch(r"CultureMech:\d{6}", value):
        return culturemech_links().get(value, "")
    if value.startswith("PMID:") and value[5:].isdigit():
        return "https://pubmed.ncbi.nlm.nih.gov/" + value[5:] + "/"
    if re.match(r"(?i)^doi:10\.\d{4,9}/", value):
        return "https://doi.org/" + quote(value.split(":", 1)[1], safe="/():;._-")
    if re.match(r"^GITHUB:[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*(?:/|$)", value):
        return "https://github.com/" + quote(value[7:], safe="/")
    return ""


def reference_link(reference: str | None) -> Markup:
    url = reference_url(reference)
    if url:
        return Markup('<a href="{}" rel="noreferrer">{}</a>').format(url, reference or "")
    if str(reference or "").startswith("CultureMech:"):
        return Markup('{} <span class="muted">(record link unresolved)</span>').format(reference)
    return Markup("{}").format(reference or "")


def _strip_trailing_whitespace(html: str) -> str:
    return "\n".join(line.rstrip() for line in html.split("\n"))


def _community_name(data: dict) -> str:
    """Require the same display name for a page, its links and its index rows."""
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name must be a nonblank string")
    return name


class CommunityRenderer:
    """Render community YAML files to HTML pages."""

    def __init__(self, template_dir: Path | None = None):
        """
        Initialize renderer with Jinja2 environment.

        Args:
            template_dir: Path to templates directory (default: src/communitymech/templates)
        """
        if template_dir is None:
            # Default to templates directory relative to this file
            template_dir = Path(__file__).parent / "templates"

        self.env = Environment(
            loader=FileSystemLoader(str(template_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )
        self.env.filters["reference_link"] = reference_link
        self.env.globals["reference_url"] = reference_url
        published = paths.REPO_ROOT / "conf/taxonmech_published_ids.txt"
        viewer = "https://culturebotai.github.io/TaxonMech/pages/taxon.html?id="
        self.env.globals["taxonmech_links"] = {
            key: viewer + quote(key, safe="")
            for key in published.read_text(encoding="utf-8").splitlines()
            if re.fullmatch(r"NCBITaxon:[0-9]+", key)
        }
        configure_browser(self.env)
        self._tree_dir = template_dir / "mech_tree"

    def _tree_asset(self, name: str, terminator: str) -> str:
        """Read a shared asset literally, without evaluating it as Jinja."""
        text = (self._tree_dir / name).read_text(encoding="utf-8")
        if terminator in text.lower() or (terminator == "-->" and "--!>" in text):
            raise ValueError(f"Cannot embed {name}: would close the surrounding HTML")
        return text

    def render_community(
        self,
        yaml_path: Path,
        output_path: Path | None = None,
        *,
        page_stems: dict[str, str] | None = None,
        community: dict | None = None,
    ) -> str:
        """
        Render a single community YAML to HTML.

        Args:
            yaml_path: Path to community YAML file
            output_path: Path to output HTML file (optional)
            page_stems: Published page stems by record ID for this build
            community: Already loaded record when rendering a site

        Returns:
            Rendered HTML string
        """
        if community is None:
            community = self._read_community(yaml_path)
        _community_name(community)
        # A second link pass must see the same unmodified source as the index.
        community = {**community, **populated_sections(community)}

        # Load template
        template = self.env.get_template("community.html")

        # Render
        html = template.render(
            community=community,
            downstream=downstream_diagram(community),
            source_file=yaml_path.name,
            related_pages=(
                page_stems if page_stems is not None else self._related_pages(yaml_path, community)
            ),
        )

        # Write to file if output path provided
        if output_path:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w") as f:
                f.write(_strip_trailing_whitespace(html))
            print(f"  ✓ {yaml_path.name} → {output_path}")

        return html

    @staticmethod
    def _read_community(path: Path) -> dict:
        with path.open() as f:
            community = yaml.safe_load(f)
        if not isinstance(community, dict):
            raise ValueError("expected a YAML mapping")
        return community

    def _discover_page(
        self, path: Path, stems: dict[str, str], community: dict | None = None
    ) -> dict | Exception:
        """Collect one link destination, keeping the read result for the render loop."""
        try:
            if community is None:
                community = self._read_community(path)
            _community_name(community)
            if community.get("id"):
                stems[str(community["id"])] = path.stem
            return community
        except Exception as exc:
            # Previews skip bad neighbors. A full build reports each failure once.
            return exc

    def _related_pages(self, yaml_path: Path, community: dict) -> dict[str, str]:
        """Standalone previews use the default site, which excludes isolates."""
        if not community.get("related_communities"):
            return {}
        # Only a full build has a shared snapshot. A name can change between previews.
        stems: dict[str, str] = {}
        current = yaml_path.absolute()
        for path in sorted(paths.KB_COMMUNITIES.glob("*.yaml")):
            known = community if path == current else None
            self._discover_page(path, stems, known)
        return stems

    def render_all(
        self,
        communities_dir: Path = Path("kb/communities"),
        output_dir: Path | None = None,
    ) -> list[str]:
        """
        Render all community YAML files to HTML.

        Args:
            communities_dir: Directory containing community YAML files
            output_dir: Directory for output HTML files. Defaults to the repo's
                `docs/communities`, which is git-tracked — a cwd-relative default
                wrote a stray tree wherever the process ran (#407).

        Returns:
            The names of records that failed to render. Their pages are left as
            they were, so a caller that ignores this cannot tell a current tree
            from a stale one.
        """
        output_dir = output_dir if output_dir is not None else DOCS / "communities"
        yaml_files = sorted(communities_dir.glob("*.yaml"))
        # Only these records receive pages. The validation corpus also includes isolates.
        page_stems: dict[str, str] = {}
        records = {path: self._discover_page(path, page_stems) for path in yaml_files}

        print(f"\nRendering {len(yaml_files)} communities to HTML...")

        failed: list[str] = []
        candidates = yaml_files
        while True:
            published = []
            entries = []
            for yaml_file in candidates:
                try:
                    record = records[yaml_file]
                    if isinstance(record, Exception):
                        raise record
                    entry = self._index_entry(yaml_file, record, output_dir)
                    output_file = output_dir / f"{yaml_file.stem}.html"
                    self.render_community(
                        yaml_file, output_file, page_stems=page_stems, community=record
                    )
                except Exception as e:
                    print(f"  ✗ {yaml_file.name}: {e}")
                    failed.append(yaml_file.name)
                else:
                    published.append(yaml_file)
                    entries.append(entry)

            # Even a readable target can fail during rendering or writing. Only
            # repeat when a link destination disappeared, never retry a failed file.
            written = {path.stem for path in published}
            remaining = {key: stem for key, stem in page_stems.items() if stem in written}
            if remaining == page_stems:
                break
            page_stems = remaining
            candidates = published

        # A swallowed failure used to leave the previous page in place and still
        # print "✅ Rendered 312", so `check-docs-current` saw no diff and
        # reported the tree current — green precisely when the regeneration it
        # gates on had not happened (#442 review). Report the real count and
        # exit non-zero.
        rendered = len(yaml_files) - len(failed)
        print(f"\n✅ Rendered {rendered} communities to {output_dir}")
        if failed:
            print(f"❌ {len(failed)} failed to render, so their pages are STALE: {failed}")

        # Generate index page
        self._generate_index(published, output_dir, entries)

        return failed

    @staticmethod
    def _index_entry(yaml_file: Path, data: dict, output_dir: Path) -> tuple[dict, dict]:
        """Prepare both index rows before publishing a detail page."""
        record_id = data["id"]
        name = _community_name(data)

        tree_row = {
            "id": record_id,
            "label": name,
            "group": "Communities",
            "categories": [data.get("community_category") or "Unassigned category"],
            "url": quote((Path(output_dir.name) / f"{yaml_file.stem}.html").as_posix()),
        }
        community = {
            "id": yaml_file.stem,
            "content_vector": content_vector(data),
            "name": name,
            "description": data.get("description", ""),
            "ecological_state": data.get("ecological_state", ""),
            "community_category": data.get("community_category", ""),
            "member_count": len(data.get("taxonomy", [])),
            "metals_present": data.get("metals_present", []),
            "rare_earth_elements_present": data.get("rare_earth_elements_present", []),
            "metal_relevance": data.get("metal_relevance", "NOT_APPLICABLE"),
        }
        return community, tree_row

    def _generate_index(
        self,
        yaml_files: Iterable[Path],
        output_dir: Path,
        entries: list[tuple[dict, dict]] | None = None,
    ) -> None:
        """Generate the site indexes, reusing prepared rows on a full build."""
        yaml_files = list(yaml_files)  # The embedding maps also consume the input.
        if entries is None:
            entries = [
                self._index_entry(path, self._read_community(path), output_dir)
                for path in yaml_files
            ]
        communities = [row for row, _ in entries]
        tree_rows = [row for _, row in entries]
        communities.sort(key=lambda row: (row["name"].casefold(), row["id"]))
        tree_rows.sort(key=lambda row: (row["label"].casefold(), row["id"]))
        output_dir.parent.mkdir(parents=True, exist_ok=True)
        tree = self.env.get_template("tree.html").render(
            tree_rows=tree_rows,
            license_text=self._tree_asset("LICENSE-CODE", "-->"),
            tree_css=self._tree_asset("mech-tree.css", "</style"),
            tree_js=self._tree_asset("mech-tree.js", "</script"),
            adapter_js=self._tree_asset("portable-adapter.js", "</script"),
        )
        (output_dir.parent / "tree.html").write_text(
            _strip_trailing_whitespace(tree), encoding="utf-8"
        )

        # Render the faceted browser (templates/index.html) to docs/browser.html
        taxonomic_count = self._generate_embedding_maps(yaml_files, output_dir)
        browser_template = self.env.get_template("index.html")
        browser_html = browser_template.render(
            taxonomic_count=taxonomic_count,
            communities=communities,
            content_counts=FACETS.counts(row["content_vector"] for row in communities),
        )

        browser_path = output_dir.parent / "browser.html"  # docs/browser.html
        with open(browser_path, "w") as f:
            f.write(_strip_trailing_whitespace(browser_html))

        print(f"  ✓ Generated browser at {browser_path}")

        # Render the landing page (templates/landing.html) to docs/index.html
        landing_template = self.env.get_template("landing.html")
        landing_html = landing_template.render(
            num_communities=len(communities),
            num_categories=len(
                {c["community_category"] for c in communities if c["community_category"]}
            ),
        )

        index_path = output_dir.parent / "index.html"  # docs/index.html
        with open(index_path, "w") as f:
            f.write(_strip_trailing_whitespace(landing_html))

        print(f"  ✓ Generated landing at {index_path}")

        self._generate_downloads(
            [
                {key: value for key, value in row.items() if key != "content_vector"}
                for row in communities
            ],
            output_dir.parent,
        )
        self._generate_schema_and_404(len(communities), output_dir.parent)

    def _generate_downloads(
        self,
        communities: list[dict],
        docs_dir: Path,
    ) -> None:
        """Write docs/communities.json and docs/communities.tsv."""
        import csv

        json_path = docs_dir / "communities.json"
        json_path.write_text(
            json.dumps(communities, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        tsv_path = docs_dir / "communities.tsv"
        fieldnames = [
            "id",
            "name",
            "community_category",
            "ecological_state",
            "member_count",
            "metal_relevance",
            "metals_present",
            "rare_earth_elements_present",
            "description",
        ]
        with open(tsv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, delimiter="\t", lineterminator="\n")
            writer.writerow(fieldnames)
            for row in communities:
                writer.writerow(
                    [
                        row.get("id", ""),
                        row.get("name", ""),
                        row.get("community_category", ""),
                        row.get("ecological_state", ""),
                        row.get("member_count", 0),
                        row.get("metal_relevance", ""),
                        ";".join(str(x) for x in (row.get("metals_present") or [])),
                        ";".join(str(x) for x in (row.get("rare_earth_elements_present") or [])),
                        str(row.get("description", ""))
                        .replace("\t", " ")
                        .replace("\n", " ")
                        .strip(),
                    ]
                )
        print(f"  ✓ Generated bulk exports at {json_path} and {tsv_path}")

    def _generate_schema_and_404(
        self,
        num_communities: int,
        docs_dir: Path,
    ) -> None:
        """Generate docs/schema.html and docs/404.html."""
        from html import escape

        schema_yaml_path = Path(__file__).parent / "schema" / "communitymech.yaml"
        schema_data = yaml.safe_load(schema_yaml_path.read_text(encoding="utf-8"))
        schema_uri = str(schema_data.get("id", "https://w3id.org/communitymech"))
        schema_name = str(schema_data.get("name", "communitymech"))
        schema_desc = str(schema_data.get("description", "")).strip()

        classes = schema_data.get("classes") or {}
        slots = schema_data.get("slots") or {}
        enums = schema_data.get("enums") or {}

        class_rows = []
        for cname, cdef in sorted(classes.items()):
            cdef = cdef or {}
            cdesc = escape(str(cdef.get("description", "")).strip())
            cattrs = ", ".join(sorted((cdef.get("attributes") or {}).keys()))
            class_rows.append(
                f"<tr><th scope='row'><code>{escape(cname)}</code></th>"
                f"<td>{cdesc}</td>"
                f"<td><code>{escape(cattrs)}</code></td></tr>"
            )

        slot_rows = []
        for sname, sdef in sorted(slots.items()):
            sdef = sdef or {}
            sdesc = escape(str(sdef.get("description", "")).strip())
            srange = escape(str(sdef.get("range", "string")))
            slot_rows.append(
                f"<tr><th scope='row'><code>{escape(sname)}</code></th>"
                f"<td><code>{srange}</code></td>"
                f"<td>{sdesc}</td></tr>"
            )
        for cname, cdef in sorted(classes.items()):
            for aname, adef in sorted(((cdef or {}).get("attributes") or {}).items()):
                adef = adef or {}
                adesc = escape(str(adef.get("description", "")).strip())
                arange = escape(str(adef.get("range", "string")))
                slot_rows.append(
                    f"<tr><th scope='row'><code>{escape(cname)}.{escape(aname)}</code></th>"
                    f"<td><code>{arange}</code></td>"
                    f"<td>{adesc}</td></tr>"
                )

        enum_rows = []
        for ename, edef in sorted(enums.items()):
            edef = edef or {}
            edesc = escape(str(edef.get("description", "")).strip())
            pvs = ", ".join(sorted((edef.get("permissible_values") or {}).keys()))
            enum_rows.append(
                f"<tr><th scope='row'><code>{escape(ename)}</code></th>"
                f"<td>{edesc}</td>"
                f"<td><code>{escape(pvs)}</code></td></tr>"
            )

        gh_repo = "https://github.com/CultureBotAI/CommunityMech"
        schema_src = f"{gh_repo}/blob/main/src/communitymech/schema/communitymech.yaml"
        schema_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>CommunityMech — LinkML Schema Documentation</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 0; background: var(--bg-page);
            color: var(--text-primary); line-height: 1.6;
        }}
        .container {{ max-width: 1200px; margin: 0 auto; padding: 2rem 1.5rem; }}
        header, section {{
            background: var(--bg-card); padding: 1.5rem 2rem;
            border-radius: 8px; border: 1px solid var(--border); margin-bottom: 1.5rem;
        }}
        nav a {{
            color: var(--accent); text-decoration: none;
            margin-right: 1rem; font-weight: 600;
        }}
        table {{
            width: 100%; border-collapse: collapse;
            margin-top: 0.75rem; font-size: 0.9rem;
        }}
        caption {{
            text-align: left; font-weight: 600;
            margin-bottom: 0.5rem; color: var(--text-secondary);
        }}
        th, td {{
            text-align: left; padding: 0.6rem 0.75rem;
            border-bottom: 1px solid var(--border); vertical-align: top;
        }}
        thead th {{ background: var(--bg-chip); font-weight: 600; }}
        code {{
            background: var(--bg-chip); padding: 0.12rem 0.35rem;
            border-radius: 4px; font-size: 0.85em;
        }}
        footer {{
            text-align: center; color: var(--text-muted);
            font-size: 0.85rem; padding: 1.5rem 0;
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <nav aria-label="Primary">
                <a href="index.html">Home</a>
                <a href="browser.html">Browse</a>
                <a href="text_map.html">Text Map</a>
                <a href="community_umap.html">Taxonomic UMAP</a>
                <a href="sequence_map.html">Sequence Map</a>
                <a href="community_graph.html">Network</a>
                <a href="schema.html" aria-current="page">Schema</a>
                <a href="https://culturebotai.github.io/mechs/">All Mech projects</a>
            </nav>
            <h1>CommunityMech LinkML Schema Documentation</h1>
            <p>{escape(schema_desc)}</p>
            <p><strong>Schema URI:</strong> <code>{escape(schema_uri)}</code> &bull;
            <strong>Name:</strong> <code>{escape(schema_name)}</code> &bull;
            <a href="{schema_src}">View LinkML YAML source</a></p>
        </header>
        <main>
            <section>
                <h2>Classes ({len(classes)})</h2>
                <table>
                    <caption>LinkML classes defined in the CommunityMech schema</caption>
                    <thead>
                        <tr>
                            <th scope="col">Class</th>
                            <th scope="col">Description</th>
                            <th scope="col">Attributes</th>
                        </tr>
                    </thead>
                    <tbody>
                        {"".join(class_rows)}
                    </tbody>
                </table>
            </section>
            <section>
                <h2>Slots &amp; Class Attributes ({len(slot_rows)})</h2>
                <table>
                    <caption>LinkML slots and class attributes in CommunityMech</caption>
                    <thead>
                        <tr>
                            <th scope="col">Slot / Attribute</th>
                            <th scope="col">Range</th>
                            <th scope="col">Description</th>
                        </tr>
                    </thead>
                    <tbody>
                        {"".join(slot_rows)}
                    </tbody>
                </table>
            </section>
            <section>
                <h2>Enumerations ({len(enums)})</h2>
                <table>
                    <caption>Controlled vocabulary enumerations in CommunityMech</caption>
                    <thead>
                        <tr>
                            <th scope="col">Enumeration</th>
                            <th scope="col">Description</th>
                            <th scope="col">Permissible Values</th>
                        </tr>
                    </thead>
                    <tbody>
                        {"".join(enum_rows)}
                    </tbody>
                </table>
            </section>
        </main>
        <footer>
            <p>CommunityMech Knowledge Base ({num_communities} communities) &bull;
            Schema: <a href="schema.html"><code>{escape(schema_uri)}</code></a> &bull;
            Source: <a href="{gh_repo}">kb/communities/</a> &bull;
            License: BSD-3-Clause</p>
        </footer>
    </div>
    <script src="theme-toggle.js"></script>
</body>
</html>
"""
        schema_path = docs_dir / "schema.html"
        schema_path.write_text(_strip_trailing_whitespace(schema_html), encoding="utf-8")
        print(f"  ✓ Generated schema docs at {schema_path}")

        not_found_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Page Not Found — CommunityMech</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 0; background: var(--bg-page);
            color: var(--text-primary); line-height: 1.6;
        }}
        .container {{ max-width: 800px; margin: 3rem auto; padding: 2rem 1.5rem; }}
        .card {{
            background: var(--bg-card); padding: 2rem;
            border-radius: 10px; border: 1px solid var(--border);
        }}
        nav a {{
            color: var(--accent); text-decoration: none;
            margin-right: 1rem; font-weight: 600;
        }}
        .search-form {{ display: flex; gap: 0.5rem; margin: 1.25rem 0; }}
        .search-form input {{
            flex: 1; padding: 0.65rem 0.9rem;
            border: 1px solid var(--border-strong); border-radius: 6px;
            font-size: 1rem; background: var(--bg-input); color: var(--text-primary);
        }}
        .search-form button {{
            padding: 0.65rem 1.2rem; border-radius: 6px;
            border: 1px solid var(--accent); background: var(--accent);
            color: var(--accent-contrast); font-weight: 600; cursor: pointer;
        }}
        footer {{
            text-align: center; color: var(--text-muted);
            font-size: 0.85rem; padding: 1.5rem 0;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="card">
            <nav aria-label="Primary">
                <a href="index.html">Home</a>
                <a href="browser.html">Browse</a>
                <a href="text_map.html">Text Map</a>
                <a href="community_umap.html">Taxonomic UMAP</a>
                <a href="sequence_map.html">Sequence Map</a>
                <a href="community_graph.html">Network</a>
                <a href="schema.html">Schema</a>
            </nav>
            <h1>Page Not Found (404)</h1>
            <p>The requested CommunityMech page could not be found. Search the curated
            microbial community knowledge base below or navigate to one of the main views:</p>
            <form class="search-form" action="browser.html" method="get" role="search">
                <label for="q404" style="position:absolute;left:-9999px;">Search communities</label>
                <input type="search" id="q404" name="q"
                    placeholder="Search communities by name, taxon, metabolite, or habitat...">
                <button type="submit">Search</button>
            </form>
            <h2>Explore CommunityMech</h2>
            <ul>
                <li><a href="index.html">Landing Page &amp; Overview</a></li>
                <li><a href="browser.html">\
Interactive Community Browser ({num_communities} communities)</a></li>
                <li><a href="text_map.html">Community Text Embedding Map</a></li>
                <li><a href="community_umap.html">Taxonomic UMAP Embedding</a></li>
                <li><a href="sequence_map.html">ESM-2 Protein Sequence Map</a></li>
                <li><a href="community_graph.html">Community Network Graph</a></li>
                <li><a href="schema.html">LinkML Schema Documentation</a></li>
                <li><a href="communities.json">Download All Communities (JSON)</a> &bull;
                <a href="communities.tsv">TSV</a></li>
            </ul>
        </div>
        <footer>
            <p>CommunityMech Knowledge Base ({num_communities} communities) &bull;
            Schema: <a href="schema.html"><code>{escape(schema_uri)}</code></a> &bull;
            Source: <a href="{gh_repo}">kb/communities/</a> &bull;
            License: BSD-3-Clause</p>
        </footer>
    </div>
    <script src="theme-toggle.js"></script>
</body>
</html>
"""
        not_found_path = docs_dir / "404.html"
        not_found_path.write_text(_strip_trailing_whitespace(not_found_html), encoding="utf-8")
        print(f"  ✓ Generated 404 recovery page at {not_found_path}")

    def _generate_embedding_maps(
        self,
        yaml_files: list[Path],
        output_dir: Path,
    ) -> int | None:
        """Render the maps and return the taxonomic coverage when the map is available."""
        repo_root = Path(__file__).resolve().parents[2]
        valid_stems = {p.stem for p in yaml_files}

        taxonomic_count = None
        for filename, label in (
            ("community_umap.html", "PaCMAP"),
            ("community_graph.html", "Layout"),
        ):
            page = output_dir.parent / filename
            if not page.exists():
                continue
            existing = page.read_text(encoding="utf-8")
            match = re.search(r"const communityData = (\[.*?\]);", existing, re.DOTALL)
            if not match:
                continue
            points = json.loads(match[1])
            rows = [row for row in points if row.get("id") in valid_stems]
            if filename == "community_umap.html":
                taxonomic_count = len(rows)
            # Keep the saved projection byte for byte unless a record disappeared.
            payload = (
                match[1]
                if len(rows) == len(points)
                else json.dumps(rows, indent=2, ensure_ascii=False)
            )
            html = self.env.get_template("community_umap.html").render(
                num_communities=len(rows),
                total_communities=len(valid_stems),
                community_data_json=payload.replace("</", "<\\/"),
                projection_label=label,
            )
            page.write_text(_strip_trailing_whitespace(html) + "\n", encoding="utf-8")
            print(f"  ✓ Generated {page}")

        corpus_json_path = repo_root / "data" / "embeddings" / "corpus_map.json"
        if corpus_json_path.exists():
            corpus_data = json.loads(corpus_json_path.read_text(encoding="utf-8"))
            points = [
                {
                    **pt,
                    "neighbors": [
                        nn for nn in (pt.get("neighbors") or []) if nn.get("id") in valid_stems
                    ],
                }
                for pt in (corpus_data.get("points") or [])
                if pt.get("id") in valid_stems
            ]
            corpus_payload = {
                **corpus_data,
                "count": len(points),
                "points": points,
            }
            text_map_template = self.env.get_template("text_map.html")
            text_map_html = text_map_template.render(
                corpus_map=corpus_payload,
                corpus_map_json=json.dumps(corpus_payload, ensure_ascii=False).replace(
                    "</", "<\\/"
                ),
            )
            text_map_path = output_dir.parent / "text_map.html"
            text_map_path.write_text(_strip_trailing_whitespace(text_map_html), encoding="utf-8")
            print(f"  ✓ Generated text embedding map at {text_map_path}")

        seq_json_path = repo_root / "data" / "embeddings" / "sequence_map.json"
        if seq_json_path.exists():
            seq_data = json.loads(seq_json_path.read_text(encoding="utf-8"))
            records = []
            for rec in seq_data.get("records") or []:
                comms = [c for c in (rec.get("communities") or []) if c.get("id") in valid_stems]
                records.append(
                    {
                        **rec,
                        "communities": comms,
                        "n_communities": len(comms),
                    }
                )
            seq_payload = {
                **seq_data,
                "count": len(records),
                "records": records,
            }
            seq_map_template = self.env.get_template("sequence_map.html")
            seq_map_html = seq_map_template.render(
                sequence_map=seq_payload,
                sequence_map_json=json.dumps(seq_payload, ensure_ascii=False).replace("</", "<\\/"),
            )
            seq_map_path = output_dir.parent / "sequence_map.html"
            seq_map_path.write_text(_strip_trailing_whitespace(seq_map_html), encoding="utf-8")
            print(f"  ✓ Generated sequence embedding map at {seq_map_path}")
        return taxonomic_count


def main():
    """CLI for HTML rendering."""
    import argparse

    parser = argparse.ArgumentParser(description="Render community YAML files to HTML")
    parser.add_argument(
        "yaml_file",
        nargs="?",
        help="Path to single community YAML file (optional)",
    )
    parser.add_argument(
        "--communities-dir",
        default="kb/communities",
        help="Directory containing community YAML files",
    )
    parser.add_argument(
        "--output-dir",
        default=str(DOCS / "communities"),
        help="Output directory for HTML files",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Render all communities",
    )

    args = parser.parse_args()

    renderer = CommunityRenderer()

    if args.yaml_file:
        # Render single file
        yaml_path = Path(args.yaml_file)
        output_path = Path(args.output_dir) / f"{yaml_path.stem}.html"
        try:
            renderer.render_community(yaml_path, output_path)
        except ValueError as exc:
            message = f"{yaml_path.name}: {exc}\n"
            if output_path.is_file():
                message += f"Old page {output_path.name} remains on disk and is out of date.\n"
            parser.exit(1, message)
    else:
        # Render all files
        failed = renderer.render_all(
            communities_dir=Path(args.communities_dir),
            output_dir=Path(args.output_dir),
        )
        if failed:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
