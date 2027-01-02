#!/usr/bin/env python3
"""Clarify reference-validator diagnostics and its issue-count summary.

The upstream "Total checks" counter counts reported issues, not examined
excerpts (#257/#1469). Relabel it without inferring coverage from a clean run.

The upstream validator annotates every failed match with

    (note: only abstract available for PMID:X, full text may contain this excerpt)

which is a claim about the **cache**. What it actually knows is "I could not
match this snippet". When the full text *is* cached the note is simply false, and
it sends the reader to `cache-fulltext` after a gap that does not exist — that
cost a full canary cycle on #259.

The wording lives upstream in `linkml-reference-validator`, so this does not fix
it there. It reads the validator's output and replaces the note with what the
cache actually supports, which is the part a curator needs in order to act:

  quote only in hidden .txt -> fix the shadowing Markdown cache
  no full-text marker   -> the note is TRUE; fetching may help
  full text cached, and
    the snippet elides with ".." or "…"  -> a legitimate stitched quote that this
        validator cannot match by construction; `evidence_snippet_audit.py`
        accepts it, so nothing needs doing
    a near-miss on spacing              -> a PDF/XML extraction artefact
        (RENDERING); do NOT edit the snippet to match the cache
    otherwise                           -> compare the reported text with the
        original snippet, including literal brackets (#2785)

Usage:
    just validate-references FILE 2>&1 | uv run python scripts/annotate_reference_errors.py
"""

from __future__ import annotations

import pathlib
import re
import sys

from communitymech.paths import validator_cache_paths, validator_markdown_body

REPO = pathlib.Path(__file__).resolve().parent.parent
CACHE = REPO / "references_cache"
FULL_TEXT_MARKERS = ("===== OPEN-ACCESS FULL TEXT", "Full text (re-fetched")

_NOTE = re.compile(r"\(note: only abstract available for (?P<ref>[^,]+), full text may[^)]*\)")
_SNIPPET = re.compile(r"not found as substring: '(?P<snippet>.*?)'(?:\s|$)")
_ISSUE_COUNT = re.compile(r"^([ \t]*)Total checks: ([0-9]+)[ \t]*(\r?\n)?$")


def cached(reference: str) -> tuple[str, bool]:
    """(text, has_full_text) for a reference as the validator names it."""
    path, _ = validator_cache_paths(CACHE, reference)
    if not path.is_file():
        return "", False
    body = (
        validator_markdown_body(path) if path.suffix == ".md" else path.read_text(errors="replace")
    )
    return " ".join(body.split()), any(m in body for m in FULL_TEXT_MARKERS)


def diagnose(reference: str, snippet: str) -> str:
    text, full = cached(reference)
    flat = " ".join(snippet.split())
    if not flat:
        return "no excerpt in the diagnostic. Check the original snippet against the source"
    visible, hidden = validator_cache_paths(CACHE, reference)
    if hidden and flat not in text and flat in " ".join(hidden.read_text(errors="replace").split()):
        return (
            f"quote found in {hidden.name}, shadowed by {visible.name}. "
            "The validator reads Markdown first. Complete or remove the stale Markdown file"
        )
    if not full:
        return f"only the abstract is cached for {reference}; try `just cache-fulltext {reference}`"

    if flat in text:
        return f"reported text is present in {reference}. Check the original snippet"

    if re.search(r"\.\.+|…", snippet):
        fragments = [f.strip() for f in re.split(r"\.\.+|…", flat) if f.strip()]
        if fragments and all(f in text for f in fragments):
            return (
                f"stitched quote — every fragment is in the cached full text of {reference}, "
                f"but this validator matches whole substrings only. "
                f"evidence_snippet_audit.py accepts it; nothing to do"
            )

    # A near-miss on spacing is the documented RENDERING class: the curator read
    # a rendered page and the extractor closed a subscript up, or vice versa.
    if re.sub(r"\s+", "", flat) in re.sub(r"\s+", "", text):
        return (
            f"whitespace-only difference from the cached full text of {reference} — a PDF/XML "
            f"extraction artefact (RENDERING). Do NOT edit the snippet to match the cache"
        )

    # The configured matcher preserves brackets. A gap in a diagnostic
    # cannot tell us what the curator wrote or why matching failed (#2785).
    return (
        f"reported text is absent from the cached full text of {reference}. "
        "A curator should compare the original snippet, including literal brackets"
    )


def main() -> int:
    replaced = 0
    in_summary = False
    relabeled = False
    for line in sys.stdin:
        if line.strip() == "Validation Summary:":
            in_summary = True
        if in_summary and _ISSUE_COUNT.fullmatch(line):
            line = _ISSUE_COUNT.sub(r"\1Reported validation issues: \2\3", line)
            relabeled = True
        match = _NOTE.search(line)
        if match:
            snippet_match = _SNIPPET.search(line)
            snippet = snippet_match.group("snippet") if snippet_match else ""
            line = line.replace(match.group(0), f"(note: {diagnose(match.group('ref'), snippet)})")
            replaced += 1
        sys.stdout.write(line)
    if replaced:
        print(
            f"\n[annotate] rewrote {replaced} misleading 'only abstract available' note(s) (#496)"
        )
    if relabeled:
        print(
            "\n[annotate] This is not a count of checked excerpts (#1469). "
            "Native Discussion evidence coverage remains incomplete (#476)."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
