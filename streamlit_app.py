"""
UAE Soil Health Scorecard - Streamlit calculator.
Cranfield-Silal Soil & Water Project, Deliverable D2.

Run locally:   streamlit run streamlit_app.py
Deploy:        push this folder to GitHub and connect it on share.streamlit.io

This file is UI only. All scoring lives in scorecard_logic.py and all PDF
parsing in pdf_autofill.py, so the engine stays import-light and unit-testable.
"""
import pandas as pd
import streamlit as st

from scorecard_logic import INDICATORS, calculate, RATING_COLOR
from pdf_autofill import extract_text, extract_values

st.set_page_config(page_title="UAE Soil Health Scorecard", page_icon="🌱", layout="wide")

# ---------------- styling ----------------
st.markdown(
    """
    <style>
      .main-title { font-size: 34px; font-weight: 800; color: #006400; margin-bottom: 0; }
      .subtitle  { font-size: 15px; color: #555; font-style: italic; margin-top: 0; }
      .cat-head  { font-size: 18px; font-weight: 700; color: #1F6E43;
                   border-bottom: 2px solid #D9EAD3; padding-bottom: 4px; margin-top: 8px; }
      .rating-badge { display:inline-block; padding:6px 18px; border-radius:20px;
                      color:#fff; font-weight:700; font-size:18px; }
      .score-card { border-radius:14px; padding:18px 22px; color:#fff;
                    box-shadow:0 2px 8px rgba(0,0,0,0.12); }
      .score-big  { font-size:46px; font-weight:800; line-height:1.0; }
      .score-sub  { font-size:14px; opacity:0.92; }
    </style>
    """,
    unsafe_allow_html=True,
)

# Per-indicator help (units + extraction method) shown as field tooltips.
HELP = {
    "ece": "Saturated-paste extract. dS/m (µS/cm ÷ 1000). Lower is better.",
    "sar": "Sodium Adsorption Ratio (saturated paste). ≥13 is sodic. Lower is better.",
    "esp": "Exchangeable Sodium Percentage. ≥15 % is sodic. Lower is better.",
    "om": "Organic matter, % (g/kg ÷ 10). Higher is better; UAE soils are typically <1 %.",
    "ph": "Saturated-paste / 1:1 water. Optimum window 6.5–7.5.",
    "n": "Mineral N (NO3-N + NH4-N), mg/kg. NOT Total N (%). Higher is better.",
    "p": "Olsen (bicarbonate) P for calcareous soils, mg/kg (= ppm). Higher is better.",
    "k": "Ammonium-acetate exchangeable K, mg/kg. Coarse soils need higher targets.",
    "cec": "Cation exchange capacity, cmolc/kg (= meq/100 g). Higher is better.",
    "ca": "Exchangeable Ca, mg/kg (NOT meq/100 g). Higher is better.",
    "mg": "Exchangeable Mg, mg/kg (NOT meq/100 g). Higher is better.",
    "s": "Available S (SO4-S), mg/kg. Higher is better.",
    "fe": "DTPA-extractable Fe, mg/kg. Deficiency common at high pH.",
    "zn": "DTPA-extractable Zn, mg/kg. Deficiency common at high pH.",
    "mn": "DTPA-extractable Mn, mg/kg.",
    "cu": "DTPA-extractable Cu, mg/kg.",
    "b": "Hot-water extractable B, mg/kg. Optimum window 0.5–2.0; >4–5 is toxic.",
}

# Plain-language guidance for limiting factors (score <= 2).
ADVICE = {
    "ece": "Salinity is high — increase the leaching fraction, improve drainage, and use lower-salinity irrigation water.",
    "sar": "Sodicity (SAR) is elevated — apply gypsum and improve drainage to displace sodium.",
    "esp": "Sodicity (ESP) is elevated — apply gypsum and leach to bring exchangeable sodium down.",
    "om": "Organic matter is low — add compost/manure, retain crop residues, and consider cover crops.",
    "ph": "pH is outside the optimal range — for high (alkaline) pH, elemental sulfur or acidifying fertilisers can improve micronutrient availability.",
    "n": "Available nitrogen is low — split N applications to limit leaching in sandy soils.",
    "p": "Phosphorus is low — band P near the root zone; high pH fixes P, so placement matters.",
    "k": "Potassium is low — apply K; coarse-textured soils need higher K targets.",
    "cec": "Cation exchange capacity is low — build organic matter to improve nutrient and water retention.",
    "ca": "Exchangeable calcium is low — gypsum or lime (pH-dependent) can raise Ca.",
    "mg": "Magnesium is low — apply a Mg source (e.g. kieserite or dolomitic material if pH allows).",
    "s": "Sulfur is low — apply a sulfate or elemental-S source.",
    "fe": "Iron is low — common at high pH; use chelated Fe (Fe-EDDHA) or foliar Fe.",
    "zn": "Zinc is low — common at high pH; apply Zn fertiliser or foliar Zn.",
    "mn": "Manganese is low — foliar Mn is usually most effective on calcareous soils.",
    "cu": "Copper is low — apply a Cu source or foliar Cu.",
}


def _fmt(x):
    """Tidy number formatting for the bands reference (2.0 -> '2', 0.50 -> '0.5')."""
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return f"{x:g}"


def _bands_row(ind):
    """Build the five score-band cells for one indicator from its thresholds."""
    d, b = ind["direction"], ind["bands"]
    if d == "low":
        t5, t4, t3, t2 = (_fmt(x) for x in b)
        return [f"≤{t5}", f">{t5}–{t4}", f">{t4}–{t3}", f">{t3}–{t2}", f">{t2}"]
    if d == "high":
        t5, t4, t3, t2 = (_fmt(x) for x in b)
        return [f"≥{t5}", f"{t4}–{t5}", f"{t3}–{t4}", f"{t2}–{t3}", f"<{t2}"]
    (lo5, hi5), (lo4, hi4), (lo3, hi3), (lo2, hi2) = b
    f = _fmt
    return [
        f"{f(lo5)}–{f(hi5)}",
        f"{f(lo4)}–{f(lo5)} / {f(hi5)}–{f(hi4)}",
        f"{f(lo3)}–{f(lo4)} / {f(hi4)}–{f(hi3)}",
        f"{f(lo2)}–{f(lo3)} / {f(hi3)}–{f(hi2)}",
        f"<{f(lo2)} / >{f(hi2)}",
    ]


def _advice_for(row):
    key = row["key"]
    if key == "b":
        # Boron is a two-sided window: distinguish deficiency from toxicity.
        v = row["value"]
        if v is not None and v > 2.0:
            return "Boron is high — risk of toxicity; leach with good-quality water and avoid B-containing inputs."
        return "Boron is low — apply a small, carefully calibrated B dose (the deficient-to-toxic range is narrow)."
    return ADVICE.get(key, f"{row['name']} is limiting — review against agronomic targets.")


# ---------------- header ----------------
st.markdown('<p class="main-title">🌱 UAE Soil Health Scorecard</p>', unsafe_allow_html=True)
st.markdown(
    '<p class="subtitle">Cranfield–Silal Soil &amp; Water Project · Deliverable D2 · '
    'thresholds adapted for arid, sandy, calcareous UAE soils</p>',
    unsafe_allow_html=True,
)

# ---------------- sidebar: PDF auto-fill ----------------
with st.sidebar:
    st.header("📄 Auto-fill from lab report")
    st.caption("Upload a soil lab PDF (e.g. an Innovation Oasis report). "
               "Extracted values are pre-filled below for you to review and correct.")
    pdf = st.file_uploader("Upload PDF", type="pdf")
    if pdf is not None:
        sig = (pdf.name, getattr(pdf, "size", None))
        if st.session_state.get("_pdf_sig") != sig:
            with st.spinner("Reading report…"):
                text = extract_text(pdf)
                values, found, units, warnings = extract_values(text)
            st.session_state["_pdf_sig"] = sig
            st.session_state["_extract"] = dict(values=values, found=found, units=units,
                                                warnings=warnings, had_text=bool(text.strip()))
            # Seed the form widgets via their keys (the reliable way to pre-fill).
            for k, v in values.items():
                st.session_state[f"in_{k}"] = float(v)
            st.rerun()

        info = st.session_state.get("_extract", {})
        vals = info.get("values", {})
        if vals:
            st.success(f"Found {len(vals)} value(s). Review them in the form before scoring.")
            with st.expander("What was extracted"):
                for ind in INDICATORS:
                    k = ind["key"]
                    if k in vals:
                        u = info.get("units", {}).get(k) or ind["unit"]
                        st.write(f"**{ind['name']}** → {vals[k]} {u} "
                                 f"_(matched “{info['found'][k]}”)_")
            for w in info.get("warnings", []):
                st.warning("⚠️ " + w)
        elif not info.get("had_text", True):
            st.warning("No text could be read from this PDF (it may be a scanned image). "
                       "Enter the values manually below.")
        else:
            st.error("No recognisable values found. Enter them manually below.")

    if st.button("Clear all values", use_container_width=True):
        for ind in INDICATORS:
            st.session_state.pop(f"in_{ind['key']}", None)
        st.session_state.pop("_pdf_sig", None)
        st.session_state.pop("_extract", None)
        st.rerun()

    st.divider()
    st.caption("⚠️ Always check auto-filled numbers **and units** against the original report "
               "before relying on the score.")
    st.caption("🔒 Values stay in this browser session and are not sent to any external service. "
               "For the project's UAE data-residency requirements, run locally or on a "
               "private/controlled deployment rather than a public host.")

# ---------------- input form ----------------
st.subheader("1 · Enter measured values")
st.caption("Leave a field **blank** if it was not measured — it is excluded from the score and "
           "lowers the data-coverage figure. A measured value of **0 is scored normally** "
           "(e.g. SAR 0 is excellent). Hover the ⓘ on each field for the unit and method.")

categories = []
for ind in INDICATORS:
    if ind["category"] not in categories:
        categories.append(ind["category"])

with st.form("scorecard"):
    for cat in categories:
        st.markdown(f'<p class="cat-head">{cat}</p>', unsafe_allow_html=True)
        inds = [i for i in INDICATORS if i["category"] == cat]
        cols = st.columns(min(4, len(inds)))
        for j, ind in enumerate(inds):
            with cols[j % len(cols)]:
                key = f"in_{ind['key']}"
                kwargs = dict(min_value=0.0, step=0.1, format="%.4g", key=key,
                              help=HELP.get(ind["key"], f"Unit: {ind['unit']}"),
                              placeholder="not measured")
                # value=None only on first creation; afterwards session_state[key] rules.
                if key not in st.session_state:
                    kwargs["value"] = None
                st.number_input(f"{ind['name']} ({ind['unit']})", **kwargs)
    submitted = st.form_submit_button("Calculate soil health score", type="primary",
                                      use_container_width=True)

# scoring-band reference (always available, just below the form)
with st.expander("ℹ️  How each value is scored (1–5 bands)"):
    st.caption("Green band (score 5) is optimum; red band (score 1) is severely limiting. "
               "Thresholds follow the D2 methodology for arid, sandy, calcareous UAE soils.")
    ref = pd.DataFrame(
        [[ind["name"], ind["unit"], *(_bands_row(ind)), ind["weight"]] for ind in INDICATORS],
        columns=["Indicator", "Unit", "Score 5", "Score 4", "Score 3", "Score 2", "Score 1", "Weight %"],
    )
    st.dataframe(ref, use_container_width=True, hide_index=True)

# ---------------- results ----------------
if submitted:
    # None = not measured; a typed 0 is a measured value (matches the Excel oracle).
    entered = {ind["key"]: st.session_state.get(f"in_{ind['key']}") for ind in INDICATORS}
    res = calculate(entered)

    st.subheader("2 · Result")
    if res["overall"] is None:
        st.warning("No indicators were entered. Add at least one value to calculate a score.")
    else:
        color = RATING_COLOR[res["rating"]]
        n_meas = sum(1 for r in res["rows"] if r["score"] is not None)
        c1, c2, c3 = st.columns([1.3, 1, 1])
        with c1:
            st.markdown(
                f'<div class="score-card" style="background:{color}">'
                f'<div class="score-sub">Overall soil health score</div>'
                f'<div class="score-big">{res["overall"]:.1f}<span style="font-size:22px">/100</span></div>'
                f'<div class="score-sub">Rating: <b>{res["rating"]}</b></div>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with c2:
            st.metric("Data coverage", f"{res['coverage']*100:.0f}%")
            if res["coverage"] < 0.8:
                st.caption("⚠️ Below 80% — score is less reliable.")
        with c3:
            st.metric("Indicators measured", f"{n_meas} / {len(res['rows'])}")

        # unit warnings carried over from PDF extraction
        for w in st.session_state.get("_extract", {}).get("warnings", []):
            st.warning("⚠️ Unit check — " + w)

        # gauge (plotly), with a progress-bar fallback if plotly is unavailable
        try:
            import plotly.graph_objects as go
            fig = go.Figure(go.Indicator(
                mode="gauge+number", value=res["overall"],
                number={"suffix": " / 100"},
                gauge={
                    "axis": {"range": [0, 100]},
                    "bar": {"color": color},
                    "steps": [
                        {"range": [0, 40], "color": "#f8d7da"},
                        {"range": [40, 60], "color": "#ffe0b2"},
                        {"range": [60, 80], "color": "#fff3cd"},
                        {"range": [80, 100], "color": "#d4edda"},
                    ],
                },
            ))
            fig.update_layout(height=260, margin=dict(t=10, b=10, l=20, r=20))
            st.plotly_chart(fig, use_container_width=True)
        except Exception:
            st.progress(min(res["overall"] / 100, 1.0))

        # limiting factors with plain-language guidance
        if res["limiting"]:
            st.markdown("#### Main limiting factors & what to do")
            for r in res["limiting"]:
                st.markdown(
                    f"- **{r['name']}** = {r['value']} {r['unit']} → _{r['interpretation']}_  \n"
                    f"  {_advice_for(r)}"
                )
        else:
            st.success("No indicator is in the critical/deficient range (all measured scores ≥ 3).")

        # full breakdown table
        st.subheader("3 · Indicator breakdown")
        df = pd.DataFrame([
            {
                "Category": r["category"], "Indicator": r["name"], "Unit": r["unit"],
                "Value": r["value"], "Score (1-5)": r["score"],
                "Weight %": r["weight"],
                "Weighted points": (round(r["points"], 1) if r["points"] is not None else None),
                "Interpretation": r["interpretation"],
            }
            for r in res["rows"]
        ])

        def color_score(row):
            s = row["Score (1-5)"]
            bg = ""
            if s == 5: bg = "background-color:#d4edda"
            elif s == 4: bg = "background-color:#e8f5e9"
            elif s == 3: bg = "background-color:#fff3cd"
            elif s == 2: bg = "background-color:#ffe0b2"
            elif s == 1: bg = "background-color:#f8d7da"
            return [bg] * len(row)

        st.dataframe(df.style.apply(color_score, axis=1), use_container_width=True, hide_index=True)

        # download
        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Download results (CSV)", data=csv,
                           file_name="uae_soil_health_score.csv", mime="text/csv")

st.divider()
st.caption("Scoring follows the D2 methodology document. Thresholds are a defensible starting point "
           "adapted from international standards (USDA Handbook 60, Olsen, Lindsay & Norvell DTPA, FAO) "
           "and should be validated against UAE field and yield data in Deliverable D3.")
