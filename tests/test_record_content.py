from communitymech.record_content import FACETS, content_vector


def test_record_content_checks_sections_that_will_display():
    assert content_vector({}) == "---"
    record = {
        "associated_datasets": [{"accession": "  ", "title": "Dataset title"}],
        "external_resources": [{"name": "", "resource_id": "ARCHIVE:1"}],
        "related_communities": [{"identifier": "CommunityMech:example"}],
    }
    assert content_vector(record) == "+++"
    record["associated_datasets"] = [{"accession": "ARCHIVE:2"}]
    record["external_resources"] = [{}]
    record["related_communities"] = []
    assert content_vector(record) == "+--"
    assert FACETS.matching({"datasets": "present", "related": "missing"})(content_vector(record))
    assert not FACETS.matching({"related": "unassessed"})(content_vector(record))
