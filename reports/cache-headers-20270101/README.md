# Cache metadata corrections, 2027-01-01

Run `python scripts/check_cache_headers.py` at the repository root for the
offline check. It reads the tracked inventory, including legacy text, supplements
and JSON. It reports contradictions where the file has a comparable declaration
or labelled section. It checks explicit excerpt boundaries and looks for the
journal and first and last author tokens in the opening Europe PMC text where
available. A clean result cannot certify every author, complete retrieval,
licensing, or support for a record. Inspect the actual section before deciding
what the header should say.

## What changed

The unit of coverage is the assembled cache file. Retrieval details on the
existing sections still describe their original sources. No retrieval date
was reset. A main article does not establish access to supplements, image
pixels or raw data. Existing separately labelled fragments stay in place.
For instance, PMID 38273328 already had a Table S4 identity excerpt and
PMID 33125214 had a Figure S2 fragment. Neither represents a complete supplement.

* PMID 37747940 has the journal title PLOS Biology in the retained XML for
  [PMC10553843](https://pmc.ncbi.nlm.nih.gov/articles/PMC10553843/).
* The author order for PMID 34022966 follows the retained PMC8141241 byline
  and page 1 of the [publisher PDF](https://doi.org/10.1186/s40168-020-00957-z).
* The TXT section labels for PMIDs 42388034 and 42627158 reflect the selected
  passages documented in [issue 2361](https://github.com/CultureBotAI/CommunityMech/issues/2361).
  PMIDs 42482240 and 42655905 already identified selected support sections
  inside a full-text label. All four now use the selected-excerpts delimiter.
  The snippet audit excludes these passages from independent retrieval coverage.
* The Frontiers appendix for DOI 10.3389/fmars.2022.962071 is one Methods
  sentence (batch 44). The historical Markdown delimiter remains in the payload.
  The declaration describes excerpts. Likewise the Science article for
  PMID 32855308 has bounded author-manuscript excerpts (batch 116).

## Rechecking a pinned file

The successor manifest binds each path to its original and current SHA-256,
the unchanged article bytes, and the SHA-256 of its native edit receipt under
`history/other`. Each receipt gives both file digests, the source and the
changed field or scope. Review ledgers and older receipts remain immutable.
A full-history checkout with the baseline commit is required for
`pytest tests/test_cache_header_successors.py`.

For YAML caches, hash the bytes after the closing front-matter delimiter.
The guard also compares all header bytes outside the authorized field.
For the plain journal header, omit the single Source line's text. For TXT,
omit only the opening section label up to the source parenthesis. The source
attribution, both sides of the boundary and all article bytes are compared.
The guard verifies the historical bytes from Git against the review digest
before returning them to any test that inspects an old prefix.

The follow-up in `licence-successor.json` links the first header correction
for PMID 32855308 to its version-specific notes. The earlier OpenAlex lookup
concerned the [EPFL submitted version](http://infoscience.epfl.ch/record/280191).
[Cambridge](https://doi.org/10.17863/CAM.60679) marks the accepted manuscript
as open access and states “All rights reserved”. The verifier reconstructs
the first correction from the baseline and checks both receipts, both file
digests and the unchanged article body before returning the review input.
