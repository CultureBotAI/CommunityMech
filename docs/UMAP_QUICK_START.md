# CommunityMech embedding maps

[Taxonomic map](community_umap.html) · [Network layout](community_graph.html) · [Coverage by community](taxonomic_coverage.json) · [Text map](text_map.html) · [Protein sequence map](sequence_map.html)

Both taxonomic views use the same communities and source vectors. Hover over a point for the number of distinct taxon IDs matched. Click to open the record or use the linked table below the plot. Search and filters can be shared in the URL.

## Reference inputs

[The reference manifest](https://github.com/CultureBotAI/CommunityMech/blob/main/conf/embedding_references.json) gives filenames, byte sizes, model names, dimensions and SHA-256 digests. Keep the original files outside Git. A snapshot can cover fewer records than the current catalogue.

| View | Reference | Unit |
| --- | --- | --- |
| Taxonomic map and network | KG-Microbe DeepWalk SkipGram Ensmallen v3, 26 June 2026, 512 dimensions | NCBI taxon |
| Record text | BAAI/bge-small-en-v1.5, 384 dimensions | 458 saved record descriptions |
| Protein sequence | facebook/esm2_t33_650M_UR50D, 1,280 dimensions | 27 protein accessions |

The [original KG-Microbe digest](https://github.com/CultureBotAI/CommunityMech/issues/936) identifies the degree-normalized v3 source. The December 2026 structure-only trial uses 64 dimensions and a training split of a May 2026 graph with growth edges removed. Its optional pin supports checking coverage only. It cannot be used to publish these maps.

## Rebuild both taxonomic views

Use the locked Python environment, Just and Graphviz with `sfdp` on PATH. Set the path to a directory containing the original files. The default is `data/embeddings`.

```sh
export COMMUNITYMECH_EMBEDDINGS=/path/to/references
just verify-embeddings --plan
just verify-embeddings
just gen-umap
uv run pytest tests/test_embedding
```

The plan checks filenames and sizes. Verification reads the files and checks their digests. For text and protein it checks the archived projections, model, row order, vector norms and nearest neighbors. To check one input, pass `--only taxonomic`, `--only text` or `--only protein`. For a separate comparison directory use `COMMUNITYMECH_EMBEDDINGS=/path/to/trial just verify-embeddings --only structure-only`.

`just gen-umap` needs only the taxonomic input. It streams the compressed file and bypasses pickle caches. It checks the generated pages against record links before replacing both HTML files and the coverage report. Changes to the source require a reviewed manifest update and a full rebuild. For a template-only change use `uv run python scripts/refresh_retained_map_pages.py` to preserve the verified points. The text and sequence projections have separate refresh cycles. Update their manifest pins when replacing those snapshots.

## What a point means

Each YAML file in `kb/communities/` contributes at most one point. Divide the number of matched distinct NCBITaxon IDs by the number of distinct IDs declared, including unmatched IDs. A community needs at least one match and at least 50% coverage. The JSON report lists every community in the snapshot, including excluded ones. Missing IDs indicate a coverage gap in the source.

The community vector averages matched declarations, preserving repeats. Two strains sharing an ID contribute two rows to the mean and one distinct ID to coverage. The receipt lists the total occurrences of each repeated ID in `repeated_ids`. It counts rows lacking an NCBITaxon ID separately in `rows_without_ncbi_id`. These rows enter neither the mean nor the ID coverage denominator.

Both layouts use L2-normalized means and seed 42. PaCMAP uses PCA initialization. The network uses Graphviz sfdp on the union of each community’s 15 nearest neighbors. Nearby points can suggest records to compare. Distances in two dimensions are approximate and positions can change between builds. The historical URL and coordinate field names still say UMAP.

## Browser checks

With Playwright and Google Chrome available, run these commands from the checkout.

```sh
uv run --with playwright python scripts/adhoc/verify_taxonomic_maps.py --canary
uv run --with playwright python scripts/adhoc/verify_taxonomic_maps.py
```

For the released site, append `--base https://culturebotai.github.io/CommunityMech/` to check the same selection and interactions against the local receipt.
