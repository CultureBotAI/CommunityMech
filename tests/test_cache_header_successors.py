"""Check the current corpus and the bounded scope of each metadata repair."""

from pathlib import Path

import pytest
from cache_header_successor import corrections, reviewed_cache

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def checker(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    import check_cache_headers

    return check_cache_headers


def test_tracked_headers(checker):
    assert checker.main() == 0


@pytest.mark.parametrize(
    ("header", "body"),
    [
        ("abstract_only", "===== OPEN-ACCESS FULL TEXT (Europe PMC PMC1) =====\nArticle"),
        ("abstract", "Full text (re-fetched yesterday)\nArticle"),
        ("abstract_only", "## Primary-source excerpts\nSelected passage"),
        ("full_text", "## Cached Evidence Snippets\nSnippet"),
        ("abstract_and_full_text", "Abstract"),
        ("abstract_and_full_text", "===== OPEN-ACCESS FULL TEXT (Europe PMC PMC1) =====\n"),
    ],
)
def test_detect_stale_coverage(checker, header, body):
    assert list(checker.problems(f"---\ncontent_type: {header}\n---\n{body}"))


def test_scope_and_attribution(checker):
    marker = "\n===== OPEN-ACCESS FULL TEXT (Europe PMC PMC1) =====\n"
    article = marker + "Journal of Examples PMC1 Smith Alex Brown Pat"
    assert list(checker.problems("Source: Wrong, 2024.\n" + article))
    assert list(checker.problems("---\nauthors: [Jones P, White A]\n---\n" + article))
    assert not list(checker.problems("---\nauthors: [Smith A, Brown P]\n---\n" + article))
    assert not list(checker.problems("Source: Journal of Examples, 2024.\n" + article))
    assert not list(checker.problems("---\ncontent_type: abstract_only\n---\nAbstract"))
    assert not list(checker.problems("content_type: abstract_only\n" + article))


def test_cache_chain(checker):
    rows = corrections()
    assert rows
    for path, row in rows.items():
        previous = reviewed_cache(ROOT, path, row["original_sha256"])
        assert list(checker.problems(previous.decode())), path


@pytest.mark.parametrize(
    "path", ["references_cache/PMID_42020426.md", "references_cache/PMID_32855308.md"]
)
def test_reviewed_cache_still_rejects_other_edits(path):
    old = corrections()[path]["original_sha256"]
    current = (ROOT / path).read_bytes()
    reviewed_cache(ROOT, path, old)
    with pytest.raises(AssertionError):
        reviewed_cache(ROOT, path, "0" * 64)
    for bad in (current + b"!", current.replace(b"PMID:", b"OTHER:", 1)):
        assert bad != current
        with pytest.raises(AssertionError):
            reviewed_cache(ROOT, path, old, current=bad)
