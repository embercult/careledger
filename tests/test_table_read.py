import random
from pathlib import Path

import pytest

from careledger.data import load_lab_tests
from careledger.generator import PATIENTS, ground_truth, make_report, render_pdf
from careledger.pipeline.words import text_layer_words
from careledger.table_read import TableRow, agree, parse_table
from careledger.words import Word

SECRET = b"k" * 32


@pytest.fixture(scope="module")
def reports(tmp_path_factory):
    out, rng, lab_tests = [], random.Random(77), load_lab_tests()
    for i, layout in enumerate(["basic", "dense", "basic", "dense", "basic", "dense"]):
        spec = make_report(rng, lab_tests, layout, PATIENTS[i % 2], n_rows=rng.randint(6, 18))
        pdf = render_pdf(spec, tmp_path_factory.mktemp("rb") / f"{i}.pdf", SECRET).read_bytes()
        out.append((pdf, ground_truth(spec)))
    return out


def _page_rows(pdf, page_no):
    return parse_table(text_layer_words(pdf, page_no), page_width=1655)


def test_parses_generated_basic_and_dense(reports):
    for pdf, truth in reports:
        pages = sorted({r["page_no"] for r in truth["rows"]})
        parsed = [row for p in pages for row in _page_rows(pdf, p)]
        got = [(r.label, r.value, r.unit, r.range, r.flag) for r in parsed]
        want = [(r["label"], r["value_text"], r["unit"], r["range_text"], r["flag"]) for r in truth["rows"]]
        assert got == want, truth["report_id"]


def test_flag_split_from_value():
    words = _table_words([("Haemoglobin", ["10.8", "L"], "g/dL", ["12.0", "-", "16.0"])])
    (row,) = parse_table(words, page_width=1655)
    assert (row.value, row.flag, row.range) == ("10.8", "L", "12.0 - 16.0")


def test_section_rows_ignored():
    words = _table_words([("HAEMATOLOGY", [], "", []), ("Urea", ["32"], "mg/dL", ["15", "-", "40"])])
    assert [r.label for r in parse_table(words, page_width=1655)] == ["Urea"]


def test_table_read_rows_from_geometry_only(reports):
    pdf, _ = reports[0]
    words = text_layer_words(pdf, 1)
    shuffled = random.Random(3).sample(words, len(words))
    renamed = [Word(f"x{i}", w.text, w.x0, w.y0, w.x1, w.y1) for i, w in enumerate(shuffled)]
    strip = lambda rows: [(r.label, r.value, r.unit, r.range, r.flag) for r in rows]  # noqa: E731
    assert strip(parse_table(renamed, page_width=1655)) == strip(parse_table(words, page_width=1655))


def test_table_read_never_imports_grounding_or_model_read():
    import ast

    tree = ast.parse(Path("careledger/table_read.py").read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | \
        {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any(m and ("grounding" in m or "model_read" in m or "llm" in m) for m in imported), imported


def test_no_header_means_no_rows():
    words = [Word("w0", "Urea", 200, 500, 300, 530), Word("w1", "32", 900, 500, 930, 530)]
    assert parse_table(words, page_width=1655) == []


def test_agree_reports_difference():
    rows = [TableRow("Blood Urea", "32", "mg/dL", "15 - 40", "", ["w1"])]
    assert agree({"label_text": "Blood Urea", "value_raw": "32", "unit_text": "mg/dL"}, rows) == (True, "")
    ok, detail = agree({"label_text": "Blood Urea", "value_raw": "33", "unit_text": "mg/dL"}, rows)
    assert not ok and "value" in detail
    ok, detail = agree({"label_text": "Creatinine", "value_raw": "32", "unit_text": "mg/dL"}, rows)
    assert not ok and "no row" in detail
    assert agree({"label_text": "Platelet count", "value_raw": "1,50,000", "unit_text": "/cumm"},
                 [TableRow("Platelet count", "150000", "/cumm", "", "", [])])[0]


def _table_words(rows):
    """Header + rows laid out like the generator's basic layout (columns at 200, 900, 1100, 1350)."""
    words, n = [], 0

    def add(text, x, y):
        nonlocal n
        words.append(Word(f"w{n}", text, x, y, x + 12 * len(text), y + 30))
        n += 1

    for x, t in ((200, "Test"), (900, "Result"), (1100, "Unit"), (1350, "Biological"), (1480, "Ref."), (1560, "Interval")):
        add(t, x, 400)
    for i, (label, value, unit, rng_) in enumerate(rows):
        y = 450 + 45 * i
        for j, part in enumerate(label.split()):
            add(part, 200 + 140 * j, y)
        for j, part in enumerate(value):
            add(part, 900 + 70 * j, y)
        if unit:
            add(unit, 1100, y)
        for j, part in enumerate(rng_):
            add(part, 1350 + 70 * j, y)
    return words


def test_agree_checks_range_and_flag():
    rows = [TableRow("Haemoglobin", "11.0", "g/dL", "12.0 - 16.0", "L", [])]
    base = {"label_text": "Haemoglobin", "value_raw": "11.0", "unit_text": "g/dL"}
    assert agree({**base, "range_raw": "12.0 - 16.0", "flag_raw": "L"}, rows)[0]
    ok, detail = agree({**base, "range_raw": "0 - 100000", "flag_raw": "L"}, rows)
    assert not ok and "range" in detail
    ok, detail = agree({**base, "range_raw": "12.0 - 16.0", "flag_raw": ""}, rows)
    assert not ok and "flag" in detail
    assert agree({**base, "range_raw": "12.0-16.0", "flag_raw": "l"}, rows)[0]  # spacing and case only
