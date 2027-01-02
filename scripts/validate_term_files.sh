#!/usr/bin/env bash
# A normal batch shares one validator. A malformed input can abort its file loop.
set -eu
validator=(uv run linkml-term-validator validate-data -s src/communitymech/schema/communitymech.yaml --labels)
if [[ ${1:-} == --target-class ]]; then
    validator+=(--target-class "$2")
    shift 2
fi
if [[ $# -eq 0 ]]; then
    echo "No input files for label validation" >&2
    exit 1
fi

if report=$("${validator[@]}" "$@" 2>&1); then
    printf '%s\n' "$report"
    exit 0
fi

# Recover every file's diagnostics, even those after a parse or adapter error.
failed=0
for file in "$@"; do
    echo "Validating terms in $file..."
    "${validator[@]}" "$file" || failed=1
done
if [[ $failed == 0 ]]; then
    printf 'Only the batch failed:\n%s\n' "$report" >&2
fi
exit 1
