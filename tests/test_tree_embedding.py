"""Shared viewer assets remain data when rendered by the native template."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from communitymech.render import CommunityRenderer


@pytest.fixture
def templates(tmp_path):
    source = Path(__file__).resolve().parents[1] / "src/communitymech/templates"
    return shutil.copytree(source, tmp_path / "templates")


def test_tree_preserves_template_delimiters(templates, tmp_path):
    for name in ("mech-tree.css", "mech-tree.js", "portable-adapter.js", "LICENSE-CODE"):
        with (templates / "mech_tree" / name).open("a") as asset:
            asset.write("\n/* {{ example }} {# literal #} */\n")
    CommunityRenderer(templates)._generate_index([], tmp_path / "records")
    assert (tmp_path / "tree.html").read_text().count("/* {{ example }} {# literal #} */") == 4


@pytest.mark.parametrize(
    "name, marker",
    [("LICENSE-CODE", "-->"), ("mech-tree.js", "</ScRiPt>"), ("mech-tree.css", "</style>")],
)
def test_tree_refuses_an_early_terminator(templates, tmp_path, name, marker):
    (templates / "mech_tree" / name).write_text(marker)
    with pytest.raises(ValueError, match=re.escape(name)):
        CommunityRenderer(templates)._generate_index([], tmp_path / "records")


def test_tree_bootstrap_leaves_names_available(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for the script scope check")
    CommunityRenderer()._generate_index([], tmp_path / "records")
    html = (tmp_path / "tree.html").read_text()
    bootstrap = re.findall(r"<script>(.*?)</script>", html, re.S)[-1]
    assert "MechTree.mount" in bootstrap
    subprocess.run(
        [node, "--check"],
        input=bootstrap + "\nconst records = [], adapter = {};",
        text=True,
        check=True,
    )
