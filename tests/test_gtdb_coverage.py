"""The GTDB skill should report the checkout's membership coverage (#459)."""

import runpy
from pathlib import Path

import yaml

from communitymech import paths

ROOT = Path(__file__).resolve().parents[1]


def test_skill_points_to_live_counts():
    skill = (ROOT / ".claude/skills/ground-taxa-gtdb/SKILL.md").read_text()
    section = skill.split("## Grounding status", 1)[1].split("\n## ", 1)[0]
    assert "PYTHONPATH=src uv run python scripts/gtdb_coverage.py" in section.splitlines()
    assert "% grounded" not in section


def test_rank_and_coverage_use_members_from_both_roots(tmp_path, monkeypatch, capsys):
    def member(rank, renamed=False):
        term = {
            "gtdb_grounding_status": "GROUNDED",
            "gtdb_classification": {"gtdb_id": f"GTDB:{rank}__Example", "is_reclassified": renamed},
        }
        return {"taxon_term": term}

    roots = [tmp_path / "communities", tmp_path / "isolates"]
    monkeypatch.setattr(paths, "default_record_roots", lambda: roots)
    for root, members in zip(
        roots,
        [
            [member("s"), member("d"), member("c")],
            [
                member("g"),
                member("p", True),
                {"taxon_term": {"gtdb_grounding_status": "UNRESOLVED"}},
            ],
        ],
        strict=True,
    ):
        root.mkdir()
        record = {"taxonomy": members, "host": member("s")}
        (root / "sample.yaml").write_text(yaml.safe_dump(record))

    runpy.run_path(str(ROOT / "scripts/gtdb_coverage.py"), run_name="__main__")
    lines = capsys.readouterr().out.splitlines()
    assert "Status: GROUNDED=5 UNRESOLVED=1" in lines
    assert "Rank: s__=1 g__=1 f__=0 o__=0 c__=1 p__=1 d__=1" in lines
    assert "Grounded: 5/6 (83.3%)" in lines
    assert "Excluding domain: 4/6 (66.7%)" in lines
    assert "Species, genus or renamed higher rank: 3/6 (50.0%)" in lines
