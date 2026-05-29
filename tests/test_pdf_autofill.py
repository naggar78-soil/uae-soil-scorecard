"""Tests for the best-effort PDF value/unit parser (pdf_autofill.py)."""
import pytest
from pdf_autofill import extract_values, _clean_number, _NUM_RE


# ---- number cleaning ---------------------------------------------------
@pytest.mark.parametrize("raw,expected", [
    ("1,250", 1250.0), ("12.5", 12.5), ("< 0.05", 0.05),
    ("<0.05", 0.05), ("-3", -3.0), ("not a number", None), (None, None),
])
def test_clean_number(raw, expected):
    assert _clean_number(raw) == expected


def test_num_re_rejects_glued_digits():
    # The '2' in 'K2O' must not be read as a value; the freestanding 120 should.
    m = _NUM_RE.search("K2O 120 mg/kg")
    assert m is not None
    assert _clean_number(m.group(1)) == 120.0


# ---- label matching & nearest-number-wins ------------------------------
def test_thousands_separator():
    values, *_ = extract_values("Available Potassium 1,250 mg/kg")
    assert values["k"] == 1250.0


def test_nearest_number_wins_over_legend_range():
    # A range quoted later on the line must not beat the value next to the label.
    values, *_ = extract_values("pH: 8.1 (acceptable range 6.5-9.0)")
    assert values["ph"] == 8.1


def test_organic_carbon_does_not_match_organic_matter():
    values, *_ = extract_values("Organic Carbon 1.2 %")
    assert "om" not in values


def test_total_nitrogen_does_not_match_mineral_n():
    values, *_ = extract_values("Total Nitrogen 0.12 %")
    assert "n" not in values


# ---- unit detection / conversion ---------------------------------------
def test_ece_microsiemens_converted_with_warning():
    values, found, units, warnings = extract_values("ECe 2350 uS/cm")
    assert values["ece"] == pytest.approx(2.35)
    assert warnings  # a conversion note was raised


def test_ece_dsm_left_unchanged():
    values, *_ = extract_values("ECe 6.0 dS/m")
    assert values["ece"] == pytest.approx(6.0)


def test_ece_no_unit_large_number_assumed_microsiemens():
    values, found, units, warnings = extract_values("ECe 2350")
    assert values["ece"] == pytest.approx(2.35)
    assert warnings


def test_organic_matter_gkg_converted():
    values, *_ = extract_values("Organic Matter 6 g/kg")
    assert values["om"] == pytest.approx(0.6)


def test_meq_warns_for_calcium_but_not_for_cec():
    _, _, _, w_ca = extract_values("Exchangeable Calcium 12 meq/100g")
    assert any("Calcium" in w for w in w_ca)
    _, _, _, w_cec = extract_values("Cation Exchange Capacity 12 meq/100g")
    assert w_cec == []


# ---- the brief's synthetic-text snippet (Section 9) --------------------
def test_brief_pdf_snippet():
    text = ("pH 8.12\nECe 2350 uS/cm\n"
            "Available Phosphorus 6.5 ppm\nSoluble Boron 0.45 ppm")
    values, found, units, warnings = extract_values(text)
    assert values["ph"] == pytest.approx(8.12)
    assert values["ece"] == pytest.approx(2.35)   # uS/cm -> dS/m
    assert values["p"] == pytest.approx(6.5)      # ppm == mg/kg, no conversion
    assert values["b"] == pytest.approx(0.45)
    assert len(warnings) == 1                     # only the ECe conversion note
