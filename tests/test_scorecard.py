"""Tests for the pure scoring engine (scorecard_logic.py)."""
import pytest
from scorecard_logic import INDICATORS, score_value, calculate, rating_for


def test_weights_sum_to_100():
    assert sum(i["weight"] for i in INDICATORS) == 100


def test_seventeen_indicators_with_unique_keys():
    keys = [i["key"] for i in INDICATORS]
    assert len(keys) == 17
    assert len(keys) == len(set(keys))


# ---- low direction: ECe bands [2,4,8,16] -------------------------------
@pytest.mark.parametrize("v,expected", [
    (0, 5), (2, 5), (2.01, 4), (4, 4), (4.01, 3),
    (8, 3), (8.01, 2), (16, 2), (16.01, 1), (100, 1),
])
def test_low_boundaries(v, expected):
    assert score_value("low", [2, 4, 8, 16], v) == expected


# ---- high direction: P bands [20,12,7,4] -------------------------------
@pytest.mark.parametrize("v,expected", [
    (25, 5), (20, 5), (19.99, 4), (12, 4), (11.99, 3),
    (7, 3), (6.99, 2), (4, 2), (3.99, 1), (0, 1),
])
def test_high_boundaries(v, expected):
    assert score_value("high", [20, 12, 7, 4], v) == expected


# ---- window direction: pH windows --------------------------------------
PH_BANDS = [(6.5, 7.5), (6.0, 8.0), (5.5, 8.5), (5.0, 9.0)]
@pytest.mark.parametrize("v,expected", [
    (7.0, 5), (6.5, 5), (7.5, 5),
    (6.0, 4), (8.0, 4), (6.49, 4), (7.51, 4),
    (5.5, 3), (8.5, 3),
    (5.0, 2), (9.0, 2),
    (4.99, 1), (9.01, 1),
])
def test_window_boundaries(v, expected):
    assert score_value("window", PH_BANDS, v) == expected


def test_none_is_not_measured():
    assert score_value("low", [2, 4, 8, 16], None) is None


# ---- measured zero is scored, NOT dropped ------------------------------
def test_measured_zero_is_scored():
    assert score_value("low", [3, 6, 9, 13], 0) == 5          # SAR 0 = excellent
    res = calculate({"sar": 0})
    sar = next(r for r in res["rows"] if r["key"] == "sar")
    assert sar["score"] == 5
    assert res["weight_measured"] == 8
    assert res["coverage"] == pytest.approx(0.08)
    assert res["overall"] == pytest.approx(100.0)


def test_blank_means_not_measured():
    res = calculate({})
    assert res["overall"] is None
    assert res["weight_measured"] == 0
    assert res["coverage"] == 0.0
    assert all(r["score"] is None for r in res["rows"])


# ---- coverage maths ----------------------------------------------------
def test_coverage_partial():
    res = calculate({"ece": 1.0, "om": 3.0})   # 13 + 13
    assert res["weight_measured"] == 26
    assert res["coverage"] == pytest.approx(0.26)


# ---- rating bands ------------------------------------------------------
@pytest.mark.parametrize("score,rating", [
    (100, "Healthy"), (80, "Healthy"), (79.9, "Moderate"),
    (60, "Moderate"), (59.9, "Marginal"), (40, "Marginal"),
    (39.9, "Poor"), (0, "Poor"),
])
def test_rating_bands(score, rating):
    assert rating_for(score) == rating


def test_rating_none():
    assert rating_for(None) is None


# ---- documented oracle from the brief (Section 9) ----------------------
def test_brief_oracle_snippet():
    vals = dict(ece=3.0, sar=4, esp=8, om=0.6, ph=8.1, n=12, p=5, k=60,
                cec=3, ca=1200, mg=80, s=7, fe=2.0, zn=0.5, mn=2, cu=0.3, b=0.4)
    r = calculate(vals)
    assert round(r["overall"], 1) == 59.4
    assert r["rating"] == "Marginal"
    assert r["coverage"] == pytest.approx(1.0)


def test_limiting_factors_flagged():
    res = calculate({"ece": 20})   # 20 > 16 -> score 1
    assert any(r["key"] == "ece" for r in res["limiting"])
