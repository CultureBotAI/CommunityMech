# Check the catalogue and taxonomic filters

Open the [record browser](browser.html), the [taxonomic map](community_umap.html) and the [network layout](community_graph.html). Start each page with no search or filters. The [home page](index.html) gives the catalogue and plotted totals.

## On all three pages

- [ ] The browser counts every community. Each map counts only the communities marked as selected in the [coverage report](taxonomic_coverage.json).
- [ ] Search for `Richmond`. Check the result count, then clear the search to restore the full set.
- [ ] Under **Category**, select **AMD**, then add **DIET**. A result can belong to either category. Add an **Ecological State** to narrow those results further.
- [ ] Check the active filters. Remove one with its ×, then use **Clear All** to return to the starting count.

## In the browser

- [ ] Only matching cards remain visible. After clearing the other filters, expand **Metals**, select a metal and check that it narrows the results. Clear it before comparing the browser with a map.

## On the two maps

- [ ] Choose **Origin** to filter by where the community came from. Matching points stay bright and other points fade. The [color guide](UMAP_COLOR_GUIDE.md) explains the colors and shapes.
- [ ] Expand **View data as table** below the plot. It lists the entire plotted set even while a filter is active. Follow a community name to its record.
- [ ] With a filter active, change **Color by** and **Size by**. The match count should stay the same. Check the legend against the selected color field.
- [ ] Zoom in, change a filter and check that the view stays in place.

## On narrow and wide screens

- [ ] Collapse and expand the category filter. The controls should stay usable on a phone and a desktop.
- [ ] Repeat the search and reset checks in Chromium, Firefox and Safari.
