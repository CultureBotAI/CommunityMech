"""Verify immutable review inputs without freezing today's evidence cache (#1998)."""

import hashlib
import re
import subprocess
from pathlib import PurePosixPath


def assert_historical_cache_hash(root, ledger, path, digest, *, allow_missing_tree=False):
    base = ledger["base_commit"]
    assert re.fullmatch(r"[0-9a-f]{40}", base), "Expected an immutable review commit"
    commit = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", f"{base}^{{commit}}"], text=True
    ).strip()
    assert commit == base, "Historical review base must identify a commit"
    if not allow_missing_tree or "base_tree" in ledger:
        tree = subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", f"{base}^{{tree}}"], text=True
        ).strip()
        assert tree == ledger["base_tree"], "Historical review tree mismatch"
    parts = PurePosixPath(path).parts
    assert len(parts) > 1 and parts[0] == "references_cache" and ".." not in parts, path
    content = subprocess.check_output(["git", "-C", str(root), "show", f"{base}:{path}"])
    assert hashlib.sha256(content).hexdigest() == digest, path


# The two corrected cache notes point to the same article under its DOI.
_POINTERS = {
    "references_cache/PMID_31409662.md": "10.1128_mSystems.00352-19",
    "references_cache/PMID_34964290.md": "10.1002_mbo3.1254",
}


def assert_cache_digest(root, path, digest, *, current=None):
    """Return the verified review bytes, reversing only the #1094 moves and links."""
    if path.startswith("references_cache/doi_DOI:") and path.endswith(".json"):
        path = path.replace("doi_DOI:", "doi_", 1)
    raw = (root / path).read_bytes() if current is None else current
    if path in _POINTERS:
        slug = _POINTERS[path]
        target = (root / path).with_name(f"doi_{slug}.txt")
        new = f"- See {target.name} for the DOI cache text.\n".encode()
        old = f"- See DOI_{slug}.md for the DOI-oriented cache notes.\n".encode()
        assert raw.count(new) == 1, path
        marker = b"===== OPEN-ACCESS FULL TEXT (Europe PMC "
        assert (
            marker in raw and raw.partition(marker)[2] == target.read_bytes().partition(marker)[2]
        )
        raw = raw.replace(new, old)
    assert hashlib.sha256(raw).hexdigest() == digest, path
    return raw
