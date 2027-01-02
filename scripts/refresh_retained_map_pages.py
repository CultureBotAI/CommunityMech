"""Reapply the map template to the two pinned layouts without private inputs.

From the repository root, run uv run python scripts/refresh_retained_map_pages.py.
Rebuild from source with just gen-umap when records or reference vectors change.
"""

import json
import tempfile
from pathlib import Path

from adhoc.community_embedding_references import MAPS, check_page, digest

from communitymech.paths import DOCS, REPO_ROOT
from communitymech.visualization.umap_generator import UMAPVisualizationGenerator


def main() -> None:
    report = "taxonomic_coverage.json"
    receipt = json.loads((DOCS / report).read_text(encoding="utf-8"))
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
            pin["sha256"] = digest(stage / name)
            print(f"{name}: preserved {len(data)} points")
        (stage / report).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        for name in [*MAPS.values(), report]:
            (stage / name).replace(DOCS / name)


if __name__ == "__main__":
    main()
