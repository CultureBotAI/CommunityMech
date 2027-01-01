"""The validator's "only abstract available" note is a claim it cannot make (#496).

`validate-references` annotates every failed match with

    (note: only abstract available for PMID:X, full text may contain this excerpt)

That is a statement about the **cache**. What the validator knows is only "I could
not match this snippet". When the full text is cached the note is false, and it
sends the reader to `cache-fulltext` after a gap that does not exist — which cost
a full canary cycle on #259 and happened again on #622.

`scripts/annotate_reference_errors.py` rewrites the note with what the cache
actually supports. The configured validator preserves bracket contents. A gap
in the reported text cannot establish what the original quote said (#2785).
"""

from __future__ import annotations

import importlib.util
import io
import pathlib

import pytest

REPO = pathlib.Path(__file__).parent.parent
SCRIPT = REPO / "scripts/annotate_reference_errors.py"


@pytest.fixture()
def annotator(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("annotate_under_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cache = tmp_path / "references_cache"
    cache.mkdir()
    monkeypatch.setattr(module, "CACHE", cache)
    return module, cache


@pytest.mark.parametrize("count", [0, 1, 23])
def test_summary_labels_findings_not_excerpts(annotator, monkeypatch, capsys, count):
    module, _ = annotator
    raw = f"Validation Summary:\n  Total checks: {count}\n"
    monkeypatch.setattr(module.sys, "stdin", io.StringIO(raw))
    assert module.main() == 0
    output = capsys.readouterr().out
    assert f"Reported validation issues: {count}" in output
    assert "not a count of checked excerpts" in output
    assert "Total checks:" not in output


def test_summary_correction_does_not_rewrite_error_evidence(annotator, monkeypatch, capsys):
    module, _ = annotator
    raw = "  [ERROR] Text part not found as substring: 'Total checks: 0'\n"
    monkeypatch.setattr(module.sys, "stdin", io.StringIO(raw))
    assert module.main() == 0
    assert capsys.readouterr().out == raw


def _write(cache, name: str, body: str, *, full_text: bool) -> None:
    marker = "\n\n===== OPEN-ACCESS FULL TEXT (Europe PMC PMC1) =====\n\n" if full_text else "\n"
    (cache / name).write_text(f"# header{marker}{body}\n", encoding="utf-8")


def test_abstract_only_keeps_the_original_advice(annotator):
    """The one case where the upstream note is correct."""
    module, cache = annotator
    _write(cache, "PMID_1.txt", "a short abstract", full_text=False)

    note = module.diagnose("PMID:1", "some phrase that is absent")

    assert "only the abstract is cached" in note
    assert "cache-fulltext" in note


def test_a_stitched_quote_is_identified_as_fine(annotator):
    """`..` elision is supported by the audit tool and unmatchable by this one."""
    module, cache = annotator
    _write(
        cache,
        "PMID_2.md",
        "Metatranscriptomics reveals expression of genes for hydrogenases, pyruvate oxidation",
        full_text=True,
    )

    note = module.diagnose("PMID:2", "expression of genes..pyruvate oxidation")

    assert "stitched quote" in note
    assert "nothing to do" in note


@pytest.mark.parametrize("middle", ["[NiFe]", "unrelated words"])
def test_two_spaces_do_not_establish_a_faithful_quote(annotator, middle):
    module, cache = annotator
    body = f"expression of genes for {middle}-hydrogenases"
    _write(cache, "PMID_3.md", body, full_text=True)
    note = module.diagnose("PMID:3", "expression of genes for  -hydrogenases")
    assert "absent from the cached full text" in note
    assert "original snippet" in note
    assert "strips" not in note and "quote is fine" not in note


def test_unavailable_excerpt_is_not_diagnosed_as_spacing(annotator):
    module, cache = annotator
    _write(cache, "PMID_3.md", "Some other words", full_text=True)
    note = module.diagnose("PMID:3", "")
    assert "original snippet" in note and "RENDERING" not in note


def test_a_genuine_absence_is_still_reported_as_one(annotator):
    """The loosening must not swallow the case the validator exists to find."""
    module, cache = annotator
    _write(cache, "PMID_4.md", "a paper about something else entirely", full_text=True)

    note = module.diagnose("PMID:4", "Yarrowia lipolytica was co-cultured")

    assert "absent from the cached full text" in note
    assert "curator" in note


def test_a_bracket_gap_whose_fragments_are_absent_is_not_excused(annotator):
    """Two spaces alone must not clear a snippet."""
    module, cache = annotator
    _write(cache, "PMID_5.md", "an unrelated body of text", full_text=True)

    note = module.diagnose("PMID:5", "invented phrase  with a gap in it")

    assert "absent from the cached full text" in note


def test_fragments_out_of_order_are_not_excused(annotator):
    """Order matters, or the check degenerates into "these words appear somewhere"."""
    module, cache = annotator
    _write(cache, "PMID_6.md", "beta appears first and then alpha follows later", full_text=True)

    note = module.diagnose("PMID:6", "alpha  beta")

    assert "absent from the cached full text" in note


def test_the_stream_rewrites_only_the_note(annotator, capsys, monkeypatch):
    """Everything else the validator says must pass through untouched."""
    module, cache = annotator
    _write(cache, "PMID_7.md", "a paper about something else entirely", full_text=True)
    line = (
        "  [ERROR] Text part not found as substring: 'absent phrase' "
        "(note: only abstract available for PMID:7, full text may contain this excerpt)\n"
    )
    monkeypatch.setattr(module.sys, "stdin", [line, "  Location: taxonomy[0]\n"])

    module.main()
    out = capsys.readouterr().out

    error_line = next(line for line in out.splitlines() if "[ERROR]" in line)
    assert "only abstract available" not in error_line
    assert "absent from the cached full text" in error_line
    assert "Location: taxonomy[0]" in out, "unrelated lines must survive"
    assert "[ERROR] Text part not found as substring: 'absent phrase'" in out


def test_a_missing_citation_stays_missing_across_whitespace_changes(annotator):
    module, cache = annotator
    quote = "the recipe of Kester et\u00a0al. [ 50 ], adjusted to 5-ppt"
    _write(cache, "PMID_8.md", quote, full_text=True)
    assert "reported text is present" in module.diagnose("PMID:8", quote)
    for gap in (" ", "  "):
        note = module.diagnose("PMID:8", quote.replace(" [ 50 ]", gap))
        assert "absent from the cached full text" in note


def test_diagnose_reports_the_file_hiding_the_quote(annotator):
    module, cache = annotator
    excerpt = "A sentence from the body"
    abstract = "An abstract sentence. " * 20
    _write(cache, "PMID_1.txt", abstract + "\nA sentence\nfrom the body", full_text=True)
    _write(cache, "PMID_1.md", abstract, full_text=False)
    note = module.diagnose("PMID:1", excerpt)
    assert "PMID_1.txt" in note and "shadowed by PMID_1.md" in note
    assert "RENDERING" not in note and "cache-fulltext" not in note
    assert module.cached("PMID:1")[1] is False
    _write(cache, "PMID_1.md", abstract + "\nA sentence from thebody", full_text=True)
    assert "RENDERING" in module.diagnose("PMID:1", "A sentence from theb ody")
