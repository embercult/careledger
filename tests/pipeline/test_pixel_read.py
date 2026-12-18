"""The third read (decision 062): the page's own pixels under a value, read by OCR, must say the same value."""
import ast
from pathlib import Path

from sqlalchemy import text

from careledger.pipeline.extract import handle_extract
from tests.llm.fakes import FakeSdk, response
from tests.pipeline.conftest import claim_step
from tests.pipeline.test_extract import _factory, _prepare, _report_values, answer_from_truth


def test_pixels_agree_on_a_clean_text_page(db, settings, report18):
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    sdk = FakeSdk(response(answer_from_truth(db, doc, truth, 1)), response(answer_from_truth(db, doc, truth, 2)))
    handle_extract(db, claim_step(db, "extract"), data_dir=settings.data_dir, client_factory=_factory(sdk))
    gates = [f.gates["pixels_agree"] for f in _report_values(db)]
    assert all(g["result"] == "pass" for g in gates), [g for g in gates if g["result"] != "pass"]


def test_corrupted_text_layer_caught_by_pixels(db, settings, report18):
    """The step-4 escape: the text layer says 5.7 where the page shows 5.6, and both reads use the text layer."""
    pdf, truth = report18
    doc = _prepare(db, settings, pdf)
    row = truth["rows"][0]
    wrong = str(round(float(row["value_text"]) + 0.1, 1)) if "." in row["value_text"] else str(int(row["value_text"]) + 1)
    with db.begin() as c:  # corrupt the stored text layer, as the fault injection does
        c.execute(text("UPDATE words SET text = :w WHERE id = (SELECT w.id FROM words w JOIN pages p ON p.id = w.page_id "
                       "WHERE p.document_id = :d AND p.page_no = 1 AND w.text = :v ORDER BY w.y0 LIMIT 1)"),
                  {"w": wrong, "d": doc, "v": row["value_text"]})
    a1 = answer_from_truth(db, doc, {**truth, "rows": [{**row, "value_text": wrong}] + truth["rows"][1:]}, 1)
    sdk = FakeSdk(response(a1), response(answer_from_truth(db, doc, truth, 2)))
    handle_extract(db, claim_step(db, "extract"), data_dir=settings.data_dir, client_factory=_factory(sdk))
    first = _report_values(db)[0]
    assert first.value_raw == wrong and first.gates["grounded"]["result"] == "pass"
    assert first.gates["pixels_agree"]["result"] == "fail" and row["value_text"] in first.gates["pixels_agree"]["detail"]


def test_pixel_read_never_imports_model_read():
    tree = ast.parse(Path("careledger/pixel_read.py").read_text(encoding="utf-8"))
    names = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module} | \
        {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any("model_read" in m or "llm" in m or "table_read" in m for m in names), names


def test_route_requires_pixels_agree():
    from careledger.route import GATES

    assert "pixels_agree" in GATES
