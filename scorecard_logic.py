"""
UAE Soil Health Scorecard - core scoring logic.
Cranfield-Silal Soil & Water Project, Deliverable D2.

This module is pure Python (no Streamlit) so it can be unit-tested and reused.
Thresholds and weights mirror the methodology document and the Excel workbook.
"""

# Each indicator:
#   key        - short id used in the app / session state
#   category   - grouping
#   name       - display name
#   unit       - unit of measure
#   direction  - 'low'  (lower is better)
#                'high' (higher is better)
#                'window' (an optimum window; both deficiency and excess score lower)
#   bands      - for low/high: [t5, t4, t3, t2] breakpoints
#                for window:   [(lo5,hi5),(lo4,hi4),(lo3,hi3),(lo2,hi2)]
#   weight     - contribution to the 100% total
#   aliases    - label variants used to find the value in a PDF lab report
#   convert    - optional key for a unit conversion (e.g. 'ece_us')

INDICATORS = [
    dict(key="ece", category="Salinity & Sodicity", name="ECe (salinity)", unit="dS/m",
         direction="low", bands=[2, 4, 8, 16], weight=13,
         aliases=["ECe", "EC (saturated", "Electrical Conductivity", "ECe (1:1)", "EC"],
         convert="ece"),
    dict(key="sar", category="Salinity & Sodicity", name="SAR", unit="-",
         direction="low", bands=[3, 6, 9, 13], weight=8,
         aliases=["SAR", "Sodium Adsorption Ratio"]),
    dict(key="esp", category="Salinity & Sodicity", name="ESP", unit="%",
         direction="low", bands=[5, 10, 15, 20], weight=7,
         aliases=["ESP", "Exchangeable Sodium Percentage"]),
    dict(key="om", category="Organic Matter", name="Organic Matter", unit="%",
         direction="high", bands=[2.0, 1.0, 0.5, 0.25], weight=13,
         # NB: "Organic Carbon" is intentionally NOT an alias — OM ≈ OC × 1.724,
         # so matching OC directly would understate organic matter.
         aliases=["Organic Matter", "O.M"]),
    dict(key="ph", category="Reaction (pH)", name="pH", unit="-",
         direction="window", bands=[(6.5, 7.5), (6.0, 8.0), (5.5, 8.5), (5.0, 9.0)], weight=7,
         aliases=["pH"]),
    dict(key="n", category="Macronutrients", name="Available Nitrogen (mineral N)", unit="mg/kg",
         direction="high", bands=[40, 25, 15, 8], weight=9,
         # NB: "Total Nitrogen" is intentionally NOT an alias — it is usually
         # reported in % and is not the same as mineral (NO3-N + NH4-N) in mg/kg.
         aliases=["Available Nitrogen", "Mineral Nitrogen", "Nitrate Nitrogen", "Nitrate"]),
    dict(key="p", category="Macronutrients", name="Available Phosphorus", unit="mg/kg",
         direction="high", bands=[20, 12, 7, 4], weight=9,
         aliases=["Available Phosphorus", "Olsen P", "Phosphorus", "Phosphorous"]),
    dict(key="k", category="Macronutrients", name="Available Potassium", unit="mg/kg",
         direction="high", bands=[175, 120, 80, 50], weight=8,
         aliases=["Available Potassium", "Exchangeable Potassium", "Potassium"]),
    dict(key="cec", category="Cation Exchange", name="CEC", unit="cmolc/kg",
         direction="high", bands=[15, 10, 5, 2], weight=4,
         aliases=["Cation Exchange Capacity", "CEC"]),
    dict(key="ca", category="Secondary Nutrients", name="Exchangeable Calcium", unit="mg/kg",
         direction="high", bands=[2000, 1500, 1000, 500], weight=2,
         aliases=["Exchangeable Calcium", "Available Calcium"]),
    dict(key="mg", category="Secondary Nutrients", name="Exchangeable Magnesium", unit="mg/kg",
         direction="high", bands=[180, 120, 60, 30], weight=3,
         aliases=["Exchangeable Magnesium", "Available Magnesium"]),
    dict(key="s", category="Secondary Nutrients", name="Available Sulfur", unit="mg/kg",
         direction="high", bands=[15, 10, 6, 3], weight=3,
         aliases=["Available Sulfur", "Available Sulphur", "Sulfate", "Sulphate", "Sulfur", "Sulphur"]),
    dict(key="fe", category="Micronutrients", name="Iron (Fe)", unit="mg/kg",
         direction="high", bands=[4.5, 2.5, 1.5, 0.5], weight=3,
         aliases=["Available Iron", "Iron", "Fe"]),
    dict(key="zn", category="Micronutrients", name="Zinc (Zn)", unit="mg/kg",
         direction="high", bands=[1.5, 1.0, 0.6, 0.3], weight=4,
         aliases=["Available Zinc", "Zinc", "Zn"]),
    dict(key="mn", category="Micronutrients", name="Manganese (Mn)", unit="mg/kg",
         direction="high", bands=[5.0, 3.0, 1.0, 0.5], weight=2,
         aliases=["Available Manganese", "Manganese", "Mn"]),
    dict(key="cu", category="Micronutrients", name="Copper (Cu)", unit="mg/kg",
         direction="high", bands=[1.0, 0.5, 0.2, 0.1], weight=2,
         aliases=["Available Copper", "Copper", "Cu"]),
    dict(key="b", category="Micronutrients", name="Boron (B)", unit="mg/kg",
         direction="window", bands=[(0.5, 2.0), (0.3, 4.0), (0.2, 5.0), (0.1, 8.0)], weight=3,
         aliases=["Soluble Boron", "Available Boron", "Boron", "B"]),
]

# sanity: weights total 100
assert sum(i["weight"] for i in INDICATORS) == 100, sum(i["weight"] for i in INDICATORS)

INTERP = {5: "Optimum", 4: "Adequate", 3: "Marginal", 2: "Deficient/Excess", 1: "Critical"}


def score_value(direction, bands, value):
    """Return an integer score 1-5 for a value, or None if value is None."""
    if value is None:
        return None
    v = float(value)
    if direction == "low":
        t5, t4, t3, t2 = bands
        if v <= t5: return 5
        if v <= t4: return 4
        if v <= t3: return 3
        if v <= t2: return 2
        return 1
    if direction == "high":
        t5, t4, t3, t2 = bands
        if v >= t5: return 5
        if v >= t4: return 4
        if v >= t3: return 3
        if v >= t2: return 2
        return 1
    # window
    for s, (lo, hi) in zip((5, 4, 3, 2), bands):
        if lo <= v <= hi:
            return s
    return 1


def calculate(values):
    """
    values: dict mapping indicator key -> measured value (float) or None.
    Returns a result dict with per-indicator scores and the overall summary.
    """
    rows = []
    points = 0.0
    weight_measured = 0.0
    for ind in INDICATORS:
        v = values.get(ind["key"])
        sc = score_value(ind["direction"], ind["bands"], v)
        pts = None
        if sc is not None:
            pts = sc / 5 * ind["weight"]
            points += pts
            weight_measured += ind["weight"]
        rows.append(dict(
            key=ind["key"], category=ind["category"], name=ind["name"], unit=ind["unit"],
            value=v, score=sc, weight=ind["weight"], points=pts,
            interpretation=(INTERP[sc] if sc is not None else "Not measured"),
        ))

    overall = (points / weight_measured * 100) if weight_measured else None
    coverage = weight_measured / 100.0
    rating = rating_for(overall)
    limiting = [r for r in rows if r["score"] is not None and r["score"] <= 2]
    return dict(rows=rows, overall=overall, coverage=coverage, rating=rating,
                points=points, weight_measured=weight_measured, limiting=limiting)


def rating_for(score):
    if score is None:
        return None
    if score >= 80: return "Healthy"
    if score >= 60: return "Moderate"
    if score >= 40: return "Marginal"
    return "Poor"


RATING_COLOR = {"Healthy": "#1a9850", "Moderate": "#f9a825",
                "Marginal": "#fb8c00", "Poor": "#d32f2f", None: "#888888"}
