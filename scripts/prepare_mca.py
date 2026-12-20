"""Shrink a big MCA/ROC company master CSV (data.gov.in) into a small per-city file the app auto-loads.
Usage:  python scripts/prepare_mca.py <downloaded.csv> "Chennai"      -> writes data/mca/chennai.csv
Then commit data/mca/*.csv to GitHub (keep each file < 90 MB)."""
import sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.companies import normalize

src, city = sys.argv[1], sys.argv[2]
df = pd.read_csv(src, encoding_errors="ignore", low_memory=False)
out = normalize(df, city, "MCA/ROC file")
dest = Path(__file__).resolve().parent.parent / "data" / "mca" / f"{city.lower().replace(' ', '_')}.csv"
dest.parent.mkdir(parents=True, exist_ok=True); out.to_csv(dest, index=False)
print(f"{len(out)} active companies in {city} -> {dest}")
