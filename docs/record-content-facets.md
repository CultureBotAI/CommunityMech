# Record content in the CommunityMech browser

Each card in the [community browser](browser.html) shows which optional sections readers will find on its detail page. The same three fields can be filtered in the **Record content** group, including alongside an existing search or category. Each option reports its count across the complete release.

| Card cell | What counts as recorded | Recorded | Not recorded |
| --- | --- | ---: | ---: |
| Data | An associated dataset with a title or accession | 133 | 379 |
| Res | An external resource with a name or resource identifier | 271 | 241 |
| Rel | A related community entry with an identifier | 11 | 501 |

These counts cover all 512 community records at `7f44cde7`. The generator reads each complete source record. An empty section therefore means **Not recorded** on this page. All three content checks were assessed for this release. State, abbreviations and full labels are also included in the static HTML.

Run `just gen-html` and `python scripts/adhoc/check_browser_content.py` to compare the cards with every linked detail page. To exercise the filters, mobile drawer, bookmark restoration and JavaScript-disabled cards in Chrome, run `uv run --no-project --with playwright python scripts/adhoc/check_browser_content.py --browser`.

The profile and source predicates live in `src/communitymech/record_content.py`. The shared renderer is pinned under `src/communitymech/claw_facets`; its `REVISION` records the exact upstream commit. To refresh, run `python PATH_TO_CLAW/src/kg_microbe_browser/facets.py refresh --claw PATH_TO_CLAW --revision FULL_COMMIT_SHA --dest src/communitymech/claw_facets`, regenerate the site, and repeat the source and browser checks.
