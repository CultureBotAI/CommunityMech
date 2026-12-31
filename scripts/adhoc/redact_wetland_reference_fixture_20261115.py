"""Rebind only the public contract fixture for the wetland measurement (#2910).

Pipe project_wetland_reference_fixture_20261115.jq output to stdin. The measured
result, receipt and outer log are separate from their public projections.
"""

import hashlib
import json
import sys
from pathlib import PurePosixPath


def encode(value):
    return (json.dumps(value, indent=2) + "\n").encode()


def project(case):
    measurement, receipt = case["measurement"], case["receipt"]
    provenance = case["provenance"]
    raw_digest = hashlib.sha256(encode(measurement)).hexdigest()
    if not (
        raw_digest == provenance["measurement_raw_sha256"] == receipt["measurement_sha256"]
        and case["shell"]["log_sha256"] == provenance["receipt_raw_sha256"]
    ):
        raise ValueError("original wetland measurement or receipt differs")
    args = measurement["invocation"]["argv"]
    target = receipt["target"]
    prefix = args[1].removesuffix(target)
    if not prefix.startswith("/") or not prefix.endswith("/") or prefix == "/":
        raise ValueError("expected an absolute source checkout")
    for index in (1, 3, 5, 7):
        argument = PurePosixPath(args[index]).relative_to(prefix)
        if ".." in argument.parts or (index == 1 and str(argument) != target):
            raise ValueError("unexpected path outside the measurement checkout")
        args[index] = str(argument)
    provenance["scope"] += (
        " Invocation paths are checkout-relative. The measurement and outer log hashes below"
        " bind the projected bytes. The original hashes are retained here."
    )
    receipt["measurement_sha256"] = hashlib.sha256(encode(measurement)).hexdigest()
    log = encode(receipt)
    case["shell"].update(log_sha256=hashlib.sha256(log).hexdigest(), log_bytes=len(log))
    return case


if __name__ == "__main__":
    sys.stdout.buffer.write(encode(project(json.load(sys.stdin))))
