import pyarrow as pa
import pyarrow.parquet as pq

from careledger.data import load_lab_tests
from careledger.data.nidaankosha import lab_test_stats


def test_lab_tests_csv_loads_18_unique_keys():
    rows = load_lab_tests()
    assert len(rows) == 18
    assert len({a.key for a in rows}) == 18


def test_ranges_are_sane():
    for a in load_lab_tests():
        assert a.sample_low < a.sample_high, a.key
        assert a.decimals in (0, 1, 2), a.key
        assert a.unit, a.key
        assert (not a.loinc_verified) or a.loinc_name, a.key  # a verified code records its LOINC name
        assert a.plausible_low is None or a.plausible_low < a.sample_low, a.key
        assert a.display_name and a.aliases, a.key


def test_lab_test_stats_on_fixture(tmp_path):
    table = pa.table({
        "test_name": ["HBA1C", "HbA1c", "Glycated Hb", "GLUCOSE", "GLUCOSE", "GLUCOSE"],
        "value": ["5.0", "6.0", "7.0", "90", "110", "pending"],
        "unit": ["%", "%", "mmol/mol", "mg/dl", "mg/dl", "mg/dl"],
        "loinc": ["4548-4", "4548-4", "4548-4", "1558-6", "1558-6", "1558-6"],
    })
    path = tmp_path / "x.parquet"
    pq.write_table(table, path)
    stats = {s["loinc"]: s for s in lab_test_stats([path], top_n=10)}
    assert set(stats) == {"4548-4", "1558-6"}
    assert stats["4548-4"]["top_unit"] == "%" and stats["4548-4"]["rows"] == 3
    assert stats["4548-4"]["p50"] == 5.5  # only values in the top unit count
    assert stats["1558-6"]["p50"] == 100.0  # 'pending' ignored
    assert stats["4548-4"]["top_names"][0] in ("HBA1C", "HbA1c")


def test_lab_test_stats_group_with_no_units(tmp_path):
    table = pa.table({"test_name": ["COLOUR", "COLOUR"], "value": ["Pale", "Yellow"], "unit": [None, None],
                      "loinc": ["5778-6", "5778-6"]})
    pq.write_table(table, tmp_path / "y.parquet")
    (s,) = lab_test_stats([tmp_path / "y.parquet"])
    assert s["top_unit"] == "" and s["p50"] is None and s["rows"] == 2
