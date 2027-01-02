# Check quotation coverage offline

The reference validator’s “Total checks” counts issues. To see how many quotations
it compared, use the coverage command below. It inventories each `snippet` and
`supporting_text`, then observes the installed validator’s comparisons with the
saved article cache. It checks which reference each quotation reached. A match
alone cannot establish that a source supports a scientific claim.

## Try one complete record

Run these commands in order in one shell at the checkout root, with the locked
development environment installed. The first command lists the selected files
without running the validator. The inventory comprises top-level YAML records
in `kb/communities` and `data/isolates`. It must match the current Git revision.
Taxon records are outside this check.

```bash
just --no-dotenv reference-assertion-coverage --plan
mkdir -p .temp
work=$(mktemp -d .temp/reference-check.XXXXXX)
record=kb/communities/Clostridium_Ecoli_Nitratidesulfovibrio_Minority_Mediator_Consortium.yaml
just --no-dotenv reference-assertion-coverage --record "$record" --canary --plan
just --no-dotenv reference-assertion-coverage --record "$record" --canary --output "$work/control"
just --no-dotenv reference-assertion-coverage --record "$record" --output "$work/record"
```

The control checks the complete record, substitutes one deliberately unmatched
quotation in a scratch input, then checks the original again. Expect zero, one
and zero native issues with every quotation compared each time. Only this record
is accepted with `--canary`. The last command measures the original once.
The plan and the run reject repeated or unknown paths. For a larger selection
repeat `--record` with distinct paths. Omit it to select the entire inventory.

## Read the result

Each run needs a new directory under `.temp`. Inspect `receipt.json` and the
case logs there. Keep the raw results private. The validator reads local files
only and neither fills missing caches nor substitutes supplement text.

- Exit 0 means every quotation was compared and passed, or the control succeeded.
- Exit 1 means a valid measurement found a mismatch or left quotations unchecked.
  See `assertion_status_counts` and each record’s `assertions` for paths and reasons.
- Exit 2 means the run was refused or invalid, including zero actual comparisons,
  changed inputs or a failed control.

For example, the Asgard wetland record currently has 13 quotations.
The validator compares 11. The two under `associated_datasets` lack excerpt
annotations and remain visible as `unannotated_excerpt`. A native exit of zero
therefore still gives coverage exit 1. The control never counts omissions as matches.
