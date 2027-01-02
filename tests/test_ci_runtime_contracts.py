"""CI and research-runtime contracts must be explicit and reproducible (#667)."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
WORKFLOWS = REPO / ".github" / "workflows"
JUSTFILE = REPO / "justfile"

SETUP_UV_ACTION = "astral-sh/setup-uv@c771a70e6277c0a99b617c7a806ffedaca235ff9"
UV_VERSION = "0.12.5"


# A workflow vendored byte-identical from culturebotai-claw carries this banner
# on its first line. Its action pins and uv version are claw's decision, and
# check_vendored_sync.sh fails on any local edit, so a repository-local pin
# contract cannot bind it -- it can only report a drift nobody here may fix
# (culturebotai-claw#391; same shape as CultureMech#437).
GOVERNED_BANNER = "# Governed by culturebotai-claw"
# These root workflow paths are also governed but do not carry the banner.
GOVERNED_WORKFLOW_NAMES = frozenset({"merge-queue-admission.yaml", "verify-merge-integrity.yaml"})


def _workflow_documents() -> list[tuple[Path, dict]]:
    paths = sorted([*WORKFLOWS.glob("*.yaml"), *WORKFLOWS.glob("*.yml")])
    documents = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        if path.name in GOVERNED_WORKFLOW_NAMES or text.startswith(GOVERNED_BANNER):
            continue
        documents.append((path, yaml.safe_load(text)))
    return documents


def test_bannerless_governed_workflows_leave_local_workflows_checked(tmp_path, monkeypatch):
    """Only the two canonical paths escape the consumer's pin contract."""
    monkeypatch.setattr(sys.modules[__name__], "WORKFLOWS", tmp_path)
    body = "jobs:\n  test:\n    steps:\n      - uses: astral-sh/setup-uv@other-pin\n"
    for name in ("merge-queue-admission.yaml", "verify-merge-integrity.yaml", "local.yaml"):
        (tmp_path / name).write_text(body)
    assert [path.name for path, _ in _workflow_documents()] == ["local.yaml"]


def _steps(document: dict):
    for job in document.get("jobs", {}).values():
        yield from job.get("steps", [])


def test_every_setup_uv_step_pins_the_same_action_and_binary_version():
    found = []
    for path, document in _workflow_documents():
        for step in _steps(document):
            uses = str(step.get("uses", ""))
            if not uses.startswith("astral-sh/setup-uv@"):
                continue
            found.append(path.name)
            assert uses == SETUP_UV_ACTION, f"{path.name} uses an unpinned/different setup-uv"
            assert (
                step.get("with", {}).get("version") == UV_VERSION
            ), f"{path.name} does not pin uv {UV_VERSION}"

    assert found, "no workflow installs uv; this test checked nothing"


def test_every_workflow_sync_is_frozen():
    sync_commands = []
    for path, document in _workflow_documents():
        for step in _steps(document):
            for line in str(step.get("run", "")).splitlines():
                command = line.strip()
                if not command.startswith("uv sync"):
                    continue
                sync_commands.append((path.name, command))
                assert "--frozen" in command, f"{path.name} re-resolves dependencies: {command}"

    assert sync_commands, "no workflow runs uv sync; this test checked nothing"


def test_provider_profile_alone_triggers_its_test_workflow():
    document = yaml.safe_load((WORKFLOWS / "validate-strict.yaml").read_text())
    events = document.get("on", document.get(True, {}))
    # Unfiltered PRs include a provider-profile-only edit. Parse event coverage
    # rather than requiring one YAML quoting style or a removed PR filter (#809).
    assert "pull_request" in events, "provider-profile PRs do not trigger tests"
    assert events["pull_request"] in (None, {}), "required PR tests must be unfiltered"
    assert events.get("merge_group") == {"types": ["checks_requested"]}
    assert "main" in events["push"]["branches"]
    assert "paths-ignore" not in events["push"]
    assert "conf/deep_research_provider.yaml" in events["push"]["paths"]


def test_ci_runs_the_full_suite_once_on_the_fleet_python():
    document = yaml.safe_load((WORKFLOWS / "validate-strict.yaml").read_text())
    assert set(document["jobs"]) == {"validate-strict", "suite-result"}
    job = document["jobs"]["validate-strict"]
    setup = next(
        step
        for step in job["steps"]
        if str(step.get("uses", "")).startswith("actions/setup-python@")
    )
    assert setup["with"]["python-version"] == "3.13"
    assert document["env"]["UV_PYTHON"] == "3.13"
    suites = [step for step in job["steps"] if step.get("name") == "Run tests"]
    assert len(suites) == 1
    assert job["strategy"] == {"fail-fast": False, "matrix": {"part": [1, 2, 3, 4]}}
    assert job["name"] == "Suite part ${{ matrix.part }}"
    assert suites[0]["id"] == "suite"
    assert suites[0]["env"]["COMMUNITYMECH_ONTOLOGY_DOWNLOADS"] == "1"
    assert suites[0]["run"].splitlines() == [
        "uv run pytest tests/ -v --no-cov -o faulthandler_timeout=300 --ci-part ${{ matrix.part }}",
        'echo "part${{ matrix.part }}=${{ matrix.part }}" >> "$GITHUB_OUTPUT"',
    ]
    for part in range(1, 5):
        assert job["outputs"][f"part{part}"] == "${{ steps.suite.outputs.part" + str(part) + " }}"
    gate = document["jobs"]["suite-result"]
    assert gate["needs"] == "validate-strict"
    (check,) = gate["steps"]
    assert check["env"]["RESULT"] == "${{ needs.validate-strict.result }}"
    assert check["env"]["PARTS"].split(":") == [
        "${{ needs.validate-strict.outputs.part" + str(part) + " }}" for part in range(1, 5)
    ]
    for result, parts in [
        ("success", "1:2:3:4"),
        ("success", ":2:3:4"),
        ("success", "1::3:4"),
        ("success", "1:2::4"),
        ("success", "1:2:3:"),
        ("failure", "1:2:3:4"),
        ("cancelled", "1:2:3:4"),
        ("skipped", "1:2:3:4"),
    ]:
        actual = subprocess.run(
            ["bash", "-eu", "-c", check["run"]],
            env={"RESULT": result, "PARTS": parts},
            capture_output=True,
        )
        assert (actual.returncode == 0) == (result == "success" and parts == "1:2:3:4")
    assert 0 < suites[0]["timeout-minutes"] < job["timeout-minutes"] <= 90
    assert any(step.get("uses") == "extractions/setup-just@v3" for step in job["steps"])


def test_label_workflow_bounds_both_domain_gates(tmp_path, monkeypatch):
    """The reusable workflow prints a group for each recipe and runs just <recipe>."""
    document = yaml.safe_load((WORKFLOWS / "label-correspondence.yaml").read_text())
    job = document["jobs"]["label-correspondence"]
    recipes = job["with"]["extra-enforce-recipes"].splitlines()
    assert recipes == ["ci-validate-terms-taxa", "ci-validate-terms-all"]
    # Simulate a validator that aborts at the first broken YAML file.
    uv = tmp_path / "uv"
    uv.write_text('#!/bin/sh\necho "$*"\nfor arg do [ "$arg" != bad.yaml ] || exit 1; done\n')
    uv.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    for recipe in recipes:
        result = subprocess.run(
            ["just", "--no-dotenv", "--color", "never", "--dry-run", recipe],
            cwd=REPO,
            check=True,
            text=True,
            capture_output=True,
        )
        gate = recipe.removeprefix("ci-")
        assert result.stderr.strip() == f"timeout --verbose --kill-after=1m 60m just {gate}"
        command = subprocess.check_output(["just", "--show", gate], cwd=REPO, text=True)
        wrapper = ["bash", "scripts/validate_term_files.sh"]
        inputs = (
            ["kb/taxa/*.yaml"]
            if gate.endswith("taxa")
            else ["kb/communities/*.yaml", "data/isolates/*.yaml"]
        )
        options = ["--target-class", "CommonTaxon"] if gate.endswith("taxa") else []
        assert command.splitlines()[-1].split() == [*wrapper, *options, *inputs]

        args = [
            "run",
            "linkml-term-validator",
            "validate-data",
            "-s",
            "src/communitymech/schema/communitymech.yaml",
            "--labels",
            *options,
        ]
        for files in (["a.yaml", "b.yaml"], ["bad.yaml", "b.yaml"]):
            result = subprocess.run(
                [*wrapper, *options, *files], cwd=REPO, capture_output=True, text=True
            )
            calls = [line.split() for line in result.stdout.splitlines() if line.startswith("run ")]
            if "bad.yaml" in files:
                assert result.returncode == 1
                assert calls == [[*args, file] for file in files]
            else:
                assert result.returncode == 0
                assert calls == [[*args, *files]]


def test_commands_that_invoke_research_dependencies_have_a_python_preflight():
    text = JUSTFILE.read_text(encoding="utf-8")
    guard = re.search(r"^_require-research-python:\n(?P<body>(?:[ \t]+.*\n)+)", text, re.MULTILINE)
    assert guard, "the research Python preflight recipe is missing"
    assert "sys.version_info < (3, 12)" in guard.group("body")

    guarded = {
        "research-community",
        "research-community-edison",
        "research-community-causal",
        "research-community-edison-batch",
        "enrich-edison-response",
        "research-providers",
        "research-provider",
    }
    for recipe in guarded:
        header = re.search(rf"^{re.escape(recipe)}(?: [^:]*)?:[^\n]*$", text, re.MULTILINE)
        assert header, f"missing recipe: {recipe}"
        assert (
            "_require-research-python" in header.group()
        ), f"{recipe} can reach a Python 3.12-only dependency without the preflight"
