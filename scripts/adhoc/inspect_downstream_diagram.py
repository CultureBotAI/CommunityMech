"""Print native link counts and view digests for the record-diagram PR, 2026-12-11.

Input: one or more community YAML paths. Output: ID, edge count and SHA-256 for
each record's rendered source/target pairs, in record order. Writes no files.
"""

import argparse
from pathlib import Path

import yaml

from communitymech.downstream_diagram import downstream_pairs, fingerprint


def check_browser(page_path, pairs, executable):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable)
        for width in (390, 1280):
            context = browser.new_context(
                viewport={"width": width, "height": 844}, java_script_enabled=False
            )
            context.route("https://**", lambda route: route.abort())
            page = context.new_page()
            page.goto(page_path.resolve().as_uri(), wait_until="domcontentloaded")
            region = page.get_by_role("region", name="Scrollable downstream interaction graph")
            region.scroll_into_view_if_needed()
            region.focus()
            assert region.evaluate("e => e === document.activeElement")
            assert region.evaluate("e => e.getBoundingClientRect().right <= innerWidth + 1")
            edges = region.locator("path.downstream-edge")
            assert edges.evaluate_all(
                "edges => edges.map(e => [e.dataset.source, e.dataset.target])"
            ) == [list(pair) for pair in pairs]
            assert edges.evaluate_all(
                "edges => edges.every(e => e.getAttribute('marker-end') === 'url(#downstream-arrow)')"
            )
            assert region.locator("g.downstream-node").evaluate_all("""nodes => nodes.every(n => {
                    const box = n.querySelector('rect').getBBox();
                    const label = n.querySelector('text').getBBox();
                    return label.x >= box.x && label.x + label.width <= box.x + box.width;
                })""")
            context.close()
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records", type=Path, nargs="+")
    parser.add_argument(
        "--browser", type=Path, help="Verify the generated records with this Chromium executable"
    )
    args = parser.parse_args()
    for path in args.records:
        record = yaml.safe_load(path.read_text())
        pairs = downstream_pairs(record.get("ecological_interactions") or [])
        print(record["id"], len(pairs), fingerprint(pairs))
        if args.browser:
            check_browser(Path("docs/communities") / (path.stem + ".html"), pairs, args.browser)


if __name__ == "__main__":
    main()
