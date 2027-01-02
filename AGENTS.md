# CLAUDE.md

This file is read by Codex and Antigravity directly and by Claude Code through
the `CLAUDE.md` symlink; keep it the only root instruction file. Project skills
live in `.claude/skills/` and are exposed at `.agents/skills/` for Codex and Antigravity.

## Project model

CommunityMech is a LinkML knowledge base of microbial communities. Curated YAML
is the canonical record format; validators, Python models, HTML, and KGX files
are derived products. It runs as a source checkout: `communitymech.paths`
anchors the KB, reference cache, reports, and generated site to the checkout.
Do not assume an installed wheel has those repository data paths (packaging
decision: issue #668).

Before changing anything:

- Read any applicable `AGENTS.md` plus this file.
- Inspect `git status` and preserve unrelated or uncommitted user work.
- Work in a dedicated branch/worktree for multi-file changes.
- Never read, print, modify, or commit `.env` or credential values.
- Do not make network calls, spend provider credits, or apply generated curation
  unless the task authorizes it.
- Commands that invoke `deep-research-client` or Edison require Python 3.12+, an
  available provider, and appropriate authorization. They can incur cost. Use a
  dry run before an authorized call.

## Fact-based answers only

Never state a comparison, count, status, or historical claim without having
verified it in the current conversation via a tool call (`gh`, `git`, `grep`,
`Read`, etc.). "I recall," "this is typically the case," a prior summary, an
earlier read of a `kb/` record, or an earlier claim in this conversation is not
verification: the KB, issue tracker, and generated artifacts change between
turns and across concurrent sessions. Tracking issues with checklists (for
example #669) record priority and sequencing, not current state; re-fetch with
`gh issue view` before citing what is open, closed, or "done". If a claim can't
be verified this session, say so ("I did not check X") instead of presenting a
plausible guess as fact.

## Canonical and generated files

| Path | Role | Editing rule |
|---|---|---|
| `src/communitymech/schema/communitymech.yaml` | Main LinkML schema | Edit first for model changes |
| `src/communitymech/schema/mech_shared.yaml` | Shared discussion types | Keep synchronized with its canonical source |
| `src/communitymech/schema/history.yaml` | Vendored history schema | Do not diverge casually from shared tooling |
| `src/communitymech/datamodel/communitymech.py` | Generated Python model | Never hand-edit; run `just gen-python` |
| `kb/communities/` | Canonical community records | Root class `MicrobialCommunity` |
| `data/isolates/` | Additional community records | Root class `MicrobialCommunity` |
| `kb/taxa/` | Reusable taxon/gene records | Root class `CommonTaxon` |
| `references_cache/` | Committed evidence source text | Preserve source/provenance boundaries |
| `history/` | Append-only curation provenance | Never revise old history entries |
| `src/communitymech/templates/` | HTML templates | Regenerate committed HTML after edits |
| `docs/` | Published GitHub Pages tree and guides | Do not hand-edit generated community pages |
| `scripts/` | Repository curation utilities | Not part of the public package API |

The generated datamodel and published HTML are tracked. `just clean` must never
delete them.

## Environment

- Maintained development and CI runtime: Python 3.13; package metadata floor: Python 3.10+.
  CI runs each test tier on that one version (`.python-version` locally; workflows
  pin 3.13); the `requires-python` floor is not a promise of a CI matrix. Add
  another CI version only for a documented dependency or consumer requirement.
- Ordinary tests use cached ontology databases and report skips for missing builds.
  GitHub enables downloads for the full ontology-backed suite. To run that mode locally,
  use `COMMUNITYMECH_ONTOLOGY_DOWNLOADS=1 just test`. A cold cache can require about
  24 GB under `~/.data/oaklib`. Set `PYSTOW_HOME` to use another volume.
- Use `uv` (do not add `requirements.txt`) and `just`; install development
  dependencies with `just install`. Black and Ruff, line length 100; mypy over `src/`.
- `just gen-qc-dashboard`, `just knowledge-gap-scan`, `just gen-discussions-data`,
  and `just new-history` need a sibling `culturebotai-claw` checkout: they
  resolve `CLAW_SRC` (default `../../culturebotai-claw/src`) and fail if absent.

The reusable backlog condition is in `prompts/backlog-loop-goal.md`.
Kept under 4000 characters for /goal, it is measured on the trimmed string. Claude Code
rejects an over-long condition rather than truncating it.

## Schema and ontology invariants

- Taxa use NCBITaxon; environments use ENVO; chemicals/metabolites use CHEBI;
  biological processes use GO; anatomy uses UBERON; cells use CL; experimental
  concepts may use OBI.
- Ontology values use `{id, label}` pairs. The `label` is the canonical ontology
  label; curator wording belongs in `preferred_term` or notes.
- A pairwise ecological interaction normally names source and target taxa from
  the record taxonomy. Community-level interactions use `scope` and optionally
  `participating_taxa`.
- `kb/taxa` records need the taxon recipes `just validate-taxa` and `just validate-terms-taxa`.
- A host is never a `taxonomy` member (#319). Name it in `host` (NCBITaxon under
  Eukaryota; PO/UBERON sites and stages), and give its role in an interaction
  with `host_participation`, not `source_taxon`/`target_taxon`.
- Soils go in `soils` with ENVO soil classes and measured values as `Quantity`
  (number plus UO unit), never strings. Liquid and agar media stay in
  `growth_media`.
- Link records with `related_communities`. Membership relations between two
  records that both name every strain use `basis: SHARED_STRAIN_DESIGNATIONS`,
  and `just validate-strict` recomputes them; otherwise quote the source with
  `basis: SOURCE_STATEMENT`. Add the inverse link on the target in the same
  change. Rules and examples: `docs/HOST_SOIL_AND_RELATED_COMMUNITIES.md`.

## Evidence policy

Every curated claim should have evidence at the assertion it supports. This is
a curation policy, not a blanket schema guarantee: taxonomy, interaction, and
environment evidence lists are optional in LinkML. Schema validity alone does
not prove evidence completeness.

An `EvidenceItem` requires:

- a stable `PMID:`, `doi:`, or supported dataset reference;
- `supports`;
- `evidence_source`;
- an exact supporting `snippet`.

The pinned reference validator matches committed article caches (abstracts and
cached open-access full text), not separate supplementary files. Preserve
supplementary text separately and report supplement-only validator failures
explicitly; source-specific routing is tracked in #1996. Do not paraphrase a
snippet, combine non-contiguous text, remove meaningful bracketed text, or move
supplement text into the article cache. If support is absent, omit the claim or
record uncertainty instead of weakening the validator.

`just qc-references` is separate from `just qc`: it can use the network and the
corpus has a known evidence-repair backlog (#417). It is not a CI gate.

## Editing a community or taxon record

Use [curate-yaml-record](.claude/skills/curate-yaml-record/SKILL.md) when the
request is to audit or improve one named community, isolate, or reusable taxon
record; it is read-only for review requests. Use
[review-yaml-category](.claude/skills/review-yaml-category/SKILL.md) when the
request is to audit a coherent community, isolate, or reusable taxon category
without editing records, including member selection and lump/split boundaries.
Before record or category reviews, read [docs/record-reviews.md](docs/record-reviews.md).

1. Read the target, schema, and strong neighboring records.
2. Check whether the same taxon should reference a reusable record in `kb/taxa`.
3. Make the smallest source-supported change; preserve experimental context and
   do not generalize strain-pair evidence to a natural community.
4. Verify CURIEs and canonical labels from authoritative local/source data.
5. Add evidence at each changed assertion.
6. Create a new append-only history record following `history/README.md`.
7. Run focused validators, review the diff, then run the proportional wider checks.
8. If a community record or renderer changed, regenerate/check `docs/`.

Never change the schema, validator, exception list, threshold, or baseline merely
to make generated prose pass. Raw reports under `research/` are not
schema-compliant deliverables. Verify each accepted taxon, strain, metabolite,
condition, causal direction, accession, citation, and snippet before curating it
into YAML. Record LLM assistance in the new history entry.

## Validation and generated outputs

Common: `just test`, `just lint`, `just validate FILE`, `just validate-strict FILE`,
`just validate-gtdb FILE`, `just validate-gtdb-domain FILE`, `just validate-terms FILE`,
`just validate-references-explained FILE`, `just validate-history PATH`, `just qc`,
`just gen-python`, `just gen-html`, and `just check-docs-current` (the drift
gate after community or template edits). Corpus validators, KGX, browser and
UMAP outputs, deep-research ranking and dry runs, and a focused-test example:
[docs/agents/commands.md](docs/agents/commands.md).

`just qc` runs lint, pytest, schema validation, closed-schema/cross-field checks,
GTDB checks, scalar checks, and ontology-term checks. Evidence/reference checking
is deliberately outside it. `just kgx-export` uses the custom Python emitter
under `src/communitymech/export/`; it is not a Koza transform.

## Proving a gate can fail

Gate tests here are defended by mutation testing. Before writing or changing a
gate test or a `test_the_check_can_actually_fail`, mutation-testing any check,
or writing a guard that skips or exempts by substring, read and follow the five
numbered rules in [docs/agents/gate-mutation-testing.md](docs/agents/gate-mutation-testing.md).
**A guard may narrow, never excuse:** a substring may decide what a guard LOOKS
AT; it must never decide that something is FINE (#700).

## Code changes

- Keep reusable runtime code under `src/communitymech/` (console entry point:
  `src/communitymech/cli.py`); keep one-off curation workflows under `scripts/`.
- Add regression tests for the failure being fixed, including command/CI wiring
  when relevant.
- Preserve vendored byte-identical files and their synchronization guards.
- Finish with focused tests, `just lint`, `git diff --check`, and the widest
  validation justified by the change.
