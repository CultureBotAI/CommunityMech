"""No publication PDFs, and no paywalled article bodies, in the repository (#754).

`references_cache/` exists so `linkml-reference-validator` can show that a
snippet really came from the source a record cites. That purpose is served by
abstracts and by open-access full text. It is not served by keeping text we have
no right to redistribute, and the repository is **public**.

What #754 found: 754 cache files and 24 MB committed, with no licence recorded
anywhere and no statement of provenance; a **14 MB Elsevier publication PDF** in
`references_pdfs/`; and three cache files holding non-open-access article bodies,
two of them carrying the publisher's own copyright line.

`scripts/cache_fulltext.py` filters on Europe PMC's OA flag. That does not
verify permission for a particular curator-supplied publication version. These
tests detect PDFs and a rights-marker/body-size pattern; they are regression
heuristics, not an exhaustive license audit.
"""

from __future__ import annotations

import pathlib
import re
import subprocess

import pytest
import yaml

from communitymech.cache_terms import BODY_BYTES, CC, RIGHTS, looks_like_abstract
from communitymech.paths import REPO_ROOT

CACHE = REPO_ROOT / "references_cache"

# A licence belongs to the article only when recorded as such. Older Europe
# PMC copies, e.g. PMID_39111313, may declare it in the article opening.
ARTICLE_TERMS = re.compile(
    r"This is an open access article under the CC BY(?:-NC)? licen[cs]e\b", re.I
)


def _cache_problem(text: str) -> str | None:
    """Check recorded access even if the article has no copyright footer."""
    abstract, marker, body = text.partition("===== OPEN-ACCESS FULL TEXT (Europe PMC ")
    fields = {}
    if abstract.startswith("---\n"):
        header, _, _ = abstract[4:].partition("\n---\n")
        if re.search(r"^(is_open_access|licen[cs]e):", header, re.M):
            fields = yaml.safe_load(header) or {}
    recorded = fields.get("is_open_access") is True and CC.fullmatch(fields.get("license") or "")
    if "is_open_access" in fields and not recorded:
        return "unconfirmed Europe PMC access or licence"
    if marker and RIGHTS.search(body):
        return "publisher rights in the appended article"
    if not RIGHTS.search(abstract) or (not marker and len(text.encode()) <= BODY_BYTES):
        return None
    legacy = not fields and ARTICLE_TERMS.search(body[:4096])
    if marker and looks_like_abstract(abstract) and (recorded or legacy):
        return None
    return "publisher rights outside a verified abstract footer"


def _tracked_publication_pdfs(root: pathlib.Path) -> list[pathlib.Path]:
    """Inspect the Git index, including newly staged files (#2786).

    Private ignored research evidence is not part of the published repository.
    A force-added ignored file is in the index and must still fail this guard.
    """
    paths = subprocess.check_output(
        ["git", "-C", str(root), "ls-files", "--cached", "-z"], text=True
    ).split("\0")
    return sorted(root / path for path in paths if pathlib.Path(path).suffix.lower() == ".pdf")


def _assert_no_publication_pdfs(root: pathlib.Path) -> None:
    pdfs = _tracked_publication_pdfs(root)
    assert pdfs == [], (
        "publication PDFs must not enter the repository Git index (#754, #2786). "
        "Cite the DOI and cache the abstract or the OA full text instead:\n"
        + "\n".join(f"  {path.relative_to(root)}" for path in pdfs)
    )


def test_no_publication_pdfs_are_committed():
    """A PDF of a paper is the least ambiguous form of the problem."""
    _assert_no_publication_pdfs(REPO_ROOT)


def test_pdf_guard_distinguishes_private_evidence_from_the_git_index(tmp_path):
    """An ignored PDF is private; staging or committing one must fail (#2786)."""
    subprocess.run(
        ["git", "init", "--quiet", "--initial-branch=fixture-pdf-guard", str(tmp_path)], check=True
    )
    (tmp_path / ".gitignore").write_text(".temp/\n", encoding="utf-8")
    evidence = tmp_path / ".temp/source.pdf"
    evidence.parent.mkdir()
    evidence.write_bytes(b"%PDF-1.4\nprivate fixture evidence\n")
    _assert_no_publication_pdfs(tmp_path)

    staged = tmp_path / "new publication.PDF"
    staged.write_bytes(b"%PDF-1.4\nstaged fixture\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "--", staged.name], check=True)
    with pytest.raises(AssertionError, match="new publication.PDF"):
        _assert_no_publication_pdfs(tmp_path)

    subprocess.run(
        [
            "git",
            "-C",
            str(tmp_path),
            "-c",
            "user.name=QC fixture",
            "-c",
            "user.email=qc-fixture@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.hooksPath=/dev/null",
            "commit",
            "--quiet",
            "-m",
            "Fixture publication for the negative control",
        ],
        check=True,
    )
    with pytest.raises(AssertionError, match="new publication.PDF"):
        _assert_no_publication_pdfs(tmp_path)
    assert evidence.is_file(), "private source evidence must remain intact"


def test_force_staging_ignored_pdf_is_still_rejected(tmp_path):
    subprocess.run(
        ["git", "init", "--quiet", "--initial-branch=fixture-pdf-guard", str(tmp_path)], check=True
    )
    (tmp_path / ".gitignore").write_text(".temp/\n", encoding="utf-8")
    evidence = tmp_path / ".temp/source.pdf"
    evidence.parent.mkdir()
    evidence.write_bytes(b"%PDF-1.4\nfixture evidence\n")
    subprocess.run(
        ["git", "-C", str(tmp_path), "add", "--force", "--", ".temp/source.pdf"], check=True
    )
    with pytest.raises(AssertionError, match=".temp/source.pdf"):
        _assert_no_publication_pdfs(tmp_path)


def test_no_cache_file_carries_a_publisher_rights_assertion_over_a_body():
    """Check fetched terms separately from the historic size and rights heuristic."""
    offenders = []
    for path in sorted(CACHE.glob("*.md")) + sorted(CACHE.glob("*.txt")):
        problem = _cache_problem(path.read_text(encoding="utf-8", errors="replace"))
        if problem:
            offenders.append(f"{path.name}: {problem}")
    assert not offenders, "Review cache terms before publishing:\n" + "\n".join(offenders)


def test_the_check_can_actually_fail():
    """Pin both predicates against known inputs rather than trusting a green run."""
    assert RIGHTS.search("© 2026 Elsevier Ltd. All rights are reserved, including those for text")
    assert RIGHTS.search("Copyright © 2014, American Association for the Advancement of Science.")
    assert not RIGHTS.search(
        "This is an open-access article distributed under the terms of the CC BY 4.0 licence"
    )
    assert CC.fullmatch("cc by-nc")
    assert not CC.search("Copyright © 2014, American Association for the Advancement of Science.")


@pytest.mark.parametrize(
    "fields",
    [
        "is_open_access: true\nlicense: null",
        "is_open_access: true\nlicense: publisher-specific",
        "is_open_access: false\nlicense: cc by",
    ],
)
def test_recorded_terms_are_checked_without_a_rights_phrase(tmp_path, monkeypatch, fields):
    monkeypatch.setitem(globals(), "CACHE", tmp_path)
    (tmp_path / "paper.md").write_text(
        f"---\n{fields}\n---\nAbstract\n===== OPEN-ACCESS FULL TEXT (Europe PMC PMC1) =====\n"
        + "Plain text. " * 1000
    )
    with pytest.raises(AssertionError, match="paper.md"):
        test_no_cache_file_carries_a_publisher_rights_assertion_over_a_body()


def test_new_terms_cannot_cover_an_earlier_article(tmp_path, monkeypatch):
    monkeypatch.setitem(globals(), "CACHE", tmp_path)
    (tmp_path / "paper.txt").write_text(
        "---\nis_open_access: true\nlicense: cc by\n---\nAbstract\n"
        "Full text (re-fetched via PMC):\nOlder body. All rights reserved.\n"
        "===== OPEN-ACCESS FULL TEXT (Europe PMC PMC1) =====\n" + "Plain text. " * 1000
    )
    with pytest.raises(AssertionError, match="paper.txt"):
        test_no_cache_file_carries_a_publisher_rights_assertion_over_a_body()


@pytest.mark.parametrize(
    "fields,opening,exempt",
    [
        ("", "Figure credit CC BY 4.0", False),
        ("", "References https://creativecommons.org/licenses/by/4.0/", False),
        ("", "This is an open access article under the CC BY-NC license.", True),
        (
            "is_open_access: false\nlicense: cc by",
            "This is an open access article under the CC BY license.",
            False,
        ),
        ("is_open_access: true\nlicense: null", "Figure credit CC BY", False),
        ("is_open_access: true\nlicense: cc by-nc", "Summary", True),
        ("is_open_access: true\nlicense: cc by", "Supplement. All rights reserved", False),
    ],
)
def test_only_article_terms_explain_the_abstract_footer(
    tmp_path, monkeypatch, fields, opening, exempt
):
    monkeypatch.setitem(globals(), "CACHE", tmp_path)
    header = f"---\n{fields}\n---\n" if fields else ""
    abstract = (
        "Abstract. All rights reserved\n===== OPEN-ACCESS FULL TEXT (Europe PMC PMC1) =====\n"
    )
    (tmp_path / "article.txt").write_text(header + abstract + opening + "\n" + "x" * BODY_BYTES)
    if exempt:
        test_no_cache_file_carries_a_publisher_rights_assertion_over_a_body()
    else:
        with pytest.raises(AssertionError, match="article.txt"):
            test_no_cache_file_carries_a_publisher_rights_assertion_over_a_body()
