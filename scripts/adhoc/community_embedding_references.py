"""CommunityMech #900/#936, 2027-01-01. Verify private vector files against public pins.

Read the three original files from --source-dir. Report reference checks to stdout.
Only --build writes Pages output, using the full taxonomic source and current records.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import tempfile
from collections import Counter
from importlib.metadata import version
from pathlib import Path

import numpy as np
import yaml

from communitymech.paths import DOCS, KB_COMMUNITIES, REPO_ROOT

REFERENCES = REPO_ROOT / "conf/embedding_references.json"
MAPS = {"pacmap": "community_umap.html", "sfdp": "community_graph.html"}
MIN_COVERAGE = 0.5


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def check_source(path, spec, sha):
    if path.stat().st_size != spec["bytes"] or sha != spec["sha256"]:
        raise ValueError(f"Wrong source bytes for {path.name}")


def check_projection(spec, *, protein):
    """Check tracked artifacts even in CI, where private inputs are unavailable."""
    projection = REPO_ROOT / "data/embeddings" / spec["projection"]
    raw = projection.read_bytes()
    if hashlib.sha256(raw).hexdigest() != spec["projection_sha256"]:
        raise ValueError(f"Unreviewed projection {projection.name}")
    payload = json.loads(raw)
    points = payload["records" if protein else "points"]
    if (
        payload["model"] != spec["model"]
        or payload["count"] != len(points)
        or len(points) != spec["rows"]
        or payload["dim"] != spec["dimensions"]
    ):
        raise ValueError(f"Projection metadata mismatch for {projection.name}")
    return points


def check_npz(path, spec, *, protein):
    """Bind row order and nearest-neighbor similarities to the retained projection."""
    points = check_projection(spec, protein=protein)
    key = "accession" if protein else "id"
    names = [point[key] for point in points]
    source = path.read_bytes()
    check_source(path, spec, hashlib.sha256(source).hexdigest())
    with np.load(io.BytesIO(source), allow_pickle=False) as bundle:
        matrix = bundle["embeddings"]
        if bundle["model"].item() != spec["model"]:
            raise ValueError("Model mismatch")
        if matrix.shape != (spec["rows"], spec["dimensions"]):
            raise ValueError("Embedding shape mismatch")
        if (
            names != bundle["accessions" if protein else "ids"].tolist()
            or len(set(names)) != len(names)
            or len(names) != len(matrix)
        ):
            raise ValueError("Identifier or row order mismatch")
        if not np.isfinite(matrix).all() or not np.allclose(
            np.linalg.norm(matrix, axis=1), 1.0, atol=1e-5
        ):
            raise ValueError("Invalid vectors")
        if not protein:
            meta = json.loads(bundle["metadata_json"].item())
            if len(meta) != len(points) or any(
                (row["id"], row["text_sha256"]) != (point["id"], point["text_sha256"])
                for row, point in zip(meta, points, strict=True)
            ):
                raise ValueError("Text identity mismatch")
    scores = matrix @ matrix.T
    np.fill_diagonal(scores, -np.inf)
    index = {name: i for i, name in enumerate(names)}
    k = min(6 if protein else 8, len(names) - 1)
    for row, point in zip(scores, points, strict=True):
        neighbors = point["neighbors"]
        ids = [n[key] for n in neighbors]
        if len(set(ids)) != k or len(ids) != k or point[key] in ids:
            raise ValueError(f"Invalid neighbors for {point[key]}")
        if not np.allclose(row[[index[i] for i in ids]], np.sort(row)[::-1][:k], atol=2e-6):
            raise ValueError(f"Neighbor order mismatch for {point[key]}")
        if any(abs(float(row[index[n[key]]]) - n["sim"]) > 0.000502 for n in neighbors):
            raise ValueError(f"Similarity mismatch for {point[key]}")
    print(f"{spec['model']}: {len(points)} rows, {matrix.shape[1]} dimensions verified")


class HashedReader:
    """Hash exactly the compressed bytes supplied to the gzip decoder."""

    def __init__(self, stream):
        self.stream = stream
        self.sha = hashlib.sha256()

    def read(self, size=-1):
        chunk = self.stream.read(size)
        self.sha.update(chunk)
        return chunk


def taxon_vectors(path, wanted, spec):
    """Stream the original file. Never accept a cached pickle or partial matrix."""
    vectors = {}
    keys = {key.encode("utf-8"): key for key in wanted}
    dimensions = spec["dimensions"]
    with path.open("rb") as raw, gzip.GzipFile(fileobj=(reader := HashedReader(raw))) as stream:
        for line in stream:
            node, _, values = line.partition(b"\t")
            key = keys.get(node)
            if key is None:
                continue
            vector = np.asarray(values.rstrip(b"\r\n").split(b"\t"), dtype=np.float32)
            if key in vectors or vector.shape != (dimensions,) or not np.isfinite(vector).all():
                raise ValueError(f"Duplicate or invalid vector for {key}")
            if not np.any(vector):
                raise ValueError(f"Zero vector for {key}")
            vectors[key] = vector
    check_source(path, spec, reader.sha.hexdigest())
    return vectors


def load_taxonomy(directory):
    records = {}
    for path in sorted(directory.glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        ids = [
            row.get("taxon_term", {}).get("term", {}).get("id") for row in data.get("taxonomy", [])
        ]
        # Keep one slot per row. Only declared NCBITaxon IDs count for coverage (#3012).
        records[path.stem] = [key if key and key.startswith("NCBITaxon:") else None for key in ids]
    if not records:
        raise ValueError("No communities")
    return records


def reference_matrix(directory, records, vectors):
    """Cross-check the native aggregator against a separate record-by-record calculation."""
    from communitymech.embedding import CommunityVectorAggregator

    aggregator = CommunityVectorAggregator(vectors)
    matrix, metadata, coverage = {}, {}, {}
    for name, rows in records.items():
        ids = [key for key in rows if key is not None]
        counts = Counter(ids)
        declared = sorted(counts)
        matched = [key for key in declared if key in vectors]
        eligible = bool(matched) and len(matched) >= len(declared) * MIN_COVERAGE
        result = aggregator.aggregate_community(
            str(directory / f"{name}.yaml"), min_coverage=MIN_COVERAGE
        )
        if eligible != (result is not None):
            raise ValueError(f"Selection mismatch for {name}")
        coverage[name] = {
            "declared": declared,
            "matched": matched,
            "selected": eligible,
            "rows_without_ncbi_id": len(rows) - len(ids),
            "repeated_ids": {key: counts[key] for key in declared if counts[key] > 1},
        }
        if result is not None:
            vector, info = result
            if (
                sorted(info["taxa_found"]) != matched
                or info["num_taxa"] != len(declared)
                or info["num_taxa_found"] != len(matched)
                or info["coverage_pct"] != len(matched) / len(declared) * 100
                or not np.array_equal(
                    vector, np.mean([vectors[key] for key in ids if key in vectors], axis=0)
                )
                or not np.isfinite(vector).all()
                or not np.any(vector)
            ):
                raise ValueError(f"Aggregation mismatch for {name}")
            matrix[name], metadata[name] = vector, info
    if not matrix:
        raise ValueError("No eligible communities")
    return matrix, metadata, coverage


def check_receipt(receipt, specs):
    """Verify a public snapshot without imposing today's KB size on earlier releases."""
    spec = specs["taxonomic"]
    coverage = receipt["communities"]
    pages = receipt.get("pages")
    if (
        not coverage
        or receipt["source_sha256"] != spec["sha256"]
        or receipt["model"] != spec["model"]
        or receipt["dimensions"] != spec["dimensions"]
        or receipt["min_coverage"] != MIN_COVERAGE
        or receipt["community_count"] != len(coverage)
        or receipt["selected_count"] != sum(row["selected"] for row in coverage.values())
        or not isinstance(pages, dict)
        or set(pages) != set(MAPS.values())
    ):
        raise ValueError("Taxonomic receipt mismatch")
    for method, name in MAPS.items():
        pin = pages[name]
        if (
            not isinstance(pin, dict)
            or pin.get("method") != method
            or not isinstance(pin.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", pin["sha256"])
        ):
            raise ValueError(f"Invalid map pin for {name}")
    for key, row in coverage.items():
        declared, matched = row["declared"], row["matched"]
        repeated = row.get("repeated_ids")
        missing = row.get("rows_without_ncbi_id")
        eligible = bool(matched) and len(matched) >= len(declared) * MIN_COVERAGE
        if (
            sorted(set(declared)) != declared
            or sorted(set(matched)) != matched
            or not set(matched) <= set(declared)
            or type(missing) is not int
            or missing < 0
            or not isinstance(repeated, dict)
            or any(
                taxon not in declared or type(n) is not int or n < 2
                for taxon, n in repeated.items()
            )
            or row["selected"] is not eligible
        ):
            raise ValueError(f"Invalid coverage entry {key}")


def check_page(page, coverage, docs):
    """Validate the serialized data rather than just the in-memory input."""
    raw = page.read_text(encoding="utf-8").split("const communityData = ", 1)[1]
    data, _ = json.JSONDecoder().raw_decode(raw)
    selected = [key for key, row in coverage.items() if row["selected"]]
    if [row["id"] for row in data] != selected:
        raise ValueError(f"Published selection mismatch in {page.name}")
    coords = np.array([[row["umap_x"], row["umap_y"]] for row in data], dtype=float)
    if not np.isfinite(coords).all() or np.any(np.ptp(coords, axis=0) == 0):
        raise ValueError(f"Invalid projection in {page.name}")
    for row in data:
        key = row["id"]
        declared = len(coverage[key]["declared"])
        matched = len(coverage[key]["matched"])
        if (
            row["num_taxa"] != declared
            or row["num_taxa_found"] != matched
            or row["num_taxa_missing"] != declared - matched
            or row["coverage_pct"] != matched / declared * 100
            or row["url"] != f"communities/{key}.html"
            or not (docs / row["url"]).is_file()
        ):
            raise ValueError(f"Published counts or route mismatch for {key}")
    return data


def build_maps(matrix, metadata, coverage, spec):
    from communitymech.embedding import UMAPReducer
    from communitymech.visualization.umap_generator import UMAPVisualizationGenerator

    generator = UMAPVisualizationGenerator()
    receipt = {
        "source_sha256": spec["sha256"],
        "model": spec["model"],
        "dimensions": spec["dimensions"],
        "min_coverage": MIN_COVERAGE,
        "seed": 42,
        "pacmap_version": version("pacmap"),
        "aggregation": "Mean of matched declarations including repeats, then L2 normalization",
        "sfdp_graph": "Symmetric union of 15 nearest neighbors",
        "community_count": len(coverage),
        "selected_count": len(matrix),
        "communities": coverage,
        "pages": {},
    }
    with tempfile.TemporaryDirectory(dir=REPO_ROOT) as tmp:
        stage = Path(tmp)
        for method, filename in MAPS.items():
            frame = UMAPReducer(method=method, random_state=42).fit_transform(matrix)
            points = generator._build_community_data(frame, metadata, KB_COMMUNITIES)
            generator._render_html(
                points,
                stage / filename,
                projection_label="PaCMAP" if method == "pacmap" else "Layout",
                total_records=len(coverage),
                min_coverage=MIN_COVERAGE,
                coverage_report=True,
            )
            check_page(stage / filename, coverage, DOCS)
            receipt["pages"][filename] = {"method": method, "sha256": digest(stage / filename)}
        report = "taxonomic_coverage.json"
        (stage / report).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        for filename in [*MAPS.values(), report]:
            (stage / filename).replace(DOCS / filename)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=REPO_ROOT / "data/embeddings")
    parser.add_argument("--only", choices=["text", "protein", "taxonomic", "structure-only"])
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    if args.build and args.only not in {None, "taxonomic"}:
        parser.error("Only the taxonomic views are regenerated")
    specs = json.loads(REFERENCES.read_text(encoding="utf-8"))
    for name in [args.only] if args.only else ["text", "protein", "taxonomic"]:
        spec = specs[name]
        path = args.source_dir / spec["filename"]
        if path.stat().st_size != spec["bytes"]:
            raise ValueError(f"Wrong source size for {path.name}")
        if args.plan:
            print(name, spec["model"], spec["dimensions"], path.name, path.stat().st_size)
            continue
        if name in {"text", "protein"}:
            check_npz(path, spec, protein=name == "protein")
            continue
        records = load_taxonomy(KB_COMMUNITIES)
        wanted = {key for ids in records.values() for key in ids if key is not None}
        print(f"Scanning for {len(wanted)} taxon IDs across {len(records)} communities", flush=True)
        vectors = taxon_vectors(path, wanted, spec)
        print(f"{spec['model']}: verified SHA-256 and {spec['dimensions']} dimensions")
        matrix, metadata, coverage = reference_matrix(KB_COMMUNITIES, records, vectors)
        print(f"Matched {len(vectors)} taxon IDs. Selected {len(matrix)}/{len(records)}.")
        if args.build:
            build_maps(matrix, metadata, coverage, spec)


if __name__ == "__main__":
    main()
