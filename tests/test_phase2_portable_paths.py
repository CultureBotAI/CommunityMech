"""Phase 2 tools must use the caller's locations without bypassing evidence guards."""

import os
import runpy
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts/adhoc"


@pytest.mark.parametrize("name", ["gtdb_canary", "genus_canary", "isolate_genus"])
def test_code006_exports_preserve_caller_environment(name, tmp_path):
    # Exercise only the launcher's environment setup. Never execute a gate.
    script = SCRIPTS / f"check_code006_{name}_20261115.sh"
    exports = [line for line in script.read_text().splitlines() if line.startswith("export ")]
    assert any("UV_NO_SYNC" in line for line in exports)
    keys = ("PATH", "PYSTOW_HOME", "CLAW_SRC")
    env = {key: str(tmp_path / key) for key in keys}
    probe = "\n".join([*exports, 'printf "%s\\n" "$PATH" "$PYSTOW_HOME" "$CLAW_SRC"'])
    result = subprocess.check_output(
        ["/bin/bash", "-c", probe], text=True, env={**os.environ, **env}
    )
    assert result.splitlines() == list(env.values())
    if name == "isolate_genus":
        # The start receipt reads this variable directly under set -u.
        env = os.environ.copy()
        env.pop("CLAW_SRC", None)
        probe = "\n".join(["set -u", "state=.temp/test", *exports, 'printf "%s" "$CLAW_SRC"'])
        assert subprocess.check_output(["/bin/bash", "-c", probe], text=True, env=env) == (
            "../../culturebotai-claw/src"
        )


@pytest.mark.parametrize(
    "name",
    [
        "ambiguity_canary",
        "br1_grounding",
        "jmp134_grounding",
        "sulfobacillus_canary",
        "terrabacter_canary",
    ],
)
def test_history_revision_guard_uses_the_callers_claw_checkout(name, tmp_path, monkeypatch):
    monkeypatch.setenv("CLAW_SRC", str(tmp_path / "src"))
    helper = runpy.run_path(str(SCRIPTS / f"check_{name}_20261115.py"))
    assert helper["CLAW"] == tmp_path.resolve()
    assert helper["CLAW_REVISION"] == "23899092a4a2aedf53ff4435c0bdc03ebd79e6be"


def test_local_adapters_follow_the_configured_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PYSTOW_HOME", str(tmp_path))
    helper = runpy.run_path(str(SCRIPTS / "check_phase2_linked_records_20261115.py"))
    assert helper["LOCAL_ONTOLOGIES"]["NCBITaxon"] == tmp_path / "oaklib/ncbitaxon.db"


@pytest.mark.parametrize(
    "key,value",
    [
        ("COMMUNITYMECH_M5_HOST", ""),
        ("COMMUNITYMECH_M5_HOST", "-other"),
        ("COMMUNITYMECH_M5_CHECKOUT", "relative/root"),
        ("COMMUNITYMECH_M5_CHECKOUT", "/srv/../other"),
    ],
)
def test_checkpoint_requires_an_explicit_safe_destination(key, value, monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    helper = runpy.run_path(str(SCRIPTS / "checkpoint_phase2_review_inputs_20261115.py"))
    monkeypatch.setenv("COMMUNITYMECH_M5_HOST", "test-machine")
    monkeypatch.setenv("COMMUNITYMECH_M5_CHECKOUT", "/srv/test-checkout")
    assert helper["remote_location"]() == ("test-machine", "/srv/test-checkout")
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match=key):
        helper["remote_location"]()
