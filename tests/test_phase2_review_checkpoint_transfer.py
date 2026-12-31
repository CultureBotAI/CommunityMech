"""Mocked transport controls supplement the required real M5 transfer canary."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts/adhoc"))
import checkpoint_phase2_review_inputs_20261115 as core  # noqa: E402
import replicate_phase2_review_checkpoint_20261115 as transport  # noqa: E402

SPEC = importlib.util.spec_from_file_location("standalone_checkpoint_verifier", transport.VERIFIER)
VERIFIER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFIER)


@pytest.fixture
def checkpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMUNITYMECH_M5_HOST", "test-host")
    monkeypatch.setenv("COMMUNITYMECH_M5_CHECKOUT", "/srv/checkout")
    monkeypatch.setattr(core, "ROOT", tmp_path)
    monkeypatch.setattr(transport, "ROOT", tmp_path)
    source = tmp_path / "source"
    source.mkdir()
    (source / "review.yaml").write_bytes(b"retained review bytes\n")
    (source / "native.log").write_bytes(b"native diagnostic bytes\n")
    files = []
    for name, role in (("review.yaml", "review_yaml"), ("native.log", "input")):
        raw = (source / name).read_bytes()
        files.append(
            {
                "original_path": name,
                "snapshot_path": "20261115T000000Z-toy/inputs/" + name,
                "expected_sha256": core.digest(raw),
                "bytes": len(raw),
                "role": role,
            }
        )
    snapshot = tmp_path / ".temp/snapshot"
    core.snapshot(
        {
            "status": "ready",
            "remote_host": "test-host",
            "remote_checkout": "/srv/checkout",
            "reviews": [
                {
                    "review_id": "20261115T000000Z-toy",
                    "status": "ready",
                    "source_checkout": str(source),
                    "files": files,
                }
            ],
        },
        snapshot,
    )
    return snapshot


@pytest.fixture
def staged(tmp_path, checkpoint):
    directory = tmp_path / ".temp/transfer"
    plan = transport.prepare(checkpoint, directory, "toy-001")
    return directory, plan


def fake_runner(directory, plan, calls, failure=None):
    def run(argv, capture_output, check):
        assert capture_output is True and check is False
        calls.append(argv)
        code, stdout = 0, b""
        if argv[0] == "ssh":
            text = argv[-1]
            if text.startswith("cd "):
                stdout = ("/srv/checkout" + "\n").encode()
            elif "mkdir " in text and failure == "existing_destination":
                code = 1
            elif text.startswith("shasum "):
                expected = (
                    plan["standalone_verifier_sha256"]
                    if text.endswith("verify_checkpoint.py")
                    else plan["canary"]["sha256"]
                )
                if failure == "bad_canary" and not text.endswith("verify_checkpoint.py"):
                    expected = "0" * 64
                stdout = (expected + "  retained-file\n").encode()
            elif text.startswith("stat "):
                stdout = str(plan["canary"]["bytes"]).encode()
            elif text.startswith("/usr/bin/python3 "):
                result = VERIFIER.verify(
                    directory / "payload/snapshot", plan["snapshot"]["manifest_sha256"]
                )
                stdout = json.dumps(result).encode()
        return subprocess.CompletedProcess(argv, code, stdout, b"")

    return run


def test_canary_and_remaining_use_same_native_transport_then_verify_all(staged):
    directory, plan = staged
    calls = []
    result = transport.transfer(directory / "plan.json", run=fake_runner(directory, plan, calls))
    assert result["status"] == "verified"
    rsync_calls = [argv for argv in calls if argv[0] == "rsync"]
    assert len(rsync_calls) == 2
    assert rsync_calls[0][-2:] == rsync_calls[1][-2:]
    assert all("--ignore-existing" in argv and "--from0" in argv for argv in rsync_calls)
    assert all(not any(part.startswith("--delete") for part in argv) for argv in rsync_calls)
    assert result["remote_verification"]["files_verified"] == 2
    raw = (directory / "transfer-receipt.json").read_bytes()
    count = len(calls)
    with pytest.raises(ValueError, match="already attempted"):
        transport.transfer(directory / "plan.json", run=fake_runner(directory, plan, calls))
    assert len(calls) == count
    assert (directory / "transfer-receipt.json").read_bytes() == raw


@pytest.mark.parametrize("failure", ["bad_canary", "existing_destination"])
def test_failed_canary_or_existing_destination_never_fans_out(staged, failure):
    directory, plan = staged
    calls = []
    with pytest.raises((RuntimeError, ValueError)):
        transport.transfer(
            directory / "plan.json", run=fake_runner(directory, plan, calls, failure)
        )
    rsync_calls = [argv for argv in calls if argv[0] == "rsync"]
    assert len(rsync_calls) == (1 if failure == "bad_canary" else 0)
    receipt = json.loads((directory / "transfer-receipt.json").read_bytes())
    assert receipt["status"] == "failed" and "remote_verification" not in receipt


def test_rehashed_filelist_cannot_copy_undeclared_files(staged):
    directory, plan = staged
    extra = b"../../.env\0"
    (directory / "remaining.files").write_bytes(extra)
    plan["filelist_sha256"]["remaining.files"] = core.digest(extra)
    (directory / "plan.json").write_text(json.dumps(plan))
    calls = []
    with pytest.raises(ValueError, match="undeclared or missing"):
        transport.transfer(directory / "plan.json", run=fake_runner(directory, plan, calls))
    assert not calls and not (directory / "transfer-started.json").exists()


DESTINATION_CHANGES = [
    ("COMMUNITYMECH_M5_HOST", "other-host"),
    ("COMMUNITYMECH_M5_CHECKOUT", "/srv/other"),
]


@pytest.mark.parametrize("key,value", DESTINATION_CHANGES)
def test_changed_destination_is_refused_before_transport(staged, monkeypatch, key, value):
    directory, _ = staged
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match="destination/helper differs"):
        transport.transfer(
            directory / "plan.json", run=lambda *args, **kwargs: pytest.fail("transport")
        )
    assert not (directory / "transfer-started.json").exists()


@pytest.mark.parametrize("key,value", DESTINATION_CHANGES)
def test_changed_destination_refused_before_preparation(checkpoint, monkeypatch, key, value):
    output = checkpoint.parent / "staging"
    with monkeypatch.context() as changed:
        changed.setenv(key, value)
        with pytest.raises(ValueError, match="checkpoint destination"):
            transport.prepare(checkpoint, output, "toy-001")
    assert not output.exists()
    assert transport.prepare(checkpoint, output, "toy-001")["remote_host"] == "test-host"


@pytest.mark.parametrize("key,value", DESTINATION_CHANGES)
def test_retargeted_transfer_plan_cannot_override_snapshot(staged, monkeypatch, key, value):
    directory, plan = staged
    monkeypatch.setenv(key, value)
    if key == "COMMUNITYMECH_M5_HOST":
        plan["remote_host"] = value
    else:
        plan["remote_destination"] = plan["remote_destination"].replace("/srv/checkout", value)
        assert plan["remote_destination"].startswith(value + "/")
    (directory / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="checkpoint destination"):
        transport.transfer(directory / "plan.json", run=lambda *a, **k: pytest.fail("transport"))
    assert not (directory / "transfer-started.json").exists()


@pytest.mark.parametrize("key,value", DESTINATION_CHANGES)
def test_switchgrass_selection_uses_planned_host_and_checkout(key, value):
    selector = REPO / "scripts/adhoc/switchgrass_checkpoint_metadata_20261116.jq"
    files = [
        ".temp/phase2-schema-20261115/switchgrass-full-network-001." + ext
        for ext in ("exit", "json", "log")
    ] + [
        ".temp/supplement-adoption-1996-20261115/switchgrass-canonical-coverage-local-001/" + name
        for name in ("receipt.json", "started.json")
    ]
    plan = {
        "status": "ready",
        "remote_host": "test-host",
        "remote_checkout": "/srv/checkout",
        "reviews": [
            {
                "review_id": "20261116T011931Z-switchgrass-full-source-successor",
                "files": [
                    {
                        "original_path": path,
                        "status": "matched",
                        "bytes": 1,
                        "expected_sha256": "a" * 64,
                        "actual_sha256": "a" * 64,
                    }
                    for path in files
                ],
            }
        ],
    }

    def select(**settings):
        return subprocess.run(
            ["jq", "-e", "-f", selector],
            input=json.dumps(plan),
            text=True,
            env={
                **os.environ,
                "COMMUNITYMECH_M5_HOST": plan["remote_host"],
                "COMMUNITYMECH_M5_CHECKOUT": plan["remote_checkout"],
                **settings,
            },
            capture_output=True,
        )

    control = select()
    assert control.returncode == 0 and json.loads(control.stdout)["destination"] == "/srv/checkout"
    bad = select(**{key: value})
    assert bad.returncode != 0 and not bad.stdout and "checkpoint destination" in bad.stderr
    assert select().stdout == control.stdout


@pytest.mark.parametrize("change", ["legacy", "plan_digest"])
def test_unbound_snapshot_can_be_inspected_but_not_staged(checkpoint, change):
    path = checkpoint / "manifest.json"
    manifest = json.loads(path.read_bytes())
    if change == "legacy":
        manifest.pop("destination_sha256")
    else:
        assert manifest["plan_sha256"] != "0" * 64
        manifest["plan_sha256"] = "0" * 64
    path.write_text(json.dumps(manifest))
    assert core.verify(checkpoint)["status"] == "verified"
    original = path.read_bytes()
    output = checkpoint.parent / "staging"
    with pytest.raises(ValueError, match="checkpoint destination"):
        transport.prepare(checkpoint, output, "toy-001")
    assert not output.exists()
    assert path.read_bytes() == original
