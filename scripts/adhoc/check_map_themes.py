# /// script
# dependencies = ["playwright>=1.56,<2"]
# ///
"""Run uv run scripts/adhoc/check_map_themes.py against the generated site in Chromium."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

SITE = Path(__file__).resolve().parents[2] / "docs"


def colors(page):
    return page.evaluate(
        """() => ['body', '.site-header', '#search', '.toolbar-btn', '.canvas-wrap',
                   '.facet-opt'].map(selector => {
            const style = getComputedStyle(document.querySelector(selector));
            return [style.color, style.backgroundColor, style.backgroundImage];
        })"""
    )


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        try:
            page = browser.new_page(color_scheme="light")
            base = "https://community.test/"
            page.route("**/*", lambda route: route.abort())
            for name in ("index.html", "text_map.html", "sequence_map.html", "theme-toggle.js"):
                page.route(
                    base + name,
                    lambda route: route.fulfill(path=SITE / route.request.url.rsplit("/", 1)[1]),
                )
            toggle = page.locator(".theme-toggle")
            for width in (390, 1280):
                page.set_viewport_size({"width": width, "height": 850})
                for target in ("text_map.html", "sequence_map.html"):
                    page.goto(base + "index.html")
                    toggle.click()
                    assert page.evaluate("localStorage.getItem('mech-theme')") == "dark"
                    page.locator(f'a[href="{target}"]').first.click()
                    assert page.locator("html").get_attribute("data-theme") == "dark", target
                    dark = colors(page)
                    page.reload()
                    assert colors(page) == dark
                    toggle.click()
                    light = colors(page)
                    assert page.locator("html").get_attribute("data-theme") == "light"
                    for before, after in zip(dark, light, strict=True):
                        assert before != after, (target, width, before)
                    assert page.locator("#map-canvas").is_visible()
        finally:
            browser.close()


if __name__ == "__main__":
    main()
