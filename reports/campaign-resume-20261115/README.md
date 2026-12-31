# Fresh M5 campaign preparation

This prepares the original all-record campaign after the Phase 2 work. It does not start a scientific review, execute the first record's gates, or claim that Phase 2 QC passed. The earlier checkout and stalled session are preserved. At the original preparation checkpoint, no earlier private checkpoint payload was copied into this fresh campaign checkout. The later approved Phase 2 private-checkpoint transfer concerns a separate checkout; it is not excluded by this historical statement ([2847](https://github.com/CultureBotAI/CommunityMech/issues/2847)).

The new `review/campaign-resume-20261115` branch started at public Phase 2 revision `012d755bdf591e1f0e814fddb52b0ad0aeddabaa` and merged the independently reviewed inventory commit `b2d452dac68593e13c709ef049542d8a480b102f`. The first [native inventory](inventory-001/README.md) binds that merge, `13175fbaf1f3446d8e59823d7aa9640f8868ef51`. When main merged the earlier work, a direct reconciliation conflicted with the later reviewed corrections. The untouched conflict status/diff/parents were retained privately and that merge alone was aborted. Merging the reviewed inventory branch's reconciled ancestry then produced `0fa50e5928139fcf852f6a82b3eca41d258a71cd`, containing main `6097f1ad3d47424b3cc092fc24cdb869aee5b539`, with no tracked tree change from the first snapshot.

The [second native inventory](inventory-002/README.md) binds that exact reconciled revision. Its ignored/hidden-inclusive inventory contains 549 records and 292 validated bundles. Of the records, 287 appear in a validated bundle, 250 have an assessed scientific declaration, and 118 match a completed full-scope **record-kind** declaration with no selector. There are 262 unlisted records. These distinct criteria overlap; they are not evidence of whole-corpus scientific approval. The original [scope recovery](../m5-resume-20261115/scope-recovery.md) and first inventory remain unchanged.

## First record only

The recovered path order begins with `kb/communities/Ecoli_Bifidobacterium_bifidum_Infant_gut_HMO_Mutualism_Coculture.yaml`, CommunityMech:000296. Its current SHA256 is `31e420e8e1553817b77ff5bde0d4229ee09eca2cbf62e5d6524a275801475627`. It has two members, three interaction nodes and two reciprocal arrows. Historical cohort prose mentioning the identifier does not add a validated record target; the native ledger lists no retained occurrence for this path.

The primary article is [PMID 42020426 / PMC13103366](https://pmc.ncbi.nlm.nih.gov/articles/PMC13103366/), DOI `10.1038/s41467-026-71764-7`. The retained article cache is 89,171 bytes, SHA256 `b9d67d6a9cceb1a072d6cfdf08d59a7c4b5edadb1759fa46bfb54aa05744d1fc`. Its main text follows the abstract despite its abstract-only declaration; [2828](https://github.com/CultureBotAI/CommunityMech/issues/2828) owns that bounded provenance check. [1428](https://github.com/CultureBotAI/CommunityMech/issues/1428) owns experimental strain identity and the distinct 0.1% screening/0.5% coculture conditions. The earlier graph correction under [1425](https://github.com/CultureBotAI/CommunityMech/issues/1425) is retained, including the pH-constrained spent-medium assay and uncertain cysteine release route.

The prepared source helper anonymously fetches one fixed Europe PMC article, verifies its PMID/PMCID/DOI and Results/Methods body, and writes only a new private XML, paragraph/asset inventory and hash receipt. Separate visual figures, supplements and source data are not silently treated as inspected. The [source plan](source-plan-m5-001.json) is preparation evidence, not a completed download.

The [gate plan](gate-plan-m5-001.json) wraps the unchanged reviewed native runner for this one record and source. It specifies a verified private cache copy, six existing local ontology adapters, nine scoped native gates and a separate actual assertion-comparison measurement. Wrapper and launcher hashes are part of the input binding. The gate suite remains unrun pending the Phase 2 technical handoff; there is no batch path.

The dedicated M5 environment was installed with `uv sync --frozen --extra dev --offline`. No credentials were read or embedded. Twelve offline source-identity/output/gate-scope controls [passed on M5](preparation-guards-m5-001.log.txt); all four preparation file hashes match the reviewed local copies. Local Black, Ruff and shell syntax checks passed. The preparation code received an independent read-only review before its first live source call.

## Primary-source canary — 03:31 UTC

After publication of preparation commit `ce5c79738e4ad5217ec4e9f41bdcc44ce1ce3414`, the [committed-revision plan](source-plan-m5-002.json) and one real source call used the same M5 interpreter, helper and exclusive output. The [metadata receipt](source-capture-m5-001.json) verifies the article identity, source persistence and unchanged canonical record/cache hashes. Article XML is 188,780 bytes (SHA256 `a100510b84bb68dbb4e1fe1163a1dcaaf2167566fc43b7bcf3740901ac385447`), paragraph JSON is 61,650 bytes, and the asset inventory is 9,573 bytes. A direct post-run check found 52 paragraph entries and four main-figure entries; all three artifacts were nonempty and the tracked worktree stayed clean.

The XML, paragraph text and asset inventory remain in the fresh M5 private namespace `.temp/campaign-resume-20261115/hmo-source-001/`. Only metadata receipts are published. This canary proves one article's acquisition and persistence through the planned path. Visual figures, supplements and source data are inventoried but not downloaded or scientifically assessed. No further source acquisition, scientific review, record gate suite or campaign batch ran at this checkpoint. The scientific review canary and its immutable native save remain later work after the Phase 2 technical handoff.

## Asset preparation — 04:17–04:19 UTC

The later [source preparation and claim map](hmo-source-claim-map-001.md) retains the earlier checkpoint unchanged. A separately reviewed, persisted [Figure 4 canary](hmo-assets-figure-canary-002.json) preceded [seven further primary assets](hmo-assets-required-001.json): the other main figures, Supplementary Information, the supplementary-file description, microscopy Supplementary Data 5 and Source Data workbook. Actual figure pixels and bounded supplement/source-data content were inspected; the claim map distinguishes those reads from remaining full-review work.

Failed acquisition assumptions and reader provenance controls are recorded under [2843](https://github.com/CultureBotAI/CommunityMech/issues/2843) and [2845](https://github.com/CultureBotAI/CommunityMech/issues/2845), with both failed and corrected attempts preserved. The record/cache remain unchanged. No campaign record gates or native scientific review save ran; this preparation does not advance the campaign.

## Receipt checks after the independent review

The November captures checked HTTP 200 for assets, allowed hosts, size limits,
JATS byte counts where present, file formats and persisted hashes. The JPEG
check used dimensions and Pillow verification. Full pixel decoding came later
(#2994). PDF inspection included text extraction. The XLSX check read the sheet
index. Those receipts still describe the original runs.

The offline recheck matched all eight entries to their plans and size limits.
All four JPEGs match their declared scaled dimensions. The three PDFs and one
workbook match their JATS byte counts. JATS supplied no byte counts for the
figures. The receipts contain neither HTTP length headers nor the underlying
files, so they cannot establish transport completeness or independently
reproduce the hashes, pixel decoding or workbook checks.

New captures compare every asset body with HTTP `Content-Length` when present
before writing the file or issuing a receipt (#3001).

The original workbook receipt lists 14 worksheet names. New XLSX captures
also check every ZIP member's checksum, match the opened worksheets to the
declared index and read all rows of each sheet before issuing a receipt
(#3002). This verifies readability without recalculating formulas.

All eight recorded final URLs exactly match their planned URLs. The original
helper checked the final host and recorded the address. New captures reject
any different final URL, even on an allowed host (#2843).

The original XML capture checked article identity, structure and persisted
hashes. Its receipt records the requested URL but cannot establish the HTTP
status or final address. New XML captures require HTTP 200, the exact requested
URL and a matching length when the server supplies one.

The canary launcher invokes the checkout's `.venv/bin/python` directly and
inherits the caller's `PATH`. Put Git and the other gate tools on that path
before invoking the launcher.
