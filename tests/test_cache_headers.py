"""Cache coverage must follow the retained text, without rewriting it."""

from pathlib import Path

import pytest


@pytest.fixture
def writer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import cache_fulltext

    return cache_fulltext


@pytest.mark.parametrize("route", ["pmid", "doi", "file"])
def test_append_updates_only_header(tmp_path, monkeypatch, writer, route):
    monkeypatch.setattr(writer, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(writer, "_pmcid", lambda _: ("PMC42", True))
    monkeypatch.setattr(writer, "_pmcid_for_doi", lambda _: ("PMC42", True))
    text = "Main text. " * 50
    monkeypatch.setattr(writer, "_fulltext", lambda _: text)
    cache = writer._doi_cache_path("10.1234/test") if route == "doi" else tmp_path / "PMID_42.md"
    original = (
        b"---\r\ncontent_type: abstract_only\r\n---\r\n"
        b"Abstract\r\ncontent_type: abstract_only  \r\n"
    )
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
    assert result.startswith(original.replace(b"abstract_only", b"abstract_and_full_text", 1))
    assert writer.MARKER.encode() in result
    assert text.strip().encode() in result
    assert append().startswith("[ok]")
    assert cache.read_bytes() == result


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
