"""2027-01-01, #2715. Apply the CS4 EDIT to the bundled record, preserving its layout."""

import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from communitymech.curate.curation_event import record_curation_event
from communitymech.validation.write_validated import write_validated_community

RECORD = Path("kb/communities/Coscinodiscus_Synthetic_Community.yaml")
HISTORY = Path("history/records") / RECORD.stem / "2027-01-01T144731Z-codex-f8d2ab.yaml"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    raw = RECORD.read_text()
    if (
        sha256(raw.encode()).hexdigest()
        != "d4101fd02879b93985c20966dae91a12ac68b3e4501017936712fd2e920a60fa"
    ):
        raise SystemExit("Expected the original #2715 record")

    doc = yaml.safe_load(raw)
    cs4 = doc["taxonomy"][1]["taxon_term"]
    del cs4["gtdb_classification"]
    cs4["gtdb_grounding_status"] = "UNRESOLVED"
    cs4["notes"] = cs4["notes"].replace(
        "The GTDB mapping and counts are from the original Mameliella lookup.",
        "The pinned NCBI2GTDB crosswalk has no match for Antarctobacter.",
    )
    history = yaml.safe_load(HISTORY.read_text())
    record_curation_event(
        doc,
        curator="codex",
        action="WITHDRAW_GTDB_MAPPING",
        llm_assisted=True,
        timestamp=history["session"]["timestamp"],
        changes=history["events"][0]["summary"],
    )

    # The original mixes wrap widths. Take only the changed lines from the validated YAML.
    with TemporaryDirectory() as tmp:
        output = Path(tmp) / RECORD.name
        write_validated_community(doc, output, yaml_kwargs={"width": 96})
        rendered = output.read_text()
    start = "    gtdb_grounding_status: GROUNDED"
    end = "      Roseobacteraceae member that extended"
    changed = rendered[
        rendered.index("    gtdb_grounding_status: UNRESOLVED") : rendered.index(end)
    ]
    result = raw[: raw.index(start)] + changed + raw[raw.index(end) :]
    result += rendered[rendered.rindex("- timestamp:") :]
    if yaml.safe_load(result) != doc:
        raise SystemExit("Unexpected change outside the CS4 correction")
    if args.apply:
        RECORD.write_text(result)
    print(sha256(result.encode()).hexdigest())


if __name__ == "__main__":
    main()
