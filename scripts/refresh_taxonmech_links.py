"""Rebuild the offline link list from a public TaxonMech index in a local Git clone."""

import argparse
import gzip
import io
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path

import ijson
import yaml

from communitymech import paths


def community_ids(directory: Path) -> set[str]:
    """Use the same published sources and taxonomy entries as CommunityRenderer."""
    candidates = set()
    for path in sorted(directory.glob("*.yaml")):
        record = yaml.safe_load(path.read_bytes())
        for member in record.get("taxonomy") or []:
            candidates.add(member["taxon_term"]["term"]["id"])
    return candidates


def published_ids(index: Iterable[dict], candidates: set[str]) -> set[str]:
    """A direct link requires an index entry pointing to that exact record."""
    return {
        row["identifier"]
        for row in index
        if row["identifier"] in candidates and row["page"] == f"taxon.html?id={row['identifier']}"
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("taxonmech", type=Path, help="local TaxonMech Git checkout")
    parser.add_argument("revision", help="full commit SHA of the published TaxonMech site")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{40}", args.revision):
        parser.error("expected a full lowercase commit SHA")
    git = ["git", "--no-replace-objects", "-C", str(args.taxonmech)]
    blob = subprocess.check_output(
        [*git, "rev-parse", "--verify", f"{args.revision}^{{commit}}:pages/index.json.gz"],
        text=True,
    ).strip()
    compressed = subprocess.check_output([*git, "cat-file", "blob", blob])
    candidates = community_ids(paths.KB_COMMUNITIES)
    with gzip.open(io.BytesIO(compressed), "rb") as stream:
        published = published_ids(ijson.items(stream, "item"), candidates)
    if not published:
        parser.error("no matching published records, leaving the link list unchanged")
    header = (
        "# Published TaxonMech IDs referenced by CommunityMech taxonomy entries.\n"
        f"# Source: CultureBotAI/TaxonMech {args.revision}, pages/index.json.gz\n"
        f"# Git blob: {blob}\n"
        f"# Refresh: uv run python scripts/refresh_taxonmech_links.py path/to/TaxonMech {args.revision}\n"
    )
    output = paths.REPO_ROOT / "conf/taxonmech_published_ids.txt"
    output.write_text(header + "".join(f"{key}\n" for key in sorted(published)), encoding="utf-8")
    print(f"{len(published)} published IDs among {len(candidates)} distinct IDs")


if __name__ == "__main__":
    main()
