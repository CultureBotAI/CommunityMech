"""Shared checks for attaching Europe PMC terms to a single article."""

import re

# A PubMed abstract with affiliations can reach ~7 kB. The bodies in #754
# ranged from 10 to 139 kB. Size alone cannot establish a licence.
BODY_BYTES = 9000
RIGHTS = re.compile(
    r"All rights are reserved|All rights reserved|"
    r"Copyright\s+©\s+\d{4},\s+American Association|"
    r"©\s*\d{4}\s+Elsevier",
    re.I,
)
CC = re.compile(r"CC[- ]BY(?:[- ](?:NC(?:[- ](?:ND|SA))?|ND|SA))?(?: \d\.\d)?", re.I)


def looks_like_abstract(text: str) -> bool:
    """Rule out older full articles even when they lack the current delimiter."""
    return len(text.encode()) <= BODY_BYTES and not re.search(
        r"^Full text \(re-fetched\b", text, re.M | re.I
    )
