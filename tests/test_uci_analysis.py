import pandas as pd
import pytest

from src import uci_analysis as ua


def raw_frame(rows):
    """rows: (cement, slag, flyash, water, sp, coarse, fine, age, strength)"""
    return pd.DataFrame(rows, columns=ua.COLUMNS)


BASE = (300, 0, 0, 180, 0, 1000, 800)


@pytest.mark.parametrize("slag, flyash, expected", [
    (0, 0, "OPC_only"),
    (0, 50, "OPC+flyash"),
    (50, 0, "OPC+slag"),
    (50, 50, "OPC+slag+flyash"),
])
def test_mix_type(slag, flyash, expected):
    out, _ = ua.clean(raw_frame([(300, slag, flyash, 180, 0, 1000, 800, 7, 20.0)]))
    assert out["mix_type"].tolist() == [expected]


def test_derived_columns():
    out, _ = ua.clean(raw_frame([(300, 60, 40, 180, 0, 1000, 800, 7, 20.0)]))
    row = out.iloc[0]
    assert row["binder_kg_m3"] == 400
    assert row["wb_ratio"] == pytest.approx(0.45)
    assert row["scm_pct"] == pytest.approx(25.0)


def test_exact_duplicates_dropped_then_same_mix_age_averaged():
    rows = [BASE + (28, 30.0), BASE + (28, 30.0), BASE + (28, 34.0), BASE + (7, 20.0)]
    out, log = ua.clean(raw_frame(rows))
    assert log["exact_duplicates_removed"] == 1
    assert out["age_days"].tolist() == [7, 28]
    assert out["strength_mpa"].tolist() == [20.0, 32.0]
    assert out["n_tests"].tolist() == [1, 2]
    assert out["mix_id"].nunique() == 1


def test_out_of_range_rows_are_flagged_not_dropped():
    out, log = ua.clean(raw_frame([BASE + (7, 90.0), BASE + (28, 30.0)]))
    assert len(out) == 2
    assert log["rows_flagged_out_of_range"] == 1
    assert out["out_of_range"].tolist() == [True, False]


def test_ratios_only_for_mixes_with_both_ages():
    rows = [BASE + (7, 20.0), BASE + (28, 40.0), (400, 0, 0, 180, 0, 1000, 800, 28, 50.0)]
    out, _ = ua.clean(raw_frame(rows))
    ratios = ua.pair_ratios(out)
    assert ratios["ratio_7_28"].tolist() == [0.5]


@pytest.mark.parametrize("n_opc, expected_basis", [(9, "all mixes"), (10, "OPC_only")])
def test_r7_falls_back_to_all_mixes_when_too_few_opc(n_opc, expected_basis):
    ratios = pd.DataFrame({
        "mix_type": ["OPC_only"] * n_opc + ["OPC+slag"] * 10,
        "ratio_7_28": [0.7] * n_opc + [0.4] * 10,
    })
    chosen = ua.choose_r7(ratios)
    assert chosen["basis"] == expected_basis
    assert chosen["n"] == (n_opc if expected_basis == "OPC_only" else n_opc + 10)
