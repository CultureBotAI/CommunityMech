"""Every tool that edits a record either leaves a trace or says why not (#325).

#325 counted `curation_history` on **2 of 311** records and read it as a
coverage gap. That framing does not survive looking at the two entries: both
record a cross-reference between two ANME/SRB records — "these describe the same
community type from different studies, candidates for consolidation" — which is
a fact about the corpus that git cannot express and no other field carries.

`curation_history` is an **event log, not a coverage metric**. A record that has
had no such event correctly has none, and backfilling 310 records would mean
inventing events. That is why the QC threshold is 0.0: not a capitulation, a
category correction.

The real gap is on the writing side, and it is measurable. `scripts/audit_writers.py`
finds **26 scripts that write record YAML, of which 16 append nothing**. A tool
that rewrites 300 records in place and leaves no trace is the thing #325 was
pointing at — the low record count is a symptom of it.

This file does not fix those 16. It stops the set growing silently, and splits
it into the two groups the fix applies to differently:

* **exempt** — writes something that is not a curated record (`research/`,
  `data/ingredients/`), or creates records rather than editing them, where git
  already shows everything.
* **owed** — edits existing `kb/communities` records in place and should append
  an event. Named individually so the backlog is itemised rather than implied.

A new writer in neither list fails, which forces the decision when the tool is
written instead of in the next audit.
"""

from __future__ import annotations

import csv
import pathlib
import runpy
import shlex
import subprocess
import sys

import pytest
import yaml

REPO = pathlib.Path(__file__).parent.parent

# Writes YAML, but not a curated community record — so there is no record whose
# history it could belong to.
_EXEMPT = {
    "scripts/adhoc/build_dopamine_syncom_review_20261114.py": (
        "writes inspection JSON, a structured-review candidate and metric/checkpoint "
        "JSON under .temp/m5-completion-20261114; verifies input hashes and reads "
        "canonical 000516 without editing it (#2788)"
    ),
    "scripts/adhoc/build_ecofab_completion_review_20261114.py": (
        "writes final inspection, review candidate and metrics under "
        ".temp/m5-completion-20261114; checks input hashes/identity and reads "
        "canonical 000025 and prior findings without curating a record (#2788)"
    ),
    "scripts/adhoc/build_lbnl_completion_review_20261114.py": (
        "writes inspection/review/metrics scratch artifacts under "
        ".temp/m5-completion-20261114; verifies initial hashes, identity and "
        "three-node/no-edge scope without editing canonical 000087 (#2788)"
    ),
    "scripts/adhoc/build_lbnl_environment_addendum_20261114.py": (
        "writes scratch inspection JSON and a partial structured-review addendum "
        "under .temp/m5-completion-20261114; requires the unchanged canonical "
        "000087 predecessor hash and does not change record or history (#2788)"
    ),
    "scripts/adhoc/build_m5_postcuration_review_20261114.py": (
        "writes inspection/reassessment JSON and a structured scientific-delta "
        "candidate under .temp/m5-completion-20261114; binds native receipts and "
        "current inputs to the reviewed revision without editing records (#2788)"
    ),
    "scripts/adhoc/build_m5_successor_provenance_20261114.py": (
        "writes only reports/m5-completion-20261114/successor-provenance.yaml, "
        "refusing an existing output; verifies predecessor/receipt/current hashes "
        "and exact cache-body equality, never editing records or history (#2788)"
    ),
    "scripts/adhoc/build_yolo_completion_review_20261114.py": (
        "writes final inspection JSON and a structured-review candidate under "
        ".temp/m5-completion-20261114; checks initial hashes and reads canonical "
        "000515, primary evidence and receipts without curated output (#2788)"
    ),
    "scripts/adhoc/inspect_m5_postcuration_20261114.py": (
        "writes a scratch target manifest and one source-inspection JSON under "
        ".temp/m5-completion-20261114; refuses an existing inspection and invokes "
        "native inspect only, never editing records or history (#2788)"
    ),
    "scripts/adhoc/review_dopamine_syncom_20261114.py": (
        "writes .temp source captures/extracts/renders, target/inspection files "
        "and issue drafts and collects pinned native-check receipts; guarded "
        "fetches preserve captures and canonical 000516 stays read-only (#2788)"
    ),
    "scripts/adhoc/pr2034_273_audit.py": (
        "writes a target manifest and audit receipts under .temp/pr2034/273; "
        "reads canonical records for review and never edits them"
    ),
    "scripts/adhoc/pr2034_273_build_review.py": (
        "writes a scratch structured-review candidate under .temp/pr2034/273; "
        "the candidate is a review observation, not a curated record"
    ),
    "scripts/adhoc/pr2034_273_locator.py": (
        "writes a scratch review-successor candidate under .temp/pr2034/273 "
        "to correct review locators; never edits canonical records or history"
    ),
    "scripts/adhoc/pr2034_273_reconcile.py": (
        "writes a scratch review-successor candidate under .temp/pr2034/273 "
        "to reconcile helper hashes; never edits canonical records or history"
    ),
    "scripts/adhoc/pr2034_321_finish.py": (
        "writes scratch review candidates under .temp/pr2034/321 with refreshed "
        "input metadata; no curated record is written"
    ),
    "scripts/adhoc/pr2034_321_review.py": (
        "writes a scratch structured-review candidate under .temp/pr2034/321; "
        "the candidate is a review observation, not a curated record"
    ),
    "scripts/adhoc/pr2034_adversarial_inputs.py": (
        "emits YAML inspection views to stdout and optionally writes a JSON "
        "audit report; never writes a canonical record or curation history"
    ),
    "scripts/adhoc/pr2035_434_review.py": (
        "writes a scratch structured-review candidate under .temp/pr2035/434; "
        "the candidate is an immutable review observation, not a curated record"
    ),
    "scripts/record_review.py": (
        "writes immutable YAML/Markdown review bundles under reviews/structured, "
        "not kb/communities records; review observations are not curation events"
    ),
    "scripts/enrich_edison_response.py": "writes research/communities, not kb records",
    "scripts/research_community_edison.py": "writes research/communities, not kb records",
    "scripts/suggest_related_ingredients.py": "writes data/ingredients, not kb records",
    "scripts/scout_communities.py": (
        "creates new records rather than editing existing ones; a creation is "
        "fully visible in git, which is not true of an in-place edit"
    ),
    "src/communitymech/validation/write_validated.py": (
        "the shared validated-write helper — it writes on behalf of a caller, "
        "and the event belongs to the operation, not to the mechanism"
    ),
    "src/communitymech/network/batch_reporter.py": (
        "drives llm_repair, which records the event itself (llm_repair.py:244); "
        "recording here too would double-log every repair"
    ),
    "src/communitymech/cli.py": (
        "dispatcher — the commands it invokes carry their own events, and an "
        "event recorded here would name the CLI rather than the operation"
    ),
    "src/communitymech/render.py": (
        "renders static HTML/JSON site pages under docs/ and reads download.yaml; "
        "never writes kb/communities records"
    ),
}

# Edits existing kb/communities records in place and appends nothing. Each is
# work, not a decision: the trace is owed. Listed so the number is itemised
# rather than a headline, and so a fix removes a line here.
_OWED = {
    "scripts/apply_strain_designations.py",
    "scripts/apply_taxonomy_corrections.py",
    "scripts/backfill_metals.py",
    "scripts/chebi_fix_apply.py",
    "scripts/fix_reference_formats.py",
    "scripts/suggest_related_media.py",
    "scripts/term_fix_apply.py",
    "scripts/term_remap.py",
}


@pytest.fixture(scope="module")
def audit() -> list[dict[str, str]]:
    """The audit's own output, not a reimplementation of it.

    Re-deriving "does this write YAML" in the test would give two answers to one
    question, and the one that drifts is the one nobody runs.
    """
    result = subprocess.run(
        ["uv", "run", "python", "scripts/audit_writers.py"],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=900,
    )
    assert result.returncode == 0, result.stderr[-500:]
    return list(csv.DictReader(result.stdout.splitlines(), delimiter="\t"))


def test_writer_audit_ignores_non_record_outputs(audit):
    writers = {row["path"] for row in audit}
    assert writers.isdisjoint(
        {
            "scripts/adhoc/recover_m5_completion_scope.py",
            "scripts/cache_supplements.py",
            "scripts/adhoc/pr2043_009_correction.py",
        }
    )
    assert "scripts/adhoc/withdraw_cs4_gtdb_2715.py" in writers


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("def read(path): return path.read_text()\ndef save(path): path.write_text(text)", False),
        ("def save(path):\n    path.write_text(json.dumps(path.read_text()) + '\\n')", False),
        ("def save(path):\n    path.write_text(path.read_text().strip())", True),
    ],
)
def test_in_place_edit_requires_the_same_scope_and_non_json_output(body, expected):
    detect = runpy.run_path(str(REPO / "scripts/audit_writers.py"))["looks_like_yaml_writer"]
    assert detect("ROOT = 'kb/communities'\n" + body) is expected


def test_the_audit_sees_the_writers(audit):
    """Guard: an audit returning nothing makes every check below vacuous."""
    writers = [row for row in audit if row["writes_yaml"] == "yes"]
    assert len(writers) >= 20, f"only {len(writers)} YAML writers found; audit_writers.py broke"


def test_every_writer_is_classified(audit):
    """A new tool must say whether it owes a trace, when it is written."""
    unclassified = sorted(
        row["path"]
        for row in audit
        if row["writes_yaml"] == "yes"
        and row["appends_curation_history"] == "no"
        and row["path"] not in _EXEMPT
        and row["path"] not in _OWED
    )
    assert unclassified == [], (
        "these write record YAML and append no curation event, and are in "
        "neither list:\n"
        + "\n".join(f"  {path}" for path in unclassified)
        + "\n\nAdd `record_curation_event(...)`, or classify it: `_EXEMPT` "
        "with a reason if it does not touch kb/communities, `_OWED` if it "
        "does and the trace is simply not written yet (#325)."
    )


def test_neither_list_has_rotted(audit):
    """A tool that gained a trace must leave `_OWED`, or the list is a fiction."""
    appending = {row["path"] for row in audit if row["appends_curation_history"] == "yes"}
    fixed = sorted(_OWED & appending)
    assert fixed == [], f"these now append a curation event and should come out of _OWED: {fixed}"

    known = {row["path"] for row in audit}
    gone = sorted((set(_EXEMPT) | _OWED) - known)
    assert gone == [], f"these are classified but the audit no longer sees them: {gone}"


def test_the_exemptions_have_reasons():
    """An allow-list without reasons is how the next one gets waved through."""
    blank = sorted(path for path, why in _EXEMPT.items() if not (why or "").strip())
    assert blank == [], f"exemptions need a reason: {blank}"
    assert not (set(_EXEMPT) & _OWED), "a writer cannot be both exempt and owed"


def test_m5_curation_writer_keeps_its_trace_and_write_guards(audit):
    """Review-only classifications must not exempt the actual curation helper (#2788)."""
    path = "scripts/adhoc/apply_m5_completion_corrections_20261114.py"
    row = next(item for item in audit if item["path"] == path)
    assert path not in _EXEMPT and path not in _OWED
    assert row["appends_curation_history"] == "yes"
    assert row["has_write_safeguard"] == "yes"
    assert row["validates_before_write"] == "yes"


def test_the_owed_backlog_has_not_grown(audit):
    """#325's real number, bounded.

    16 of 26 writers appended nothing when this was measured: 9 owed and 7
    exempt. `drop_obsolete_go_bp.py` was wired in #526, leaving 8. The point of
    a bound is that adding a ninth back is a decision someone makes on purpose,
    not a drift.
    """
    assert len(_OWED) <= 8, (
        f"{len(_OWED)} writers now owe a curation trace, up from 9. Adding one "
        f"is a choice worth defending — the alternative is calling "
        f"`record_curation_event` in the new tool (#325)."
    )


def test_the_two_records_that_do_have_history_are_event_logs_not_stubs():
    """The evidence for the reframing above, asserted rather than assumed.

    If these ever become empty or auto-generated boilerplate, the argument that
    `curation_history` records what git cannot stops holding, and the 0.0 QC
    threshold would need revisiting.
    """
    import yaml

    with_history = {
        path.name: (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("curation_history")
        for path in sorted((REPO / "kb/communities").glob("*.yaml"))
    }
    populated = {name: events for name, events in with_history.items() if events}
    assert populated, "no record carries curation_history; the reframing needs re-checking"
    for name, events in populated.items():
        for event in events:
            assert event.get("action"), f"{name}: a curation event with no action"
            assert len((event.get("changes") or "").split()) >= 5, (
                f"{name}: a curation event whose `changes` says almost nothing — "
                f"an event log of stubs is the coverage metric #325 mistook this for"
            )


def test_ci_refreshes_the_uploaded_writer_report(tmp_path):
    workflow = yaml.safe_load((REPO / ".github/workflows/validate-strict.yaml").read_text())
    steps = workflow["jobs"]["validate-strict"]["steps"]
    upload = next(
        step for step in steps if step.get("uses", "").startswith("actions/upload-artifact@")
    )
    report = "reports/pipeline_writers_audit.tsv"
    assert report in upload["with"]["path"].splitlines()
    command = next(
        shlex.split(step["run"])
        for step in steps[: steps.index(upload)]
        if step.get("run", "").startswith("just audit-writers")
    )
    assert command == ["just", "audit-writers", "--out", report]

    # Run the same recipe against a stale temporary artifact, never the checkout.
    artifact = tmp_path / report
    artifact.parent.mkdir()
    artifact.write_text("stale report\n")
    fresh = tmp_path / "fresh.tsv"
    subprocess.run(["just", "--no-dotenv", *command[1:-1], artifact], cwd=REPO, check=True)
    subprocess.run(
        [sys.executable, "scripts/audit_writers.py", "--out", fresh], cwd=REPO, check=True
    )
    assert fresh.read_bytes().startswith(b"path\twrites_yaml\t")
    assert artifact.read_bytes() == fresh.read_bytes()


def test_a_skipped_audit_cannot_upload_a_committed_writer_report():
    # The upload runs even when a preceding step fails.
    report = "reports/pipeline_writers_audit.tsv"
    assert not subprocess.check_output(["git", "ls-files", "--", report], cwd=REPO)
    subprocess.run(["git", "check-ignore", "-q", "--", report], cwd=REPO, check=True)
