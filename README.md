# UAE Soil Health Scorecard – Calculator App

A Streamlit app that calculates the UAE soil health score defined in Deliverable D2.
Enter soil values manually or auto-fill them from a lab-report PDF; the app returns a
0–100 score, a Healthy/Moderate/Marginal/Poor rating, the data-coverage figure, and a
per-indicator breakdown with the main limiting factors.

A blank field means *not measured* (it is excluded from the score and lowers the
data-coverage figure); a typed **0 is a measured value** and is scored normally. The
score is the weighted average over measured indicators only, matching the methodology
workbook.

## Files

| File | Purpose |
|------|---------|
| `streamlit_app.py` | Streamlit user interface (deployment entry point) |
| `scorecard_logic.py` | Indicators, UAE thresholds, weights and scoring (pure Python) |
| `pdf_autofill.py` | Extracts values (and units) from a soil lab PDF |
| `requirements.txt` | Python dependencies (pinned with upper bounds) |
| `.streamlit/config.toml` | Runtime config — disables usage telemetry, sets upload limit/theme |
| `tests/` | pytest suite for the scoring engine and the PDF parser |

## Run the tests

```bash
pip install pytest
pytest -q
```

## Run locally

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Then open the URL shown in the terminal (usually http://localhost:8501).

## Deploy live (free, Streamlit Community Cloud)

1. Put this `app` folder in a GitHub repository.
2. Go to https://share.streamlit.io, sign in with GitHub, and click **New app**.
3. Choose the repo, branch, and set the main file path to `streamlit_app.py`.
4. Click **Deploy**. Streamlit installs `requirements.txt` automatically and gives you a public URL.

## Notes on the PDF auto-fill

- Extraction is **best-effort** and matches values by their label (e.g. "Available Phosphorus").
  Always review the pre-filled numbers **and units** against the original report before trusting
  the score.
- Scanned/image-only PDFs contain no text to extract; those values must be typed manually.
- The parser detects the unit next to each value. It auto-converts where the conversion is
  unambiguous — ECe in µS/cm → dS/m (and mS/cm = dS/m), organic matter in g/kg → % — and raises a
  visible **warning** when a unit is present but not directly comparable to the unit the scoring
  assumes (e.g. exchangeable Ca/Mg reported in meq/100 g, or Total N in %). Scoring thresholds are
  never changed; only the input value is reconciled.
- "Organic Carbon" and "Total Nitrogen" are deliberately **not** matched: OM ≈ OC × 1.724, and
  Total N (%) is not the same as mineral N (mg/kg), so matching them would mis-score the soil.

## Data handling

Soil values typed into the app and uploaded PDFs are processed in the running session and are
**not** sent to any external service — the app makes no telemetry, analytics, or third-party API
calls. `.streamlit/config.toml` additionally disables Streamlit's anonymous usage statistics so no
usage pings leave the host.

If you deploy publicly, the values are still processed on whatever machine hosts the app. For the
Cranfield project's UAE-data-residency requirements, prefer running the app locally or on a
private/controlled deployment rather than a public host.
