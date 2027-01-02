"""Exercise the maintained sequence-map drawing code with the published coordinates."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_sequence_labels_make_room_for_hover_and_selection():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for the canvas drawing check")
    template = (ROOT / "src/communitymech/templates/sequence_map.html").read_text()
    draw = template[
        template.index("function getCoords(") : template.index("function updateFacetCounts(")
    ]
    records = json.loads((ROOT / "data/embeddings/sequence_map.json").read_text())["records"]
    script = """
    const assert = require("node:assert/strict");
    const state = {zoom: 1, panX: 0, panY: 0, projection: 'pacmap'};
    const RECORD_BY_ACC = new Map(RECORDS.map(r => [r.accession, r]));
    const colorMaps = {guild: new Map()};
    const matchesRecord = () => true;
    const canvas = {clientHeight: 580};
    const document = {getElementById: () => ({})};
    const getComputedStyle = () => ({getPropertyValue: () => ''});
    const labels = [];
    const ctx = {
        clearRect() { labels.length = 0; },
        save() {}, restore() {}, beginPath() {}, arc() {}, fill() {}, stroke() {},
        moveTo() {}, lineTo() {},
        measureText(text) { return {width: text.length * 7}; },
        fillText(text, x, y) { labels.push({text, x, y, right: x + this.measureText(text).width}); }
    };
    function check() {
        draw();
        assert.ok(labels.length > 0);
        for (const [i, a] of labels.entries()) {
            assert.ok(a.x >= 0 && a.right <= canvas.clientWidth, a.text);
            for (const b of labels.slice(i + 1)) {
                assert.ok(a.right <= b.x || b.right <= a.x || Math.abs(a.y - b.y) >= 12,
                          a.text + ' overlaps ' + b.text);
            }
        }
        for (const acc of [state.hoveredAcc, state.selectedAcc]) {
            if (acc) assert.ok(labels.some(l => l.text === RECORD_BY_ACC.get(acc).gene_symbol));
        }
    }
    for (const width of [340, 550]) {
        canvas.clientWidth = width;  // Map widths at 390 and 1280 px.
        Object.assign(state, {zoom: 1, panX: 0, panY: 0, hoveredAcc: null, selectedAcc: null});
        check();
        for (const r of RECORDS) {
            state.hoveredAcc = r.accession;
            check();
        }
        state.selectedAcc = RECORDS.find(r => r.gene_symbol === 'omcZ').accession;
        state.hoveredAcc = RECORDS.find(r => r.gene_symbol === 'omcS').accession;
        check();
        Object.assign(state, {zoom: 1.25, panX: 35, panY: -20});
        check();
    }
    """
    subprocess.run(
        [node],
        input=f"const RECORDS = {json.dumps(records)};\n{draw}\n{script}",
        text=True,
        check=True,
    )
