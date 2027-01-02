"""Force-directed 2D layout of a union-kNN graph over embeddings, via Graphviz sfdp.

Self-contained: scikit-learn (kNN) + the `sfdp` binary (Graphviz). No pygraphviz/
pydot needed. Deterministic-ish via -Gstart=<seed>. Rows are L2-normalized so the
Euclidean kNN mirrors the cosine metric used elsewhere. Output row order == input.
"""

import subprocess

import numpy as np
from sklearn.neighbors import kneighbors_graph  # type: ignore[import-untyped]
from sklearn.preprocessing import normalize  # type: ignore[import-untyped]


def sfdp_layout(matrix, k=15, seed=42, sfdp_bin="sfdp"):
    """Return an (n, 2) float32 array of 2D coordinates for the rows of `matrix`."""
    matrix = np.asarray(matrix, dtype="float32")
    n = matrix.shape[0]
    if n == 0:
        return np.zeros((0, 2), dtype="float32")
    matrix = normalize(matrix)
    if n == 1:
        return np.zeros((1, 2), dtype="float32")
    k = min(k, n - 1)
    adj = kneighbors_graph(matrix, n_neighbors=k, mode="connectivity")
    adj = adj.maximum(adj.T)  # symmetric union-kNN graph
    coo = adj.tocoo()
    edges = {
        (min(i, j), max(i, j))
        for i, j in zip(coo.row.tolist(), coo.col.tolist(), strict=True)
        if i != j
    }
    dot = "\n".join(
        ["graph G {"]
        + [f"{i};" for i in range(n)]
        + [f"{i}--{j};" for i, j in sorted(edges)]
        + ["}"]
    )
    out = subprocess.run(
        [sfdp_bin, "-Tplain", f"-Gstart={seed}", "-Goverlap=prism", "-Gsmoothing=triangle"],
        input=dot,
        capture_output=True,
        text=True,
        timeout=900,
    )
    if out.returncode != 0:
        raise RuntimeError(f"sfdp failed (is graphviz installed?): {out.stderr[:300]}")
    return _coordinates(out.stdout, n)


def _coordinates(output: str, n: int) -> np.ndarray:
    """Require one finite position per input node, including node zero."""
    xy = np.full((n, 2), np.nan, dtype="float32")
    seen = set()
    for ln in output.splitlines():
        if ln.startswith("node "):
            p = ln.split()
            idx = int(p[1])
            if not 0 <= idx < n or idx in seen:
                raise ValueError(f"Unexpected Graphviz node {idx}")
            seen.add(idx)
            xy[idx, 0] = float(p[2])
            xy[idx, 1] = float(p[3])
    if not np.isfinite(xy).all():
        raise ValueError("Missing or nonfinite Graphviz coordinates")
    return xy
