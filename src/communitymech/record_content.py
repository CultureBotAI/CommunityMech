"""Reader-visible catalogue sections in the CommunityMech browser."""

from pathlib import Path

from jinja2 import Environment

from communitymech.claw_facets.facets import STATES, Facets, verify

SECTIONS = (
    (
        "datasets",
        "Data",
        "Associated datasets",
        "associated_datasets",
        ("title", "accession", "description", "dataset_type", "repository", "url"),
    ),
    (
        "resources",
        "Res",
        "External resources",
        "external_resources",
        ("name", "resource_id", "description", "repository", "url", "evidence"),
    ),
    (
        "related",
        "Rel",
        "Related communities",
        "related_communities",
        ("identifier", "relation", "basis", "description", "evidence"),
    ),
)
PROFILE = {
    "version": 1,
    "features": [
        {"key": key, "short": short, "label": label} for key, short, label, _, _ in SECTIONS
    ],
}
FACETS = Facets(PROFILE)


def _has_value(value: object) -> bool:
    if isinstance(value, dict):
        return any(_has_value(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_value(item) for item in value)
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None


def populated_sections(record: dict) -> dict:
    """Keep documented metadata, including partial notes, while omitting empty rows."""
    return {
        section: [
            row
            for row in record.get(section) or []
            if isinstance(row, dict) and any(_has_value(row.get(field)) for field in fields)
        ]
        for _, _, _, section, fields in SECTIONS
    }


def content_vector(record: dict) -> str:
    """Assess the same ordered metadata sections the detail page renders."""
    return "".join("+" if rows else "-" for rows in populated_sections(record).values())


def configure_browser(env: Environment) -> None:
    component = Path(__file__).with_name("claw_facets")
    verify(component)
    env.globals.update(
        content_profile=PROFILE,
        content_states={name: text for name, _, text in STATES.values()},
        content_facets=FACETS,
        content_css=(component / "record-facets.css").read_text(encoding="utf-8"),
        content_js=(component / "record-facets.js").read_text(encoding="utf-8"),
    )
