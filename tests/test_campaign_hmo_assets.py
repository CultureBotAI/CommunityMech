"""Offline guards for the #1428/#2828/#2843 primary-asset capture, 2026-11-15."""

import importlib.util
import io
import json
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/adhoc/fetch_campaign_hmo_assets_20261115.py"
SPEC = importlib.util.spec_from_file_location("hmo_assets", SCRIPT)
assert SPEC and SPEC.loader
assets = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(assets)


@pytest.fixture
def capture(tmp_path, monkeypatch):
    """Exercise receipt writing with synthetic inputs and an in-memory HTTP response."""
    article = tmp_path / "article.xml"
    article.write_bytes(b"<article/>")
    monkeypatch.setattr(assets, "ROOT", tmp_path)
    monkeypatch.setattr(assets, "STATE", tmp_path)
    monkeypatch.setattr(assets, "ARTICLE", article)
    monkeypatch.setattr(assets, "__file__", str(tmp_path / SCRIPT.name))
    for name in (assets.TARGET, assets.CACHE, SCRIPT.name):
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"fixture")
    monkeypatch.setattr(assets.subprocess, "check_output", lambda *a, **kw: "a" * 40)

    def run(raw, *, length=None, name="figure.jpg", mime="image/jpeg", final_url=None):
        url = f"https://cdn.ncbi.nlm.nih.gov/pmc/{name}"
        plan = {
            "id": "fixture",
            "filename": name,
            "url": url,
            "expected_bytes": None,
            "expected_dimensions": [795, 475],
        }
        monkeypatch.setattr(assets, "asset_plan", lambda *_: plan)
        response = io.BytesIO(raw)
        response.status = 200
        response.url = final_url or url
        response.headers = Message()
        response.headers["Content-Type"] = mime
        if length is not None:
            response.headers["Content-Length"] = str(length)
        opener = SimpleNamespace(open=lambda request, timeout: response)
        monkeypatch.setattr(assets.urllib.request, "build_opener", lambda *_: opener)
        args = SimpleNamespace(
            output=tmp_path / "capture", asset=["fixture"], expected_revision="a" * 40, plan=False
        )
        assets.run(args)

    return run


@pytest.fixture
def jpeg():
    stream = io.BytesIO()
    Image.new("RGB", (795, 475), "white").save(stream, format="JPEG")
    return stream.getvalue()


@pytest.mark.parametrize("with_length", [True, False])
def test_complete_asset_gets_receipts(capture, jpeg, tmp_path, with_length):
    capture(jpeg, length=len(jpeg) if with_length else None)
    assert (tmp_path / "capture/fixture.receipt.json").is_file()
    assert (tmp_path / "capture/receipt.json").is_file()


@pytest.mark.parametrize("delta", [100, -100])
def test_asset_length_mismatch_refuses_receipts(capture, jpeg, tmp_path, delta):
    with pytest.raises(ValueError, match="Content-Length"):
        capture(jpeg, length=len(jpeg) + delta)
    assert (tmp_path / "capture/failure.json").is_file()
    assert not list((tmp_path / "capture").glob("*receipt.json"))


@pytest.mark.parametrize("path", ["pmc/another.jpg", "other/figure.jpg"])
def test_same_size_asset_at_another_allowed_address_is_refused(capture, jpeg, tmp_path, path):
    final = f"https://cdn.ncbi.nlm.nih.gov/{path}"
    with pytest.raises(ValueError, match="planned URL"):
        capture(jpeg, length=len(jpeg), final_url=final)
    assert (tmp_path / "capture/failure.json").is_file()
    assert not list((tmp_path / "capture").glob("*receipt.json"))


def workbook_bytes(defect, *, chart=None):
    book = Workbook()
    book.active["A1"] = "first"
    book.create_sheet("Second")["A1"] = 12345
    if chart:
        plot = BarChart()
        plot.add_data(Reference(book["Second"], min_col=1, min_row=1))
        if chart == "separate":
            book.create_chartsheet("Summary", index=1).add_chart(plot)
        else:
            book.active.add_chart(plot, "C1")
    original = io.BytesIO()
    book.save(original)
    book.close()
    # Store the parts uncompressed so we can change bytes without changing size.
    output = io.BytesIO()
    with ZipFile(original) as source, ZipFile(output, "w") as target:
        for name in source.namelist():
            data = source.read(name)
            if name == "xl/chartsheets/sheet1.xml" and defect == "missing-chart":
                continue
            if name == "xl/_rels/workbook.xml.rels" and defect == "wrong-type":
                assert data.count(b"/relationships/chartsheet") == 1
                data = data.replace(b"/relationships/chartsheet", b"/relationships/worksheet")
            if name == "xl/worksheets/sheet2.xml":
                if defect == "missing":
                    continue
                if defect == "bad-cell":
                    # Valid ZIP checksums and XML, but an unreadable numeric cell.
                    assert data.count(b"<v>12345</v>") == 1
                    data = data.replace(b"<v>12345</v>", b"<v>wrong</v>")
            target.writestr(name, data)
        target.writestr("unused.txt", b"checksum-control")
    raw = output.getvalue()
    if defect in ("bad-sheet-crc", "bad-other-crc"):
        marker = b"<v>12345</v>" if defect == "bad-sheet-crc" else b"checksum-control"
        assert raw.count(marker) == 1
        raw = raw.replace(marker, marker.upper())
        with ZipFile(io.BytesIO(raw)) as archive:
            assert archive.testzip() is not None
    return raw


@pytest.mark.parametrize("defect", [None, "bad-sheet-crc", "bad-other-crc", "missing", "bad-cell"])
def test_workbook_requires_every_sheet_and_valid_checksums(capture, tmp_path, defect):
    raw = workbook_bytes(defect)
    options = {"name": "source.xlsx", "mime": "application/octet-stream", "length": len(raw)}
    if defect is None:
        capture(raw, **options)
        assert (tmp_path / "capture/receipt.json").is_file()
    else:
        with pytest.raises(ValueError):
            capture(raw, **options)
        assert (tmp_path / "capture/failure.json").is_file()
        assert not list((tmp_path / "capture").glob("*receipt.json"))


@pytest.mark.parametrize("chart", ["embedded", "separate"])
def test_chart_preserves_full_workbook_index(capture, tmp_path, chart):
    raw = workbook_bytes(None, chart=chart)
    capture(raw, name="source.xlsx", mime="application/octet-stream", length=len(raw))
    receipt = json.loads((tmp_path / "capture/fixture.receipt.json").read_bytes())
    names = [row["name"] for row in receipt["content"]["worksheets"]]
    assert names == (["Sheet", "Summary", "Second"] if chart == "separate" else ["Sheet", "Second"])
    assert (tmp_path / "capture/receipt.json").is_file()


@pytest.mark.parametrize(
    ("defect", "message"),
    [
        ("missing-chart", "missing workbook sheet"),
        ("wrong-type", "sheet type differs"),
        ("missing", "missing workbook sheet"),
        ("bad-cell", "wrong"),
        ("bad-sheet-crc", "bad ZIP checksum"),
        ("bad-other-crc", "bad ZIP checksum"),
    ],
)
def test_chart_does_not_hide_invalid_parts_or_later_cells(capture, tmp_path, defect, message):
    raw = workbook_bytes(defect, chart="separate")
    with pytest.raises(ValueError, match=message):
        capture(raw, name="source.xlsx", mime="application/octet-stream", length=len(raw))
    assert (tmp_path / "capture/failure.json").is_file()
    assert not list((tmp_path / "capture").glob("*receipt.json"))


def rewrite_workbook_part(raw, part, old, new):
    """Change one XML attribute while preserving valid ZIP checksums."""
    output = io.BytesIO()
    with ZipFile(io.BytesIO(raw)) as source, ZipFile(output, "w") as target:
        assert part in source.namelist()
        for path in source.namelist():
            data = source.read(path)
            if path == part:
                assert data.count(old) == 1 and old != new
                data = data.replace(old, new)
            target.writestr(path, data)
    changed = output.getvalue()
    if len(old) == len(new):
        assert len(changed) == len(raw)
    with ZipFile(io.BytesIO(changed)) as archive:
        assert archive.testzip() is None
    return changed


@pytest.mark.parametrize(
    ("part", "old", "new"),
    [
        ("xl/_rels/workbook.xml.rels", b"worksheets/sheet2.xml", b"worksheets/sheet1.xml"),
        ("xl/workbook.xml", b'r:id="rId3"', b'r:id="rId1"'),
        ("xl/_rels/workbook.xml.rels", b"/xl/worksheets/sheet2.xml", b"worksheets/./sheet1.xml"),
    ],
)
def test_tabs_cannot_share_a_normalized_sheet_part(capture, tmp_path, part, old, new):
    raw = workbook_bytes("bad-cell", chart="separate")
    plan = {"filename": "source.xlsx", "expected_bytes": len(raw)}
    mime = "application/octet-stream"
    with pytest.raises(ValueError, match="wrong"):
        assets.inspect_format(raw, plan, mime)
    changed = rewrite_workbook_part(raw, part, old, new)
    with pytest.raises(ValueError, match="duplicate workbook sheet part"):
        capture(changed, name=plan["filename"], mime=mime, length=len(changed))
    assert (tmp_path / "capture/failure.json").is_file()
    assert not list((tmp_path / "capture").glob("*receipt.json"))
    with pytest.raises(ValueError, match="wrong"):
        assets.inspect_format(raw, plan, mime)


@pytest.mark.parametrize("duplicate", [b"Sheet", b"sHeEt", b"Summary"])
def test_duplicate_tab_titles_cannot_hide_distinct_data(capture, tmp_path, duplicate):
    raw = workbook_bytes(None, chart="separate")
    plan = {"filename": "source.xlsx", "expected_bytes": len(raw)}
    mime = "application/octet-stream"
    original, _ = assets.inspect_format(raw, plan, mime)
    assert [row["name"] for row in original["worksheets"]] == ["Sheet", "Summary", "Second"]
    old = b'name="Second"'
    new = (b'name="' + duplicate + b'"').ljust(len(old))
    changed = rewrite_workbook_part(raw, "xl/workbook.xml", old, new)
    with pytest.raises(ValueError, match="duplicate workbook sheet title"):
        capture(changed, name=plan["filename"], mime=mime, length=len(changed))
    assert (tmp_path / "capture/failure.json").is_file()
    assert not list((tmp_path / "capture").glob("*receipt.json"))
    assert assets.inspect_format(raw, plan, mime)[0] == original


@pytest.mark.parametrize("mismatch", ["order", "type"])
def test_reader_must_agree_with_declared_sheet_order_and_types(
    capture, tmp_path, monkeypatch, mismatch
):
    raw = workbook_bytes(None, chart="separate")
    first, chart, second = [SimpleNamespace(title=t) for t in ("Sheet", "Summary", "Second")]
    reader = SimpleNamespace(
        sheetnames=["Sheet", "Summary", "Second"],
        worksheets=[first, second],
        chartsheets=[chart],
        close=lambda: None,
    )
    if mismatch == "order":
        reader.sheetnames = ["Sheet", "Second", "Summary"]
    else:
        reader.worksheets, reader.chartsheets = [first, chart], [second]
    monkeypatch.setattr("openpyxl.load_workbook", lambda *a, **kw: reader)
    with pytest.raises(ValueError, match="differ from the declared index"):
        capture(raw, name="source.xlsx", mime="application/octet-stream", length=len(raw))
    assert not list((tmp_path / "capture").glob("*receipt.json"))


def test_only_exact_retained_primary_routes_are_admitted(monkeypatch):
    payload = b"""<article xmlns:xlink="http://www.w3.org/1999/xlink"><body><fig id="Fig4">
    <alternatives><graphic content-type="image" xlink:href="41467_2026_71764_Fig4_HTML.jpg">
    <?cloudpmc-path blobs/be48/13103366/3cf711379ff3/41467_2026_71764_Fig4_HTML.jpg?>
    <?original-width 1988?><?original-height 1189?>
    <?scaled-width 795?><?scaled-height 475?></graphic>
    </alternatives></fig></body></article>"""
    monkeypatch.setattr(assets, "ARTICLE_SHA", assets.sha(payload))
    plan = assets.asset_plan(payload, "Fig4")
    assert (
        plan["url"]
        == "https://cdn.ncbi.nlm.nih.gov/pmc/blobs/be48/13103366/3cf711379ff3/41467_2026_71764_Fig4_HTML.jpg"
    )
    assert plan["expected_dimensions"] == [1988, 1189]
    assert plan["expected_scaled_dimensions"] == [795, 475]
    with pytest.raises(ValueError, match="wrong retained"):
        assets.asset_plan(payload + b" ", "Fig4")
    mutated = payload.replace(b"blobs/be48/13103366", b"blobs/be48/99999999")
    monkeypatch.setattr(assets, "ARTICLE_SHA", assets.sha(mutated))
    with pytest.raises(ValueError, match="primary figure route"):
        assets.asset_plan(mutated, "Fig4")


@pytest.mark.parametrize(
    "url",
    [
        "http://cdn.ncbi.nlm.nih.gov/pmc/x.jpg",
        "https://example.com/x.jpg",
        "https://cdn.ncbi.nlm.nih.gov/pmc/x.jpg?token=secret",
        "https://person:password@cdn.ncbi.nlm.nih.gov/pmc/x.jpg",
    ],
)
def test_external_or_credential_bearing_redirects_refuse(url):
    with pytest.raises(ValueError, match="fixed anonymous"):
        assets.checked_url(url)


def test_actual_image_control_rejects_html_size_and_dimension_mismatches():
    stream = io.BytesIO()
    Image.new("RGB", (10, 12), "white").save(stream, format="JPEG")
    raw = stream.getvalue()
    plan = {"filename": "figure.jpg", "expected_bytes": len(raw), "expected_dimensions": [10, 12]}
    assert assets.inspect_format(raw, plan, "image/jpeg")[0]["dimensions"] == [10, 12]
    with pytest.raises(ValueError, match="text response"):
        assets.inspect_format(b"<html>challenge</html>", plan, "text/html")
    with pytest.raises(ValueError, match="byte count"):
        assets.inspect_format(raw[:-1], plan, "image/jpeg")
    with pytest.raises(ValueError, match="dimensions"):
        assets.inspect_format(raw, {**plan, "expected_dimensions": [11, 12]}, "image/jpeg")
    assert assets.inspect_format(raw, plan, "image/jpeg")[0]["format"] == "JPEG"


@pytest.mark.parametrize("padding", [b"", bytes(100)], ids=["truncated", "padded"])
def test_jpeg_must_decode_even_when_dimensions_match(padding):
    stream = io.BytesIO()
    Image.new("RGB", (795, 475), "white").save(stream, format="JPEG")
    raw = stream.getvalue()
    plan = {
        "filename": "figure.jpg",
        "expected_bytes": None,
        "expected_dimensions": [1988, 1189],
        "expected_scaled_dimensions": [795, 475],
    }
    assert assets.inspect_format(raw, plan, "image/jpeg")[0]["rendition"] == "scaled"
    damaged = raw[:-100] + padding
    assert damaged != raw
    with Image.open(io.BytesIO(damaged)) as image:
        assert image.size == (795, 475)
        with pytest.raises(OSError):
            image.load()
    with pytest.raises(OSError):
        assets.inspect_format(damaged, plan, "image/jpeg")
    assert assets.inspect_format(raw, plan, "image/jpeg")[0]["rendition"] == "scaled"


def test_only_explicit_original_or_scaled_dimensions_are_accepted():
    plan = {
        "filename": "figure.jpg",
        "expected_bytes": None,
        "expected_dimensions": [10, 12],
        "expected_scaled_dimensions": [5, 6],
    }
    for size, rendition in [((10, 12), "original"), ((5, 6), "scaled")]:
        stream = io.BytesIO()
        Image.new("RGB", size, "white").save(stream, format="JPEG")
        assert (
            assets.inspect_format(stream.getvalue(), plan, "image/jpeg")[0]["rendition"]
            == rendition
        )
    raw = stream.getvalue()
    with pytest.raises(ValueError, match="dimensions"):
        assets.inspect_format(raw, {**plan, "expected_scaled_dimensions": [7, 8]}, "image/jpeg")
    with pytest.raises(ValueError, match="dimensions"):
        assets.inspect_format(raw, {**plan, "expected_scaled_dimensions": None}, "image/jpeg")
    assert assets.inspect_format(raw, plan, "image/jpeg")[0]["rendition"] == "scaled"
