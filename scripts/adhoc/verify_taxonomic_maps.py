"""CommunityMech #900/#936, 2027-01-01. Check generated or hosted maps with Playwright.

Input: docs/taxonomic_coverage.json and local pages, or their published equivalents.
Output: selection and interaction checks per layout and viewport on stdout.
"""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urljoin

DOCS = Path(__file__).resolve().parents[2] / "docs"


def require_success(response, url, *, allow_not_modified=False):
    if url.startswith(("http://", "https://")):
        if (
            response is None
            or response.url != url
            or not (response.ok or (allow_not_modified and response.status == 304))
        ):
            raise ValueError(f"Unsuccessful or redirected request for {url}")


def check(page, base, name, width, ids, sha256):
    from playwright.sync_api import expect

    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    url = urljoin(base, name)
    response = page.goto(url)
    require_success(response, url)
    if url.startswith(("http://", "https://")):
        assert hashlib.sha256(response.body()).hexdigest() == sha256, "Unexpected hosted HTML"
    points = page.locator("#umap-plot .point")
    expect(points).to_have_count(len(ids))
    assert points.evaluate_all("nodes => nodes.map(el => el.__data__.id)") == ids
    links = page.locator("#data-table-body a").evaluate_all(
        "nodes => nodes.map(el => el.getAttribute('href')).sort()"
    )
    assert links == sorted(f"communities/{key}.html" for key in ids)
    assert page.evaluate(
        "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    ), "overflow"
    assert points.evaluate_all("""nodes => nodes.every(el => {
            const plot = el.ownerSVGElement.getBoundingClientRect();
            const box = el.getBoundingClientRect();
            const x = box.left + box.width / 2, y = box.top + box.height / 2;
            return box.width > 0 && box.height > 0 && x >= plot.left && x <= plot.right
                && y >= plot.top && y <= plot.bottom;
        })"""), "invalid or clipped point"
    page.locator("#umap-plot").scroll_into_view_if_needed()
    # Select a reachable partially covered record, including when several marks overlap.
    point = points.evaluate_all("""nodes => {
            for (const el of nodes) {
                const d = el.__data__, box = el.getBoundingClientRect();
                const x = Math.round(box.left + box.width / 2);
                const y = Math.round(box.top + box.height / 2);
                if (d.num_taxa_missing && document.elementFromPoint(x,y) === el)
                    return {...d, x, y};
            }
        }""")
    assert point, "no reachable partially covered point"
    page.mouse.move(point["x"], point["y"])
    tip = page.locator(".tooltip")
    expect(tip).to_contain_text(point["name"])
    expect(tip).to_contain_text(f"({point['num_taxa_found']} of {point['num_taxa']})")
    expect(tip).to_have_css("opacity", "1")
    box = tip.bounding_box()
    viewport = page.evaluate(
        "() => [document.documentElement.clientWidth, document.documentElement.clientHeight]"
    )
    assert box and 0 <= box["x"] <= viewport[0] - box["width"]
    assert 0 <= box["y"] <= viewport[1] - box["height"]
    target = urljoin(base, point["url"])
    with page.expect_navigation(url=target) as navigation:
        page.mouse.click(point["x"], point["y"])
    require_success(navigation.value, target)
    expect(page.locator("h1").first).to_be_visible()
    require_success(page.goto(url), url, allow_not_modified=True)
    if width <= 700:
        page.locator(".filter-sidebar-toggle").click()
    page.locator("#search").fill(point["id"])
    expect(page.locator("#results-count")).to_have_text("1")
    expect(page.locator(".point.highlighted")).to_have_count(1)
    assert page.locator(".point.highlighted").evaluate("e => e.__data__.id") == point["id"]
    filtered = page.url
    require_success(page.reload(), filtered, allow_not_modified=True)
    if width <= 700 and not page.locator("dialog[open]").count():
        page.locator(".filter-sidebar-toggle").click()
    expect(page.locator("#search")).to_have_value(point["id"])
    expect(page.locator("#results-count")).to_have_text("1")
    assert not errors, errors
    print(name, width, len(ids), "points and links verified. Hover, click, search, reload OK.")


def main():
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=DOCS.as_uri() + "/")
    parser.add_argument("--canary", action="store_true")
    args = parser.parse_args()
    base = args.base.rstrip("/") + "/"
    report = json.loads((DOCS / "taxonomic_coverage.json").read_text())
    with sync_playwright() as runner:
        if base.startswith(("http://", "https://")):
            url = urljoin(base, "taxonomic_coverage.json")
            client = runner.request.new_context()
            response = client.get(url)
            require_success(response, url)
            published = response.json()
            assert published == report, "Hosted receipt differs from reviewed release"
            report = published
            client.dispose()
        ids = [key for key, row in report["communities"].items() if row["selected"]]
        assert ids and len(ids) == report["selected_count"]
        browser = runner.chromium.launch(channel="chrome")
        for name in report["pages"]:
            for width in (390, 320, 1360):
                page = browser.new_page(viewport={"width": width, "height": 890})
                page.set_default_timeout(7000)
                check(page, base, name, width, ids, report["pages"][name]["sha256"])
                page.close()
                if args.canary:
                    return
        browser.close()


if __name__ == "__main__":
    main()
