"""
PDF auto-fill for the UAE Soil Health Scorecard.

Best-effort extraction of values from soil lab reports (e.g. Innovation Oasis
"SP xx-25" reports). Values are matched by label and returned for the user to
REVIEW and correct before scoring - extraction is never trusted blindly.

The parser also detects the unit reported next to each value and either
 - converts it when the conversion is unambiguous (e.g. ECe in µS/cm -> dS/m,
   organic matter in g/kg -> %), or
 - raises a warning when the reported unit is not directly comparable to the
   unit the scoring bands assume (e.g. exchangeable Ca in meq/100 g rather than
   mg/kg, or Total N in % rather than mineral N in mg/kg).
The scoring thresholds are unchanged; this module only feeds them clean values.
"""
import re
from scorecard_logic import INDICATORS


def extract_text(file_obj):
    """Extract text from an uploaded PDF using pdfplumber, falling back to pypdf."""
    text = ""
    try:
        import pdfplumber
        file_obj.seek(0)
        with pdfplumber.open(file_obj) as pdf:
            for page in pdf.pages:
                text += (page.extract_text() or "") + "\n"
    except Exception:
        text = ""
    if not text.strip():
        # pypdf is the maintained successor to PyPDF2; accept either if installed.
        try:
            try:
                from pypdf import PdfReader
            except ImportError:  # pragma: no cover - legacy fallback
                from PyPDF2 import PdfReader
            file_obj.seek(0)
            reader = PdfReader(file_obj)
            for page in reader.pages:
                text += (page.extract_text() or "") + "\n"
        except Exception:
            pass
    return text


# --------------------------------------------------------------------------
# Number parsing
# --------------------------------------------------------------------------
# A free-standing number: thousands-grouped (1,234) or plain (12.5), optional
# leading '<' (detection limit) or '-'. The leading look-behind rejects digits
# that are glued to letters inside a formula (the '2' in 'K2O') and the
# fractional part of a preceding number.
_NUM_RE = re.compile(
    r"(?<![A-Za-z0-9.])"
    r"(<?\s*-?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?))"
    r"\s*"
    r"([%a-zA-Zµμ][a-zA-Zµμ0-9·./()\-]{0,12})?"
)


def _clean_number(raw):
    """Turn '< 0.05' / '1,234' / '12.5' into a float (drops the '<' and commas)."""
    if raw is None:
        return None
    s = raw.replace(",", "").replace("<", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _norm_unit(u):
    """Normalise a unit token for comparison: lowercase, strip spaces, µ/μ -> u."""
    if not u:
        return ""
    u = u.lower().replace("µ", "u").replace("μ", "u")
    u = u.replace(" ", "").strip(" .:;,")
    return u


# Units that are numerically interchangeable with each indicator's canonical unit.
_EQUIV = {
    "dS/m": {"ds/m", "dsm", "dsm-1"},
    "%": {"%", "percent", "pct"},
    "mg/kg": {"mg/kg", "ppm", "mgkg", "mgkg-1", "mg/kg-1", "mg/l", "mgl", "ppmw"},
    "cmolc/kg": {"cmolc/kg", "cmol/kg", "cmol(+)/kg", "cmol+/kg",
                 "meq/100g", "me/100g", "cmolckg"},
    "-": set(),
}

# Exact-match unit conversions to the canonical unit, keyed by indicator.
_CONVERT = {
    "ece": {"us/cm": 0.001, "ms/cm": 1.0},   # µS/cm -> dS/m ; mS/cm == dS/m
    "om": {"g/kg": 0.1},                      # g/kg -> %
}


def _resolve_unit(ind, value, unit_raw):
    """
    Reconcile a detected unit with the indicator's expected unit.

    Returns (value, warning_or_None). May convert the value; never changes the
    scoring bands. A warning is returned when the unit is present but neither
    equal to nor convertible into the canonical unit.
    """
    key, canonical = ind["key"], ind["unit"]
    un = _norm_unit(unit_raw)
    if not un:
        # No explicit unit. For ECe, a very large number is almost certainly
        # µS/cm (documented behaviour); convert and flag the assumption.
        if key == "ece" and value is not None and value > 50:
            return round(value / 1000.0, 3), (
                f"ECe={value:g} had no unit; assumed µS/cm and converted to "
                f"{round(value / 1000.0, 3):g} dS/m — verify against the report."
            )
        return value, None

    factor = _CONVERT.get(key, {}).get(un)
    if factor is not None:
        conv = round(value * factor, 4)
        return conv, (f"{ind['name']}: converted {value:g} {unit_raw.strip()} "
                      f"-> {conv:g} {canonical}.")

    if un in _EQUIV.get(canonical, set()) or un == _norm_unit(canonical):
        return value, None

    # Present but not comparable — keep the value, ask the user to check.
    return value, (f"{ind['name']}: reported in '{unit_raw.strip()}' but the "
                   f"scoring assumes '{canonical}'. Values may not be comparable "
                   f"— convert before relying on the score.")


def _find(text, alias):
    """
    Find the value (and its unit) that most likely belongs to a label alias.

    Scans every occurrence of the alias and, on the same line, takes the nearest
    free-standing number after it. The nearest number wins, so a value sitting
    right after the label beats an unrelated number further along (e.g. a range
    quoted in a method note). Returns (value, unit_raw) or (None, None).
    """
    best = None  # (gap, value, unit_raw)
    pat = re.compile(r"\b" + re.escape(alias) + r"\b", re.IGNORECASE)
    for m in pat.finditer(text):
        region = text[m.end(): m.end() + 40].split("\n", 1)[0]
        nm = _NUM_RE.search(region)
        if not nm:
            continue
        val = _clean_number(nm.group(1))
        if val is None:
            continue
        gap = nm.start()
        unit_raw = nm.group(2) or ""
        if best is None or gap < best[0]:
            best = (gap, val, unit_raw)
    if best is None:
        return None, None
    return best[1], best[2]


def extract_values(text):
    """
    Parse soil values from report text.

    Returns (values, found, units, warnings):
      values   - dict indicator_key -> float (after any safe unit conversion)
      found    - dict indicator_key -> the alias that matched (for display)
      units    - dict indicator_key -> the raw unit token detected ('' if none)
      warnings - list of human-readable unit notes the user should check
    """
    values, found, units, warnings = {}, {}, {}, []
    for ind in INDICATORS:
        for alias in ind["aliases"]:
            val, unit_raw = _find(text, alias)
            if val is None:
                continue
            val, note = _resolve_unit(ind, val, unit_raw)
            if note:
                warnings.append(note)
            values[ind["key"]] = val
            found[ind["key"]] = alias
            units[ind["key"]] = unit_raw.strip()
            break
    return values, found, units, warnings
