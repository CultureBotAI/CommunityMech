# Community taxonomic maps

Open the [PaCMAP view](community_umap.html) or the [network layout](community_graph.html) to compare communities by their declared taxa. The historical URL for the PaCMAP view contains `umap`. Both views use the same selected records and KG-Microbe vectors.

## Coverage

The [landing page](index.html) gives the number of current communities on the maps and the catalogue total. Each map gives the plotted and assessed counts for its saved snapshot. The [coverage report](taxonomic_coverage.json) lists the declared and matched taxon IDs and selection decision for each assessed community, including those left out.

Coverage is the fraction of **distinct** declared NCBI taxon IDs with vectors. The community vector averages the matched declarations, including repeats. The maps show an approximation of that vector space in two dimensions.

## Explore and rebuild

Search by record name or filter by category to highlight matching points. Open **View data as table** below the plot for links to all plotted communities, including those dimmed by a filter. The [color guide](UMAP_COLOR_GUIDE.md) explains the legend. The [quick start](UMAP_QUICK_START.md) documents the input files, the coverage threshold, both layout methods and the command to rebuild the published pair.
