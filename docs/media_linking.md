# Growth media links and ingredient identifiers

The linker matches growth media to CultureMech. It leaves existing ingredient
identifiers untouched. The retired six-digit MediaIngredientMech links have
no current target. The ingredient CSV reports the ChEBI ID already stored in
`chebi_term.term.id`. A row marked `mapped` has that ID. A row marked
`unmapped` still needs an identifier. Neither status verifies a match to a
MediaIngredientMech record.

## Architecture

### Core Utilities (`src/communitymech/utils/media_linker.py`)

**MediaFetcher**
- Reads CultureMech recipes from the configured index
- Implements TTL-based caching (default: 24 hours)
- Cache stored in `media_cache/` (gitignored)

**MediaMatcher**
- Fuzzy matching for medium names
- Exact match (case-insensitive) → fuzzy match (≥0.85 threshold)
- Supports manual overrides from `conf/media_mappings.yaml`

**CompositionMerger**
- Merges CultureMech ingredients with existing community-curated data
- Marks source: "CultureMech" vs "community_curated"
- Preserves existing ingredients, adds new ones

### CLI Script (`scripts/link_growth_media.py`)

Command-line tool for batch processing all community YAML files.

**Features:**
- Dry-run mode for previewing changes
- Single community or batch processing
- Configurable fuzzy matching threshold
- Cache control (TTL, no-cache flag)
- Color-coded output with statistics
- Backup originals before modification

## Usage

### Preview changes (dry-run)
```bash
just link-media-dry
```

### Apply changes
```bash
just link-media
```

### Generate mapping reports
```bash
just link-media-report
```

This generates three reports in `reports/`:
- `ingredient_mapping.csv` - All ingredients with mapping status
- `media_mapping.csv` - All media with mapping status
- `media_linking_summary.txt` - Human-readable summary

### Process single community
```bash
uv run python scripts/link_growth_media.py --community-id EcoFAB_Ring_Trial_SynCom17 --dry-run
```

### Advanced options
```bash
uv run python scripts/link_growth_media.py \
  --dry-run \
  --fuzzy-threshold 0.9 \
  --cache-ttl 3600 \
  --no-cache \
  --limit 10 \
  --ingredient-report reports/ingredients.csv \
  --media-report reports/media.csv \
  --summary-report reports/summary.txt
```

## Reporting

### Report Formats

**Ingredient Mapping CSV** (`ingredient_mapping.csv`)
```csv
ingredient_name,community_id,media_name,mapped_id,match_score,status
example,ExampleCommunity,Example medium,CHEBI:123,,mapped
unidentified,ExampleCommunity,Example medium,,,unmapped
```

**Media Mapping CSV** (`media_mapping.csv`)
```csv
media_name,community_id,mapped_id,match_score,status
R2A medium,EcoFAB_Ring_Trial_SynCom17,CultureMech:000042,1.000,mapped
LB medium,Synechococcus_Ecoli_SPC,CultureMech:000001,1.000,mapped
```

**Summary Report** (`media_linking_summary.txt`)
- Human-readable text report
- Statistics on mapping success
- Lists of mapped and unmapped items
- Communities where each ingredient appears

### Using Reports for Curation

1. **Identify unmapped ingredients**: Review `ingredient_mapping.csv` for `status=unmapped`
2. Check source evidence before adding a ChEBI term. Manual overrides apply only to media.
3. **Re-run with reports**: Generate updated reports to verify fixes
4. **Track progress**: Use summary report to monitor curation completeness

## Configuration

### Manual Overrides (`conf/media_mappings.yaml`)

Provide explicit mappings when fuzzy matching fails:

```yaml
media_overrides:
  "R2A medium":
    culturemech_id: "CultureMech:000042"
    note: "Standard R2A for heterotrophs"
```

## Schema Structure

Each `MicrobialCommunity` can have `growth_media[]`:

```yaml
growth_media:
  - name: R2A medium
    culturemech_id: CultureMech:000042
    culturemech_url: https://github.com/CultureBotAI/CultureMech/...
    composition:
      - name: yeast extract
        concentration: "0.5"
        unit: g/L
        from_source: CultureMech
      - name: glucose
        concentration: "1.0"
        unit: g/L
        chebi_term:
          preferred_term: glucose
          term:
            id: CHEBI:17234
            label: glucose
        from_source: community_curated
    ph: "7.0"
    temperature: "30"
    temperature_unit: "°C"
    atmosphere: aerobic
```

## External Data Sources

### CultureMech
- Repository: https://github.com/CultureBotAI/CultureMech
- Find recipe YAML by category under `data/normalized_yaml/`. See the [example existence check](cross_repo_linking.md#cross-repo-id-validator).

## Implementation Notes

1. **Cache Management**: The `media_cache/` directory is gitignored. Cached data is stored as JSON with timestamp validation.

2. **Fuzzy Matching**: Uses `difflib.SequenceMatcher` with default threshold 0.85. Adjust via `--fuzzy-threshold` flag.

3. **Source Tracking**: Ingredients are marked with `from_source` field to distinguish CultureMech imports from manual curation.

4. **Validation**: All changes preserve LinkML schema compliance. Run `just validate-all` after applying.

## Verification

After running the script, validate the results:

```bash
just link-media
just validate-all
```

## See Also

- **[Cross-Repo Environmental Linking](cross_repo_linking.md)** -- Environment-based linking via `related_media` and `related_ingredients` fields (complements the cultivation-based linking described here)
- LinkML schema: `src/communitymech/schema/communitymech.yaml`
- GrowthMedia class definition
- GrowthMediaComponent class definition
