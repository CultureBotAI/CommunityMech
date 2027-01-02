"""`related_communities`, `host` and the checks the schema cannot express.

Membership relations between records are recomputed from strain designations by
`communitymech.validators.related_communities`, which `just validate-strict`
runs. These tests pin each rule on small synthetic records, run the check over
the whole corpus, and prove on a real record that a wrong relation is caught.
"""

from __future__ import annotations

import copy
import runpy
from pathlib import Path

import pytest
import yaml

from communitymech.paths import REPO_ROOT, record_files, record_path
from communitymech.validators import related_communities
from communitymech.validators.related_communities import (
    check_record,
    compute_relation,
    record_links,
    strain_roster,
)

SCHEMA = REPO_ROOT / "src" / "communitymech" / "schema" / "communitymech.yaml"


def _member(strain: str | None) -> dict:
    entry: dict = {"taxon_term": {"preferred_term": f"sp. {strain}", "term": {"id": "NCBITaxon:2"}}}
    if strain:
        entry["strain_designation"] = {"strain_name": strain}
    return entry


def _record(rid: str, strains: list[str | None], links: list[dict] | None = None, **extra) -> dict:
    doc = {"id": rid, "taxonomy": [_member(s) for s in strains]}
    if links:
        doc["related_communities"] = links
    doc.update(extra)
    return doc


def _index(*docs: dict) -> dict:
    return {d["id"]: (Path(f"{d['id']}.yaml"), strain_roster(d), record_links(d)) for d in docs}


def _categories(doc: dict, index: dict) -> list[str]:
    return [category for category, _ in check_record(doc, index)]


EVIDENCE = [{"reference": "PMID:1", "snippet": "a quoted sentence"}]
A = "CommunityMech:900001"
B = "CommunityMech:900002"


@pytest.mark.parametrize(
    "mine, theirs, expected",
    [
        ({"X", "Y"}, {"X", "Y"}, "SAME_MEMBERSHIP_AS"),
        ({"X"}, {"X", "Y"}, "MEMBER_SUBSET_OF"),
        ({"X", "Y"}, {"X"}, "MEMBER_SUPERSET_OF"),
        ({"X", "Y"}, {"Y", "Z"}, "OVERLAPPING_MEMBERSHIP"),
        ({"X"}, {"Z"}, None),
    ],
)
def test_compute_relation(mine, theirs, expected):
    assert compute_relation(frozenset(mine), frozenset(theirs)) == expected


def test_strain_names_compare_without_case_or_spaces():
    assert strain_roster(_record(A, ["oas 925"])) == strain_roster(_record(B, ["OAS925"]))


def test_a_roster_with_a_gap_is_no_roster():
    assert strain_roster(_record(A, ["OAS925", None])) is None
    assert strain_roster({"id": A}) is None


def test_a_true_computed_relation_passes():
    target = _record(
        B,
        ["X", "Y"],
        [
            {
                "identifier": A,
                "relation": "MEMBER_SUPERSET_OF",
                "basis": "SHARED_STRAIN_DESIGNATIONS",
            }
        ],
    )
    doc = _record(
        A,
        ["X"],
        [{"identifier": B, "relation": "MEMBER_SUBSET_OF", "basis": "SHARED_STRAIN_DESIGNATIONS"}],
    )
    assert _categories(doc, _index(doc, target)) == []


def test_missing_inverse_link_fails():
    target = _record(B, ["X", "Y"])
    doc = _record(
        A,
        ["X"],
        [{"identifier": B, "relation": "MEMBER_SUBSET_OF", "basis": "SHARED_STRAIN_DESIGNATIONS"}],
    )
    assert _categories(doc, _index(doc, target)) == ["related_community_missing_inverse"]
    same_study = _record(
        A,
        ["X"],
        [
            {
                "identifier": B,
                "relation": "SAME_STUDY_AS",
                "basis": "SOURCE_STATEMENT",
                "evidence": EVIDENCE,
            }
        ],
    )
    assert _categories(same_study, _index(same_study, target)) == [
        "related_community_missing_inverse"
    ]
    asymmetric = _record(
        A,
        ["X"],
        [
            {
                "identifier": B,
                "relation": "DERIVED_FROM",
                "basis": "SOURCE_STATEMENT",
                "evidence": EVIDENCE,
            }
        ],
    )
    assert _categories(asymmetric, _index(asymmetric, target)) == []


@pytest.mark.parametrize("reverse", [False, True])
def test_ambiguous_target_precedes_roster_and_inverse_checks(tmp_path, monkeypatch, reverse):
    basis = "SHARED_STRAIN_DESIGNATIONS"
    source = _record(A, ["X"], [{"identifier": B, "relation": "MEMBER_SUBSET_OF", "basis": basis}])
    matching = _record(
        B, ["X", "Y"], [{"identifier": A, "relation": "MEMBER_SUPERSET_OF", "basis": basis}]
    )
    conflicting = _record(B, ["Z"])
    first, second = tmp_path / "first.yaml", tmp_path / "second.yaml"
    first.write_text(yaml.safe_dump(matching))
    second.write_text(yaml.safe_dump(conflicting))

    # Rebuild the real index on each call without populating the shared corpus cache.
    paths = [first]
    monkeypatch.setattr(related_communities, "record_files", lambda: paths)
    build = related_communities._corpus_index_and_duplicates
    monkeypatch.setattr(related_communities, "_corpus_index_and_duplicates", build.__wrapped__)
    assert list(check_record(source)) == []
    paths.append(second)
    if reverse:
        paths.reverse()
    problems = list(check_record(source))
    assert [category for category, _ in problems] == ["related_community_ambiguous_target"]
    assert all(text in problems[0][1] for text in (B, first.name, second.name))


def test_duplicate_record_id_fails():
    doc = _record(A, ["X"])
    duplicates = {A: (Path("first.yaml"), Path("second.yaml"))}
    assert [c for c, _ in check_record(doc, _index(doc), duplicate_ids=duplicates)] == [
        "duplicate_record_id"
    ]


def test_related_links_only_target_pages_in_this_build(tmp_path, monkeypatch):
    from communitymech import paths
    from communitymech.render import CommunityRenderer

    communities = tmp_path / "communities"
    isolates = tmp_path / "isolates"
    pages = tmp_path / "pages"
    communities.mkdir()
    isolates.mkdir()
    monkeypatch.setattr(paths, "default_record_roots", lambda: [communities, isolates])
    (communities / "peer.yaml").write_text(f"id: {A}\nname: Peer\n")
    (isolates / "solo.yaml").write_text(f"id: {B}\nname: Solo\n")
    (communities / "source.yaml").write_text(
        "id: CommunityMech:900003\nname: Source\nrelated_communities:\n"
        f"- identifier: {A}\n- identifier: {B}\n"
    )
    renderer = CommunityRenderer()
    monkeypatch.setattr(renderer, "_generate_index", lambda *_: None)
    assert renderer.render_all(communities, pages) == []
    html = (pages / "source.html").read_text()
    assert (pages / "peer.html").is_file()
    assert f'<a href="peer.html">{A}</a>' in html
    assert not (pages / "solo.html").exists()
    assert B in html and "solo.html" not in html


def test_host_template_omits_empty_parentheses_when_optional_term_missing():
    from communitymech.render import CommunityRenderer

    template = CommunityRenderer().env.get_template("community.html")
    rendered = template.render(
        community={
            "name": "Synthetic Test Community",
            "id": "CommunityMech:999999",
            "host": {
                "preferred_term": "Brachypodium distachyon",
                "term": {"id": "NCBITaxon:15368", "label": "Brachypodium distachyon"},
                "anatomical_sites": [{"preferred_term": "root"}],
                "developmental_stage": {"preferred_term": "seedling"},
            },
        },
        source_file="synthetic.yaml",
        related_pages={},
    )
    assert "root ()" not in rendered
    assert "seedling ()" not in rendered
    assert "root" in rendered
    assert "seedling" in rendered


def test_a_contradicted_relation_fails_whatever_its_basis():
    target = _record(B, ["X", "Y"])
    for basis, evidence in [("SHARED_STRAIN_DESIGNATIONS", None), ("SOURCE_STATEMENT", EVIDENCE)]:
        link = {"identifier": B, "relation": "SAME_MEMBERSHIP_AS", "basis": basis}
        if evidence:
            link["evidence"] = evidence
        doc = _record(A, ["X"], [link])
        assert _categories(doc, _index(doc, target)) == [
            "related_community_membership_contradiction"
        ]


def test_shared_strain_basis_needs_two_complete_rosters():
    target = _record(B, ["X", None])
    doc = _record(
        A,
        ["X"],
        [
            {
                "identifier": B,
                "relation": "OVERLAPPING_MEMBERSHIP",
                "basis": "SHARED_STRAIN_DESIGNATIONS",
            }
        ],
    )
    assert _categories(doc, _index(doc, target)) == ["related_community_basis_mismatch"]


def test_a_source_statement_needs_evidence():
    target = _record(B, [None])
    doc = _record(
        A, ["X"], [{"identifier": B, "relation": "DERIVED_FROM", "basis": "SOURCE_STATEMENT"}]
    )
    assert _categories(doc, _index(doc, target)) == ["related_community_needs_evidence"]


def test_a_non_membership_relation_cannot_rest_on_strains():
    target = _record(B, ["X"])
    doc = _record(
        A,
        ["X"],
        [{"identifier": B, "relation": "SAME_STUDY_AS", "basis": "SHARED_STRAIN_DESIGNATIONS"}],
    )
    assert _categories(doc, _index(doc, target)) == ["related_community_basis_mismatch"]


def test_unknown_self_and_duplicate_links():
    link = {
        "identifier": B,
        "relation": "SAME_STUDY_AS",
        "basis": "SOURCE_STATEMENT",
        "evidence": EVIDENCE,
    }
    doc = _record(A, ["X"], [link, dict(link)])
    assert _categories(doc, _index(doc)) == [
        "related_community_unknown_target",
        "related_community_duplicate",
        "related_community_unknown_target",
    ]
    doc = _record(A, ["X"], [dict(link, identifier=A)])
    assert _categories(doc, _index(doc)) == ["related_community_self_link"]


def test_the_host_is_not_a_member():
    host = {"preferred_term": "plant", "term": {"id": "NCBITaxon:15368"}}
    doc = _record(A, ["X"], host=host)
    doc["taxonomy"].append(
        {"taxon_term": {"preferred_term": "plant", "term": {"id": "NCBITaxon:15368"}}}
    )
    assert _categories(doc, _index(doc)) == ["host_listed_as_member"]


def test_host_participation_needs_a_host():
    doc = _record(
        A,
        ["X"],
        ecological_interactions=[
            {"name": "e", "scope": "COMMUNITY_LEVEL", "host_participation": "HOST_IS_SOURCE"}
        ],
    )
    assert _categories(doc, _index(doc)) == ["host_participation_without_host"]
    doc["host"] = {"preferred_term": "plant", "term": {"id": "NCBITaxon:15368"}}
    assert _categories(doc, _index(doc)) == []


def test_strict_host_interaction_boundary(tmp_path):
    validate = runpy.run_path(str(REPO_ROOT / "scripts/validate_strict.py"))["validate_one"]
    host = {"preferred_term": "plant", "term": {"id": "NCBITaxon:15368", "label": "plant"}}
    microbe = {"preferred_term": "Bacteria", "term": {"id": "NCBITaxon:2", "label": "Bacteria"}}
    interaction = {"name": "exchange", "scope": "COMMUNITY_LEVEL", "participating_taxa": [microbe]}
    path = tmp_path / "community.yaml"

    def check(event, **fields):
        doc = _record(A, [], name="Example", ecological_interactions=[event], **fields)
        doc["taxonomy"] = [{"taxon_term": copy.deepcopy(microbe)}]
        path.write_text(yaml.safe_dump(doc))
        return [error["category"] for error in validate(path)]

    for role in ("HOST_IS_SOURCE", "HOST_IS_TARGET", "RECIPROCAL"):
        interaction["host_participation"] = role
        assert check(interaction, host=host) == []
    assert check(interaction) == ["host_participation_without_host"]
    pair = {"name": "pair", "source_taxon": microbe, "host_participation": "HOST_IS_TARGET"}
    results = {
        "default": check(pair, host=host),
        "pairwise": check(dict(pair, scope="PAIRWISE"), host=host),
    }
    for slot in ("source_taxon", "target_taxon", "participating_taxa"):
        misplaced = [microbe, host] if slot == "participating_taxa" else host
        event = {"name": "misplaced", slot: misplaced}
        results[slot] = check(event, host=host)
    assert results == {
        "default": ["host_participation_scope"],
        "pairwise": ["host_participation_scope"],
        "source_taxon": ["host_in_microbial_slot"],
        "target_taxon": ["host_in_microbial_slot"],
        "participating_taxa": ["host_in_microbial_slot"],
    }


def test_every_record_passes():
    failures = []
    for path in record_files():
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        failures += [f"{path.name}: {cat}: {msg}" for cat, msg in check_record(doc)]
    assert failures == [], "\n".join(failures)


def test_the_check_can_actually_fail():
    """Mutate a real computed relation and see it caught; the unmutated record,
    through the identical call, is the control arm (rule 5 in
    docs/agents/gate-mutation-testing.md)."""
    path = record_path("Brachypodium_Natural_Variation_Dopamine_SynCom16.yaml")
    assert path is not None
    original = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert list(check_record(original)) == []  # control arm

    mutated = copy.deepcopy(original)
    links = [
        link
        for link in mutated["related_communities"]
        if link["identifier"] == "CommunityMech:000025"
    ]
    assert [link["relation"] for link in links] == ["MEMBER_SUBSET_OF"]  # the mutation will apply
    links[0]["relation"] = "MEMBER_SUPERSET_OF"
    assert [c for c, _ in check_record(mutated)] == ["related_community_membership_contradiction"]


def test_new_dynamic_enums_keep_their_checked_roots():
    """The roots were checked against the ontologies when added (mechmaker
    design §5); changing one is a decision, not an edit."""
    enums = yaml.safe_load(SCHEMA.read_text())["enums"]
    roots = {
        name: enums[name]["reachable_from"]["source_nodes"]
        for name in [
            "HostTaxonTerm",
            "HostAnatomyTerm",
            "HostDevelopmentalStageTerm",
            "SoilTerm",
            "UnitTerm",
        ]
    }
    assert roots == {
        "HostTaxonTerm": ["NCBITaxon:2759"],
        "HostAnatomyTerm": ["PO:0025131", "UBERON:0001062"],
        "HostDevelopmentalStageTerm": ["PO:0009012", "UBERON:0000105"],
        "SoilTerm": ["ENVO:00001998"],
        "UnitTerm": ["UO:0000000"],
    }


@pytest.mark.parametrize(
    "location, expected",
    [
        ({"place_name": "Field"}, "Field"),
        ({"place_name": "Field", "latitude": None, "longitude": None}, "Field"),
        ({"place_name": "Field", "latitude": 41.5}, "Field (incomplete coordinates)"),
        ({"longitude": -3}, "Incomplete coordinates"),
        ({"latitude": None, "longitude": 0}, "Incomplete coordinates"),
        ({"place_name": "Field", "latitude": 41.5, "longitude": -3}, "Field (41.5, -3)"),
        ({"latitude": 0, "longitude": 0}, "(0, 0)"),
        ({"latitude": None}, None),
        ({}, None),
    ],
)
def test_soil_location_renders_only_complete_coordinate_pairs(location, expected):
    from communitymech.render import CommunityRenderer

    template = CommunityRenderer().env.get_template("community.html")
    html = template.render(
        community={
            "name": "Field study",
            "id": A,
            "soils": [{"preferred_term": "soil", "location": location}],
        },
        source_file="field.yaml",
        related_pages={},
    )
    label = "<dt>Location</dt><dd>"
    if expected is None:
        assert label not in html
    else:
        assert html.split(label, 1)[1].split("</dd>", 1)[0].strip() == expected


@pytest.mark.parametrize("grounded", [True, False])
@pytest.mark.parametrize("described", [True, False])
def test_host_stage_description_is_escaped_beside_the_stage(grounded, described):
    from communitymech.render import CommunityRenderer

    stage = {"preferred_term": "seedling"}
    if grounded:
        stage["term"] = {"id": "PO:0007131", "label": "seedling stage"}
    if described:
        stage["description"] = "Day <5> & <em>early</em>"
    template = CommunityRenderer().env.get_template("community.html")
    html = template.render(
        community={
            "name": "Field study",
            "id": A,
            "host": {
                "preferred_term": "plant",
                "term": {"id": "NCBITaxon:33090", "label": "Viridiplantae"},
                "developmental_stage": stage,
            },
        },
        source_file="field.yaml",
        related_pages={},
    )
    paragraph = html.split("<strong>Developmental stage:</strong>", 1)[1].split("</p>", 1)[0]
    assert paragraph.strip().startswith("seedling")
    assert ("PO:0007131" in paragraph) is grounded
    assert "()" not in paragraph
    if described:
        assert "Day &lt;5&gt; &amp; &lt;em&gt;early&lt;/em&gt;" in paragraph
        assert "<em>" not in paragraph
    else:
        assert 'class="muted"' not in paragraph
        assert "None" not in paragraph
