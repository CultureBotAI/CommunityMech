"""The validator's "only abstract available" note is a claim it cannot make (#496).

`validate-references` annotates every failed match with

    (note: only abstract available for PMID:X, full text may contain this excerpt)

That is a statement about the **cache**. What the validator knows is only "I could
not match this snippet". When the full text is cached the note is false, and it
sends the reader to `cache-fulltext` after a gap that does not exist — which cost
a full canary cycle on #259 and happened again on #622.

`scripts/annotate_reference_errors.py` rewrites the note with what the cache
actually supports. These tests pin each branch, because the value of the tool is
entirely in telling the four cases apart:

* no full text cached — the note is true, fetching may help
* a stitched quote (`..`) — legitimate; this validator matches whole substrings
  only, and `evidence_snippet_audit.py` accepts it
* a gap left by the validator stripping `[bracketed]` text (#622) — the quote is
  fine and the tool is not
* genuinely absent — the only case worth a curator's time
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


def test_a_bracket_gap_is_blamed_on_the_validator(annotator):
    """The #622 case: the validator strips `[NiFe]` and quotes the wreckage back."""
    module, cache = annotator
    _write(
        cache,
        "PMID_3.md",
        "expression of genes for [NiFe]-hydrogenases, pyruvate",
        full_text=True,
    )

    # What the validator reports, with the brackets already removed.
    note = module.diagnose("PMID:3", "expression of genes for  -hydrogenases")

    assert "#622" in note
    assert "the quote is fine and the tool is not" in note


def test_a_genuine_absence_is_still_reported_as_one(annotator):
    """The loosening must not swallow the case the validator exists to find."""
    module, cache = annotator
    _write(cache, "PMID_4.md", "a paper about something else entirely", full_text=True)

    note = module.diagnose("PMID:4", "Yarrowia lipolytica was co-cultured")

    assert "absent from the cached full text" in note
    assert "curator" in note


def test_a_bracket_gap_whose_fragments_are_absent_is_not_excused(annotator):
    """Two spaces alone must not clear a snippet.

    A fabricated quote can contain a double space too. The fragments either side
    of the gap have to be present, and in order, or this stays an absence.
    """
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


def test_a_bracket_gap_survives_non_breaking_spaces_in_the_source(annotator):
    """The #642 case: the gap is real but the fragments carry U+00A0.

    Every other test in this file uses plain spaces, which is precisely why the
    branch looked correct while failing on real sources — many publisher
    extractions put a non-breaking space between value and unit. `cached()`
    normalises the cache, so an un-normalised fragment is looked up in text that
    no longer contains U+00A0 and is never found.
    """
    module, cache = annotator
    _write(
        cache,
        "PMID_8.md",
        "ASW composition followed the recipe of Kester et al. [ 50 ], adjusted to 5-ppt salinity.",
        full_text=True,
    )

    # What the validator reports: brackets stripped, U+00A0 still present.
    note = module.diagnose(
        "PMID:8",
        "ASW composition followed the recipe of Kester et al.  , adjusted to 5-ppt salinity.",
    )

    assert "#622" in note, note
    assert "the quote is fine and the tool is not" in note


def test_normalising_the_gap_away_would_not_be_the_fix(annotator):
    """Collapsing whitespace kills the very signal the branch reads.

    Guards the specific wrong repair: `" ".join(snippet.split())` unifies U+00A0
    but also turns the double space into one, leaving a single fragment that
    still lacks the stripped bracket. A snippet whose gap has been collapsed must
    NOT be excused.
    """
    module, cache = annotator
    _write(
        cache, "PMID_9.md", "the recipe of Kester et al. [ 50 ], adjusted to 5-ppt", full_text=True
    )

    collapsed = " ".join(
        ["the", "recipe", "of", "Kester", "et", "al.", ",", "adjusted", "to", "5-ppt"]
    )
    assert "  " not in collapsed
    note = module.diagnose("PMID:9", collapsed)

    assert "absent from the cached full text" in note, note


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
