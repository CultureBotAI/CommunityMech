"""Check tracked reference headers against retained source sections, offline.

Run python scripts/check_cache_headers.py. This flags contradictions, not missing
bibliography or completeness. A marker cannot prove a complete paper. Review the
actual payload before correcting a header, especially for selected excerpts.
"""

import hashlib
import re
import subprocess
import unicodedata
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
FULL = re.compile(r"^(?:===== OPEN-ACCESS FULL TEXT \(|Full text \(re-fetched).*$", re.M)
EXCERPT = re.compile(r"^(?:## .*excerpt|===== .*EXCERPT|## Public Supplement)", re.I | re.M)
# #2361 independently established that these two unqualified sections are
# selections. Bind that finding to the payload, never to an identifier or size.
EXCERPT_DIGESTS = {
    "d4ae6bfbb17ad12d4c9fe91d56e93b9245f45d30ec03c7b7b501d7ab31c3932b",  # PMID 42388034
    "28189217f9726fd4ccdadd25d386641c53811f2c3f57bfceca9797556d364fd3",  # PMID 42627158
}


def normalized(text):
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD", text).lower())


def problems(text):
    header = {}
    if text.startswith("---\n"):
        block, end, text = text[4:].partition("\n---\n")
        if not end:
            yield "unterminated header"
            return
        header = yaml.safe_load(block) or {}
    kind = header.get("content_type", "")
    full = FULL.search(text)
    if full:
        article = text[full.end() :].strip()
        if not article:
            yield "empty article section"
        elif "selected support sections" in full[0] or (
            hashlib.sha256(article.encode()).hexdigest() in EXCERPT_DIGESTS
        ):
            yield "full-text sentinel on selected sections"
    if kind in {"abstract", "abstract_only", "unavailable"} and (full or EXCERPT.search(text)):
        yield f"{kind} despite appended material"
    if kind == "abstract_and_full_text" and not full:
        yield "missing full-text section"
    if not full and "## Cached Evidence Snippets" in text and kind != "selected_excerpts":
        yield "only selected snippets retained"
    if (
        not full
        and kind.startswith("full")
        and (
            EXCERPT.search(text)
            or "The following sentences are quoted verbatim" in text
            or ("TY  - JOUR" in text and "PMID:" in text)
        )
    ):
        yield "excerpts or citation export labelled full text"

    # Europe PMC's flattened XML starts with the journal, identifiers and byline.
    # Check the two ends of the byline, without treating article citations as authors.
    if full and "(Europe PMC PMC" in full[0]:
        front = normalized(text[full.end() : full.end() + 6000])
        source = re.search(r"^Source: (.+), \d{4}\.$", text[: full.start()], re.M)
        journal = source[1] if source else header.get("journal")
        if journal and normalized(journal) not in front:
            yield "journal absent from article metadata"
        authors = header.get("authors")
        if authors and any(
            normalized(a.split()[0]) not in front for a in (authors[0], authors[-1])
        ):
            yield "first or last author absent from article metadata"


def main():
    files = subprocess.check_output(["git", "ls-files", "-z", "--", "references_cache"], cwd=ROOT)
    paths = files.decode().split("\0")[:-1]
    failures = 0
    for path in paths:
        errors = list(problems((ROOT / path).read_text(encoding="utf-8")))
        if errors:
            print(f"{path}: {', '.join(errors)}")
            failures += 1
    print(f"{failures} flagged among {len(paths)} tracked files")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
