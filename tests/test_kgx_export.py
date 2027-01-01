"""A KGX row has the same boundaries in spreadsheet and line-oriented readers."""

import csv

import yaml

from communitymech.export.kgx_export import export_kgx


def test_kgx_text_stays_in_one_field_on_one_line(tmp_path):
    text = "one\ttwo\rthree\nfour\r\nfive"
    record = {
        "id": "CommunityMech:900001",
        "name": text,
        "description": text,
        "taxonomy": [
            {"taxon_term": {"term": {"id": "NCBITaxon:2"}}, "functional_role": ["producer"]}
        ],
        "environment_term": {"term": {"id": "ENVO:1", "label": text}, "notes": text},
        "environmental_factors": [{"evidence": [{"snippet": text}]}],
    }
    (tmp_path / "input.yaml").write_text(yaml.safe_dump(record))
    out = tmp_path / "kgx"
    assert export_kgx(tmp_path, out) == (3, 2)
    for filename, count in [("nodes.tsv", 3), ("edges.tsv", 2)]:
        path = out / filename
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        lines = path.read_text().splitlines()
        assert len(lines) == len(rows) + 1 == count + 1
        assert all(len(line.split("\t")) == len(rows[0]) for line in lines)
        if filename == "nodes.tsv":
            nodes = {row["id"]: row for row in rows}
            assert nodes.keys() == {"CommunityMech:900001", "ENVO:1", "NCBITaxon:2"}
            assert nodes["NCBITaxon:2"]["description"] == "['producer']"
            for row in (nodes["CommunityMech:900001"], nodes["ENVO:1"]):
                assert row["name"] == row["description"] == "one two three four five"
        else:
            assert {row["supporting_text"] for row in rows} == {"", "one two three four five"}
