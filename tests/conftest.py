import sys
import pathlib

# Make the app modules (scorecard_logic, pdf_autofill) importable from tests/.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
