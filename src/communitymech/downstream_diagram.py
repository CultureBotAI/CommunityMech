"""Lay out explicit downstream links on the reviewed community record pages."""

import hashlib
import json
import textwrap
from collections import Counter

# Key each published view to its record and the exact labels and links it shows.
# Descriptive prose or evidence edits therefore do not invalidate the diagram.
PUBLISHED = {
    "CommunityMech:000009": "bee701ecd9527e2aeaafb9fb32bfd81a85c36da9eb1de1f8861a9d5d9927313a",
    "CommunityMech:000154": "995f4ea40516f208fefa3f51650845240659cfb3a6eab3349b5703159e2565ce",
    "CommunityMech:000164": "ce783b0b21fcbc3fa1bb7933d9f9c769710713a6cc73d8bbf711fac2d06513f1",
    "CommunityMech:000215": "593d163117e5e5f287983e500035dd267e72be1465d24f1e9b341cd8c34757c1",
    "CommunityMech:000277": "ce3d254e964dbfdf789ce1bed33056ea3e47cbcde87331a0ca90f53faaae3677",
}


def downstream_pairs(interactions):
    names = Counter(item.get("name") for item in interactions)
    pairs = []
    for item in interactions:
        source = item.get("name")
        for link in item.get("downstream") or []:
            target = link.get("target")
            if not source or not target or names[source] != 1 or names[target] != 1:
                return []
            pairs.append((source, target))
    return pairs


def fingerprint(pairs):
    encoded = json.dumps(pairs, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def downstream_diagram(record):
    expected = PUBLISHED.get(record.get("id"))
    if expected is None:
        return None
    pairs = downstream_pairs(record.get("ecological_interactions") or [])
    if not pairs or fingerprint(pairs) != expected:
        return None

    # Source/target columns preserve cycles and convergence without inferring links.
    columns = []
    centers = []
    bottoms = []
    for side in (0, 1):
        nodes = []
        positions = {}
        y = 44
        for name in dict.fromkeys(pair[side] for pair in pairs):
            lines = textwrap.wrap(name, width=31)
            height = 18 + 18 * len(lines)
            nodes.append({"name": name, "lines": lines, "y": y, "height": height})
            positions[name] = y + height // 2
            y += height + 20
        columns.append(nodes)
        centers.append(positions)
        bottoms.append(y)
    edges = [{"source": s, "target": t, "y1": centers[0][s], "y2": centers[1][t]} for s, t in pairs]
    return {"columns": columns, "edges": edges, "height": max(bottoms)}
