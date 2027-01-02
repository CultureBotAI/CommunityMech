"""Report stored GTDB membership coverage without running the grounding tool."""

from collections import Counter

import yaml

from communitymech.paths import record_files


def main() -> None:
    statuses = Counter()
    ranks = dict.fromkeys("sgfocpd", 0)
    informative = 0
    for path in record_files():
        record = yaml.safe_load(path.read_bytes())
        for member in record.get("taxonomy") or []:
            term = member.get("taxon_term")
            if term is None:
                continue
            statuses[term.get("gtdb_grounding_status", "MISSING")] += 1
            block = term.get("gtdb_classification")
            if block is None:
                continue
            rank = block["gtdb_id"].removeprefix("GTDB:").split("__", 1)[0]
            ranks[rank] += 1
            if rank in ("s", "g") or (rank != "d" and block.get("is_reclassified")):
                informative += 1

    total = sum(statuses.values())
    if not total:
        raise SystemExit("No taxonomy members with taxon_term found")
    grounded = sum(ranks.values())
    print("Status:", *(f"{name}={n}" for name, n in sorted(statuses.items())))
    print("Rank:", *(f"{rank}__={n}" for rank, n in ranks.items()))
    for label, count in (
        ("Grounded", grounded),
        ("Excluding domain", grounded - ranks["d"]),
        ("Species, genus or renamed higher rank", informative),
    ):
        print(f"{label}: {count}/{total} ({count / total:.1%})")


if __name__ == "__main__":
    main()
