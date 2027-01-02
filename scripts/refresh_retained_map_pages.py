"""Reapply the map template to the two pinned layouts without private inputs.

From the repository root, run uv run python scripts/refresh_retained_map_pages.py.
Rebuild from source with just gen-umap when records or reference vectors change.
"""

import argparse
import json
import tempfile
from pathlib import Path

from adhoc.community_embedding_references import (
    MAPS,
    REFERENCES,
    check_page,
    check_projection,
    check_receipt,
    digest,
)

from communitymech.paths import DOCS, REPO_ROOT
from communitymech.visualization.umap_generator import UMAPVisualizationGenerator


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check drift without writing pages")
    args = parser.parse_args()
    report = "taxonomic_coverage.json"
    receipt = json.loads((DOCS / report).read_text(encoding="utf-8"))
    specs = json.loads(REFERENCES.read_text())
    check_receipt(receipt, specs)
    for name in ("text", "protein"):
        check_projection(specs[name], protein=name == "protein")
    with tempfile.TemporaryDirectory(dir=REPO_ROOT) as tmp:
        stage = Path(tmp)
        for method, name in MAPS.items():
            page = DOCS / name
            pin = receipt["pages"][name]
            if digest(page) != pin["sha256"] or pin["method"] != method:
                raise ValueError(f"Unverified input {name}. Run just gen-umap.")
            data = check_page(page, receipt["communities"], DOCS)
            UMAPVisualizationGenerator()._render_html(
                data,
                stage / name,
                projection_label="PaCMAP" if method == "pacmap" else "Layout",
                total_records=receipt["community_count"],
                min_coverage=receipt["min_coverage"],
                coverage_report=True,
            )
            if check_page(stage / name, receipt["communities"], DOCS) != data:
                raise ValueError(f"Point data changed in {name}")
            if args.check and digest(stage / name) != pin["sha256"]:
                raise ValueError(
                    f"Template drift in {name}. Run scripts/refresh_retained_map_pages.py."
                )
            pin["sha256"] = digest(stage / name)
            print(f"{name}: preserved {len(data)} points")
        if args.check:
            return
        (stage / report).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        for name in [*MAPS.values(), report]:
            (stage / name).replace(DOCS / name)


if __name__ == "__main__":
    main()
