# Filter Panel Testing Guide

## Testing Both Pages

The filtering system is now available on **two pages**:
1. [Record browser](browser.html) - Community card grid
2. [Taxonomic map](community_umap.html) - Interactive visualization

Use the browser total for the card grid and the plotted total for the scatterplot. The [landing page](index.html) gives both figures.

## Manual Testing Checklist for Both Pages

### 1. Enhanced Search Functionality
- [ ] Open `docs/community_umap.html` in browser
- [ ] Type "AMD" in search box → should highlight matching AMD communities
- [ ] Type "Richmond" → should show the matching records
- [ ] Type "acid" → should match environment field and show relevant communities
- [ ] Click clear button (✕) → should reset search and show the full plotted set
- [ ] Search counter should update: the number of matches out of the plotted total

### 2. Category Facet
- [ ] Check "AMD" checkbox → should filter to matching AMD communities
- [ ] Check both "AMD" and "DIET" → should show both categories (OR logic)
- [ ] Click "All" button → should check all available category boxes
- [ ] Click "None" button → should uncheck all boxes
- [ ] Counts should update dynamically: compare the displayed count with the matching rows.

### 3. Ecological State Facet
- [ ] Check "STABLE" → should filter to stable communities
- [ ] Check "ENGINEERED" → should add engineered communities to filter
- [ ] Uncheck boxes → should update visualization immediately

### 4. Origin Facet
- [ ] Check "NATURAL" → should filter to natural communities
- [ ] Check "SYNTHETIC" → should add synthetic communities
- [ ] Multiple selections should work (OR logic)

### 5. Combined Filters (AND logic between facet types)
- [ ] Search "iron" + check "AMD" → should show intersection
- [ ] Search + Category + State → should combine all filters
- [ ] Filtered points should fade to opacity 0.1
- [ ] Visible points should remain at opacity 0.8

### 6. Active Filters Summary
- [ ] Apply any filter → yellow "Active Filters" box should appear
- [ ] Should show removable tags: "Search: term", "Category: AMD", etc.
- [ ] Click ✕ on tag → should remove that specific filter
- [ ] Click "Clear All" button → should reset all filters
- [ ] Summary should hide when no filters active

### 7. Zoom/Pan Preservation
- [ ] Apply filter → zoom in → change filter
- [ ] Verify zoom level is preserved (no reset to default view)
- [ ] Pan to different area → apply filter → verify pan preserved

### 8. Facet Collapse/Expand
- [ ] Click on "Category" header → should collapse facet (show + icon)
- [ ] Click again → should expand facet (show − icon)
- [ ] Same for "Ecological State" and "Origin" facets

### 9. Responsive Layout
- [ ] Resize browser to < 1200px width
- [ ] Filter panel should move above plot (vertical stacking)
- [ ] All functionality should still work

### 10. Color/Size Controls Compatibility
- [ ] Change "Color by" dropdown → filters should persist
- [ ] Change "Size by" dropdown → filters should persist
- [ ] Filtered state should be maintained after visualization updates

### 11. Performance
- [ ] Typing in search should have ~150ms debounce (smooth, no lag)
- [ ] Checking/unchecking facets should update instantly
- [ ] No JavaScript errors in browser console (F12)

### 12. Counts and Statistics
- [ ] Initial load: the number shown matches the number of records plotted
- [ ] After filtering: counts should accurately reflect visible communities
- [ ] Facet counts should update based on current filter state
- [ ] All counts should be consistent and accurate

## Browser Compatibility
Test in:
- [ ] Chrome/Edge (Chromium)
- [ ] Firefox
- [ ] Safari

## Expected Results Summary

### UMAP Page (`community_umap.html`)

**Initial State:**
- One point per selected community in the [coverage report](taxonomic_coverage.json)
- All facets expanded with counts
- No active filters
- Search bar empty

**After Filtering:**
- Filtered points at opacity 0.1 (nearly invisible)
- Visible points at opacity 0.8 (normal)
- Active filters summary visible with yellow background
- Dynamic count updates
- Removable filter tags
- Zoom/pan state preserved

### Record browser (`browser.html`)

**Initial State:**
- One card per community in the catalogue
- All facets expanded with counts
- No active filters
- Search bar empty

**After Filtering:**
- Filtered cards completely hidden (display: none)
- Visible cards remain in grid
- Active filters summary visible with yellow background
- Dynamic count updates
- Removable filter tags
- Grid layout adjusts dynamically

**User Experience (Both Pages):**
- Smooth, responsive filtering
- No page reloads
- Clear visual feedback
- Intuitive controls
- Consistent UI across both pages
