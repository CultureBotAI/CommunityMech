"""Repo-anchored locations for the artifacts this package reads and writes (#407).

Several defaults were plain relative strings — ``Path("reports")``,
``"references_cache"``, ``"docs/communities"`` — resolved against the *working
directory*. Run from anywhere but the repo root they wrote stray trees, and the
targets are git-tracked, so a caller could also overwrite committed files.

The sharpest case was the literature cache. `LiteratureFetcher` defaulted to
``references_cache`` and `mkdir`-ed it, so running from another directory created
a second, empty cache and re-fetched from PubMed and CrossRef — a silent cache
miss and billed network traffic, not merely an untidy tree. The committed cache
exists for reproducibility; a miss defeats it quietly.

Anchoring on ``__file__`` assumes the package is imported from a source checkout.
That is how this repo installs today (editable) and how `scripts/` already
resolves its own paths — but `pyproject.toml` does declare a setuptools build and
a console script, so a wheel install is a supported build even if nobody uses it.
Under one, ``parents[2]`` lands in ``site-packages``' parent and every constant
here would point somewhere nobody looks, which for the literature cache means a
silent re-fetch into a directory destroyed on the next venv rebuild.

`looks_like_a_checkout()` makes that loud rather than silent; callers that care
can check it. It is deliberately not raised at import time, because importing a
path module should not be able to break an otherwise working install.
"""

from __future__ import annotations

from pathlib import Path

# src/communitymech/paths.py -> src/communitymech -> src -> <repo>
REPO_ROOT = Path(__file__).resolve().parents[2]

REFERENCES_CACHE = REPO_ROOT / "references_cache"
REPORTS = REPO_ROOT / "reports"
DOCS = REPO_ROOT / "docs"
KB_COMMUNITIES = REPO_ROOT / "kb" / "communities"
DATA_ISOLATES = REPO_ROOT / "data" / "isolates"
KB_TAXA = REPO_ROOT / "kb" / "taxa"


# The prefix casing a cache filename must use, keyed by the lowercase form.
# DERIVED from the citations, not chosen: a `doi:` reference makes the stem
# `doi_`, a `PMID:` reference `PMID_`, and an article-linked `GITHUB:` reference
# makes `GITHUB_`.
#
# Defined here because two things need it and must not disagree --
# `scripts/normalize_cache_names.py`, which renames, and
# `tests/test_reference_cache_names_are_case_exact.py`, which checks. A second
# copy is how #690's split survived a rename: the repo-side writer was fixed and
# the upstream one, which nobody had listed, went on producing `DOI_*` (#697).
CANONICAL_CACHE_PREFIXES: dict[str, str] = {
    "doi": "doi",
    "github": "GITHUB",
    "pmid": "PMID",
}

# Prefixes that exist on disk and that NO record cites: 20 `pmc_`, 9
# `europepmc_`, 6 `epmc_`, 3 `openalex_`, 1 `semanticscholar_`. Nothing in this
# repository writes or resolves them, so there is no citation to derive a
# "correct" casing from and renaming them would be a guess dressed as a rule.
# Listed so the checker knows they were considered rather than overlooked.
UNRESOLVED_CACHE_PREFIXES: frozenset[str] = frozenset(
    {"pmc", "europepmc", "epmc", "openalex", "semanticscholar"}
)


def reference_cache_stem(reference: str) -> str:
    """Use the local citation spelling. The CLI wrapper handles normalized DOI: reads."""
    return reference.strip().replace(":", "_").replace("/", "_")


def validator_cache_paths(cache: Path, reference: str) -> tuple[Path, Path | None]:
    """Return the validator's preferred path and any text file hidden by Markdown."""
    stem = reference_cache_stem(reference)
    md, txt = cache / f"{stem}.md", cache / f"{stem}.txt"
    if md.is_file():
        return md, txt if txt.is_file() else None
    return txt, None


def validator_markdown_body(path: Path) -> str:
    """Read the validator-visible body, excluding front matter and title metadata."""
    text = path.read_text(errors="replace")
    if text.startswith("---"):
        body = text.split("---", 2)[-1]
        if "\n## Content" in body:
            return body.split("\n## Content", 1)[1].partition("\n")[2]
        return body
    # Legacy files have a metadata block before the first blank line.
    header, separator, body = text.partition("\n\n")
    return body if separator and ":" in header else text


def canonical_cache_name(name: str) -> str | None:
    """The name this cache file should have, or None if it is already right.

    Only the prefix is normalised. The rest of a DOI-derived stem is
    case-SIGNIFICANT -- `10.1134/S0026261716060059` is a real DOI whose suffix
    is uppercase -- so lowercasing the whole filename would break resolution
    rather than fix it.
    """
    if "_" not in name:
        return None
    prefix, rest = name.split("_", 1)
    if prefix.lower() in UNRESOLVED_CACHE_PREFIXES:
        return None
    canonical = CANONICAL_CACHE_PREFIXES.get(prefix.lower())
    if canonical is None or canonical == prefix:
        return None
    return f"{canonical}_{rest}"


def default_record_roots() -> list[Path]:
    """Every directory holding `MicrobialCommunity` records, in one place.

    The validators, the term checks and the network audit each need this list,
    and each used to carry its own copy. They drifted: `data/isolates/**` was
    added to `validate_strict`, `validate-all`, `validate-terms-all` and
    `validate-references-all`, but the network auditor kept its own
    `Path("kb/communities")` default and never saw an isolate's interactions
    (#350).

    Defining it once does not by itself keep a *new* directory in step — that is
    what `tests/test_record_roots_are_shared.py` is for — but it removes the
    copies that made the drift invisible.
    """
    return [KB_COMMUNITIES, DATA_ISOLATES]


def record_files() -> list[Path]:
    """Every `MicrobialCommunity` record file, across every root (#689).

    `default_record_roots()` answers "which directories"; almost every caller
    then writes the same `for root in ...: root.glob("*.yaml")` line. Eleven test
    modules skipped that step entirely and globbed `kb/communities` alone --
    correct-looking, and blind to 4 records carrying 66 snippets, 3 interactions
    and 3 GTDB groundings.

    One function so the loop is written once, and so a module that wants both
    roots cannot get half of them by writing slightly less code than the module
    next to it.
    """
    return [path for root in default_record_roots() for path in sorted(root.glob("*.yaml"))]


def record_path(name: str) -> Path | None:
    """Resolve a record filename against every root, for named fixtures."""
    for root in default_record_roots():
        candidate = root / name
        if candidate.is_file():
            return candidate
    return None


def taxon_descriptor_roots() -> list[Path]:
    """Every directory whose records can carry a `TaxonDescriptor` (#656).

    A superset of `default_record_roots()`, and a different question. That list
    answers "where do `MicrobialCommunity` records live"; this one answers "where
    can a `gtdb_classification` be", which the schema decides:

        MicrobialCommunity.taxonomy[].taxon_term -> TaxonDescriptor
        CommonTaxon.taxon_term                   -> TaxonDescriptor

    and `TaxonDescriptor` carries `gtdb_grounding_status`, `gtdb_candidates` and
    `gtdb_classification`. `CommonTaxon` records live in `kb/taxa`, so a GTDB
    gate that sweeps only the community roots cannot see a grounding there.

    Three such gates did exactly that, each with its own
    `RECORD_DIRS = ("kb/communities", "data/isolates")`. It was harmless only by
    accident: `kb/taxa` holds 2 records with 0 `gtdb_classification` blocks
    today, so there was nothing to miss. The first taxon record to gain one would
    have been skipped by all three, silently and with a clean report.

    Kept separate from `default_record_roots()` rather than widening it: callers
    that mean "community records" — the network auditor, `validate_strict` — must
    not start sweeping a different root class by side effect.
    """
    return [KB_COMMUNITIES, DATA_ISOLATES, KB_TAXA]


def looks_like_a_checkout() -> bool:
    """Is `REPO_ROOT` really the repo, or did a wheel install fool `__file__`?"""
    return (REPO_ROOT / "pyproject.toml").is_file() and (REPO_ROOT / "kb").is_dir()
