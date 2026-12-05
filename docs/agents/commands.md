# Command reference

Moved from the root `AGENTS.md` (which Claude Code reads as `CLAUDE.md`); the
rules these commands serve stay there. Read it when validating a record, taxon,
or history entry; running tests, lint, or corpus QC; regenerating the Python
model, site, browser, KGX, or UMAP outputs; or ranking deep-research providers
and preparing a dry run. The `justfile` (`just --list`) is authoritative.

## Validation commands

```bash
just test
just lint
just validate FILE
just validate-strict FILE
just validate-gtdb FILE
just validate-gtdb-domain FILE
just validate-terms FILE
just validate-references-explained FILE
just validate-history PATH
```

Corpus-level validation:

```bash
just validate-all
just validate-taxa
just validate-terms-all
just validate-terms-taxa
just qc
just qc-references
```

Use a focused test during development:

```bash
uv run pytest tests/test_datamodel.py::test_name -v
```

`just qc` runs lint, pytest, schema validation, closed-schema/cross-field checks,
GTDB checks, scalar checks, and ontology-term checks. Evidence/reference checking
is deliberately outside it.

## Generated outputs

```bash
just gen-python
just gen-html
just check-docs-current
just gen-browser
just kgx-export
just kgx-validate
```

- `just gen-html` renders the committed `docs/` site.
- `just check-docs-current` is the drift gate after community or template edits.
- `just gen-umap` needs a large local embedding artifact that is absent in CI.
- `just kgx-export` uses the custom Python emitter under
  `src/communitymech/export/`; it is not a Koza transform.

## Deep research

Provider ranking is read-only and does not call a provider:

```bash
just deep-research-providers
just deep-research-provider claude_code ecological_mechanism
```

Commands that invoke `deep-research-client` or Edison require Python 3.12+, an
available provider, and appropriate authorization. They can incur cost. Use a
dry run before an authorized call:

```bash
just research-community claude_code CommunityMech:000164 --dry-run
```
