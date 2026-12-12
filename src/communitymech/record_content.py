"""Reader-visible catalogue sections in the CommunityMech browser."""

from pathlib import Path

from jinja2 import Environment

from communitymech.claw_facets.facets import STATES, Facets, verify

SECTIONS = (
    ("datasets", "Data", "Associated datasets", "associated_datasets", ("title", "accession")),
    ("resources", "Res", "External resources", "external_resources", ("name", "resource_id")),
    ("related", "Rel", "Related communities", "related_communities", ("identifier",)),
)
PROFILE = {
    "version": 1,
    "features": [
        {"key": key, "short": short, "label": label} for key, short, label, _, _ in SECTIONS
    ],
}
FACETS = Facets(PROFILE)


def content_vector(record: dict) -> str:
    """Assess populated metadata entries in the full YAML used to render the card's detail page."""
    return "".join(
        (
            "+"
            if any(
                value is not None and str(value).strip()
                for row in record.get(section) or []
                if isinstance(row, dict)
                for field in fields
                for value in [row.get(field)]
            )
            else "-"
        )
        for _, _, _, section, fields in SECTIONS
    )


def populated_sections(record: dict) -> dict:
    """Keep documented metadata, including partial notes, while omitting empty rows."""
    return {
        section: [
            row
            for row in record.get(section) or []
            if isinstance(row, dict)
            and any(value is not None and str(value).strip() for value in row.values())
        ]
        for _, _, _, section, _ in SECTIONS
    }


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
