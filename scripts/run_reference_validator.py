"""Run the pinned LinkML CLI with CommunityMech's DOI cache spelling (#1091).

The fetcher normalizes doi: to DOI: before looking on disk. Prefer the
repository's lowercase prefix for both Markdown and the legacy text fallback.
Leave source selection, writes, and validation to the installed CLI.
"""

from pathlib import Path
from unittest.mock import patch

from linkml_reference_validator.cli import main
from linkml_reference_validator.etl.reference_fetcher import ReferenceFetcher

from communitymech.paths import canonical_cache_name

_original_path = ReferenceFetcher.get_cache_path


def _read_path(fetcher: ReferenceFetcher, reference_id: str) -> Path:
    path = _original_path(fetcher, reference_id)
    if reference_id.startswith("DOI:"):
        name = canonical_cache_name(path.name)
        if name:
            local = path.with_name(name)
            if local.is_file() or local.with_suffix(".txt").is_file():
                return local
    return path


if __name__ == "__main__":
    with patch.object(ReferenceFetcher, "get_cache_path", _read_path):
        main()
