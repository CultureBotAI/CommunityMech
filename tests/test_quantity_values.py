"""Exercise the strict gate with the YAML spellings of non-finite measurements."""

import runpy

import pytest
import yaml

from communitymech.paths import REPO_ROOT


@pytest.fixture(scope="module")
def validate_one():
    return runpy.run_path(str(REPO_ROOT / "scripts" / "validate_strict.py"))["validate_one"]


def soil_record(tmp_path, value):
    schema = REPO_ROOT / "src/communitymech/schema/communitymech.yaml"
    attributes = yaml.safe_load(schema.read_text())["classes"]["SoilDescriptor"]["attributes"]
    fields = [name for name, spec in attributes.items() if spec.get("range") == "Quantity"]
    assert fields
    soil = {"preferred_term": "field"}
    for field in fields:
        soil[field] = {"value": value, "unit": {"id": "UO:0000196", "label": "pH"}}
    path = tmp_path / "measurement.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "id": "CommunityMech:999999",
                "name": "Example",
                "soils": [{"preferred_term": "unmeasured"}, soil],
            }
        )
    )
    return path, fields


@pytest.mark.parametrize("value", [0, -1.25, 7.0])
def test_finite_quantities_and_omitted_properties_pass(tmp_path, validate_one, value):
    path, _ = soil_record(tmp_path, value)
    assert validate_one(path) == []


@pytest.mark.parametrize("literal", [".inf", "-.inf", ".nan"])
def test_nonfinite_quantities_fail_at_each_measurement(tmp_path, validate_one, literal):
    path, fields = soil_record(tmp_path, yaml.safe_load(literal))
    assert path.read_text().count(f"value: {literal}") == len(fields)
    errors = validate_one(path)
    assert {row["path"] for row in errors} == {f"soils[1].{field}.value" for field in fields}
    assert all(row["category"] == "nonfinite_quantity" for row in errors)
