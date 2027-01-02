"""Cache coverage must follow the retained text, without rewriting it."""

from pathlib import Path

import pytest
import yaml


@pytest.fixture
def writer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import cache_fulltext

    return cache_fulltext


@pytest.mark.parametrize("route", ["pmid", "doi", "file"])
@pytest.mark.parametrize(
    ("kind", "section"),
    [
        (b"abstract_only", b""),
        (b"abstract_only", b"===== OPEN-ACCESS FULL TEXT EXCERPT (Manuscript) ====="),
        (
            b"abstract_with_selected_author_manuscript_excerpts",
            b"===== OPEN-ACCESS FULL TEXT EXCERPT (Manuscript) =====",
        ),
        (b"abstract_and_methods_excerpts", b"===== OPEN-ACCESS FULL TEXT (Frontiers) ====="),
    ],
)
def test_append_updates_only_header(tmp_path, monkeypatch, writer, route, kind, section):
    monkeypatch.setattr(writer, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(writer, "_pmcid", lambda _: ("PMC42", True, "cc by"))
    text = "Main text. " * 50
    monkeypatch.setattr(writer, "_fulltext", lambda _: text)
    cache = writer._doi_cache_path("10.1234/test") if route == "doi" else tmp_path / "PMID_42.md"
    original = (
        b"---\r\ncontent_type: " + kind + b"\r\n---\r\n"
        b"Abstract\r\ncontent_type: abstract_only  \r\n" + section
    )
    if section:
        original += b"\r\nSelected sentence.\r\n"
    cache.write_bytes(original)
    source = tmp_path / "paper.txt"
    source.write_text(text)
    append = {
        "pmid": lambda: writer.cache_one("42"),
        "doi": lambda: writer.cache_one_doi("10.1234/test"),
        "file": lambda: writer.cache_from_file("42", source),
    }[route]

    assert append().startswith("[cached]")
    result = cache.read_bytes()
    expected = original.replace(kind, b"abstract_and_full_text", 1)
    if kind.endswith(b"_excerpts"):
        expected = expected.replace(b"---\r\n", b"---\r\nbefore_full_text: " + kind + b"\r\n", 1)
    if route != "file":
        terms = b'is_open_access: true\r\nlicense: "cc by"\r\n'
        expected = expected.replace(b"---\r\n", b"---\r\n" + terms, 1)
    assert result.startswith(expected)
    assert writer.MARKER.encode() in result
    assert text.strip().encode() in result
    assert append().startswith("[ok]")
    assert cache.read_bytes() == result


@pytest.mark.parametrize("route", ["pmid", "file"])
def test_append_keeps_lookup_and_manuscript_notes_separate(writer, monkeypatch, tmp_path, route):
    monkeypatch.setattr(writer, "CACHE_DIR", tmp_path)
    cache = tmp_path / "PMID_32855308.md"
    original = (Path(__file__).resolve().parents[1] / "references_cache" / cache.name).read_bytes()
    cache.write_bytes(original)
    article = "Independently retrieved article. " * 24
    if route == "pmid":
        monkeypatch.setattr(writer, "_fulltext", lambda _: article)
        for terms in (None, "publisher-specific"):
            monkeypatch.setattr(writer, "_pmcid", lambda _, terms=terms: ("PMC42", True, terms))
            with pytest.raises(ValueError, match="licence"):
                writer.cache_one("32855308")
            assert cache.read_bytes() == original
        monkeypatch.setattr(writer, "_pmcid", lambda _: ("PMC42", True, "cc by"))
        assert writer.cache_one("32855308").startswith("[cached]")
    else:
        paper = tmp_path / "article.txt"
        paper.write_text(article)
        assert writer.cache_from_file("32855308", paper).startswith("[cached]")
    header, body = cache.read_bytes().split(b"\n---\n", 1)
    meta = yaml.safe_load(header)
    assert meta["before_full_text"] == "abstract_with_selected_author_manuscript_excerpts"
    assert "before_full_text_license" not in meta
    assert meta["provider_lookup_note"] == {
        "provider": "OpenAlex",
        "version": "submittedVersion",
        "url": "http://infoscience.epfl.ch/record/280191",
        "reported_oa_status": "green",
        "reported_license": "cc-by-nc-nd",
    }
    assert meta["cambridge_manuscript"] == {
        "version": "acceptedVersion",
        "url": "https://doi.org/10.17863/CAM.60679",
        "access": "open.access",
        "rights": "All rights reserved",
    }
    assert body.startswith(original.split(b"\n---\n", 1)[1])
    if route == "pmid":
        assert meta["is_open_access"] is True and meta["license"] == "cc by"
    else:
        assert "is_open_access" not in meta and "license" not in meta


@pytest.mark.parametrize("source", ["Europe PMC PMC42", "local file"])
def test_unscoped_licence_on_a_selection_requires_review(writer, tmp_path, source):
    cache = tmp_path / "PMID_42.md"
    original = (
        b"---\ncontent_type: selected_excerpts\nlicense: cc-by-nc-nd\n---\n"
        b"Selected passage from another version.\n"
    )
    cache.write_bytes(original)
    with pytest.raises(ValueError, match="review the version"):
        writer._append(cache, source, "New article.", "cc by")
    assert cache.read_bytes() == original


@pytest.mark.parametrize("suffix", [".md", ".txt"])
def test_refetched_article_is_not_appended_again(tmp_path, monkeypatch, writer, suffix):
    monkeypatch.setattr(writer, "CACHE_DIR", tmp_path)
    cache = tmp_path / f"PMID_42{suffix}"
    marker = "Abstract\nFull text (re-fetched 2026-06-15 via Europe PMC fullTextXML):\n"
    cache.write_text(marker)
    assert not writer._has_full_text(cache)
    cache.write_text(marker + "Retrieved article. " * 40)
    original = cache.read_bytes()
    assert writer.cache_from_file("42", cache).startswith("[ok]")
    assert cache.read_bytes() == original


def test_article_can_start_on_the_delimiter_line(tmp_path, writer):
    cache = tmp_path / "PMID_42.txt"
    cache.write_text("===== OPEN-ACCESS FULL TEXT (Europe PMC PMC42) ===== Article text")
    assert writer._has_full_text(cache)


def test_supplement_excerpt_does_not_invalidate_full_article(tmp_path, monkeypatch, writer):
    monkeypatch.setattr(writer, "CACHE_DIR", tmp_path)
    cache = tmp_path / "PMID_42.md"
    cache.write_text(
        "---\ncontent_type: abstract_and_full_text_with_supplement_excerpt\n---\n"
        "===== OPEN-ACCESS FULL TEXT (Europe PMC PMC42) =====\nArticle\n"
        "## Primary Table S4 identity excerpt\nSelected table rows.\n"
    )
    assert writer.cache_from_file("42", cache).startswith("[ok]")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (b"content_type: abstract_only", b"content_type: abstract_only"),
        (b"---\ncontent_type: unavailable\n---", b"---\ncontent_type: full_text\n---"),
        (
            b"---\ncontent_type: 'abstract'\n---",
            b"---\ncontent_type: 'abstract_and_full_text'\n---",
        ),
    ],
)
def test_append_preserves_legacy_text_and_distinguishes_stubs(writer, tmp_path, before, after):
    cache = tmp_path / "PMID_1.txt"
    cache.write_bytes(before)
    writer._append(cache, "local file article.txt", "Retrieved article")
    assert cache.read_bytes().partition(b"\n\n=====")[0] == after


def test_empty_payload_cannot_promote_abstract(writer, tmp_path):
    cache = tmp_path / "PMID_1.md"
    original = b"---\ncontent_type: abstract_only\n---\n"
    cache.write_bytes(original)
    with pytest.raises(ValueError, match="empty"):
        writer._append(cache, "Europe PMC PMC1", "  ")
    assert cache.read_bytes() == original
