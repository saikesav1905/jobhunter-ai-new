"""Company directory by city: bundled seed + data/mca/*.csv + your uploads + live-job companies + OpenStreetMap discovery."""
import glob, json, re, urllib.parse, urllib.request
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "seed_companies.csv"
ALIASES = {"bengaluru": ["bengaluru", "bangalore"], "kochi": ["kochi", "cochin", "ernakulam"], "chennai": ["chennai", "madras"],
           "hyderabad": ["hyderabad", "secunderabad"], "delhi": ["delhi ncr", "delhi", "new delhi", "gurgaon", "gurugram", "noida", "ghaziabad"],
           "mumbai": ["mumbai", "navi mumbai", "thane"], "pune": ["pune"], "coimbatore": ["coimbatore"]}
GENERIC = {"gmail.com", "yahoo.com", "yahoo.co.in", "hotmail.com", "outlook.com", "rediffmail.com", "live.com", "protonmail.com"}
COLS = {"name": ["company_name", "name", "company"], "address": ["registered_office_address", "address", "registered_address"],
        "email": ["email_addr", "email", "email_id", "registered_email"], "status": ["company_status", "status"],
        "sector": ["principal_business_activity", "sector", "industry"], "city": ["city", "location"], "domain": ["domain", "website"]}
OUT = ["name", "city", "sector", "domain", "registered_email", "source"]

def _pick(df, keys):
    low = {c.lower().strip(): c for c in df.columns}
    for k in keys:
        if k in low: return low[k]
    return None

def city_terms(city):
    c = city.lower().strip()
    for terms in ALIASES.values():
        if c in terms: return terms
    return [c]

def _dom(v):
    v = re.sub(r"^https?://(www\.)?", "", str(v or "").strip().lower()).split("/")[0]
    return "" if v in ("", "nan") or v in GENERIC else v

def normalize(df, city, source="Uploaded CSV"):
    """Map any company CSV (e.g. MCA master data from data.gov.in) to our schema, filtered to the city."""
    m = {k: _pick(df, v) for k, v in COLS.items()}
    if not m["name"]: return pd.DataFrame(columns=OUT)
    out = pd.DataFrame({"name": df[m["name"]].astype(str).str.strip()})
    geo = df[m["address"]].astype(str) if m["address"] else (df[m["city"]].astype(str) if m["city"] else pd.Series([""] * len(df)))
    keep = geo.str.contains("|".join(map(re.escape, city_terms(city))), case=False, na=False)
    if m["status"]: keep &= df[m["status"]].astype(str).str.contains("active", case=False, na=False)
    out["city"] = city.title()
    out["sector"] = df[m["sector"]].astype(str) if m["sector"] else ""
    em = df[m["email"]].astype(str).str.lower().str.strip() if m["email"] else pd.Series([""] * len(df))
    out["registered_email"] = em.where(em.str.contains("@", na=False), "")
    dom = em.str.extract(r"@([\w.-]+)$")[0].fillna("").apply(_dom)
    if m["domain"]:
        d2 = df[m["domain"]].apply(_dom)
        dom = d2.where(d2 != "", dom)
    out["domain"] = dom; out["source"] = source
    return out[keep].drop_duplicates("name").reset_index(drop=True)[OUT]

def load_mca_folder():
    frames = []
    for f in glob.glob(str(ROOT / "data" / "mca" / "*.csv")):
        try:
            d = pd.read_csv(f, encoding_errors="ignore", low_memory=False)
            for c in OUT:
                if c not in d: d[c] = ""
            d["source"] = "MCA/ROC file"; frames.append(d[OUT])
        except Exception:
            pass
    return pd.concat(frames) if frames else pd.DataFrame(columns=OUT)

def osm_companies(city, limit=600):
    """Companies/offices mapped on OpenStreetMap inside the city (free, patchy coverage; includes public website/email tags)."""
    names = "|".join(w.title() for w in city_terms(city))
    ql = (f'[out:json][timeout:60];area[name~"^({names})$"][boundary=administrative]->.a;'
          f'(node["office"]["name"](area.a);way["office"]["name"](area.a););out tags center {limit};')
    req = urllib.request.Request("https://overpass-api.de/api/interpreter", data=urllib.parse.urlencode({"data": ql}).encode(),
                                 headers={"User-Agent": "JobHunterAI"})
    with urllib.request.urlopen(req, timeout=70) as r: els = json.loads(r.read()).get("elements", [])
    rows = [dict(name=t.get("name", ""), city=city.title(), sector=t.get("office", ""), domain=_dom(t.get("website") or t.get("contact:website")),
                 registered_email=(t.get("email") or t.get("contact:email") or "").lower(), source="OpenStreetMap")
            for t in (e.get("tags", {}) for e in els) if t.get("name")]
    return pd.DataFrame(rows, columns=OUT).drop_duplicates("name")

def from_jobs(city, jobs):
    if jobs is None or jobs.empty: return pd.DataFrame(columns=OUT)
    j = jobs[jobs["location"].str.contains("|".join(map(re.escape, city_terms(city))), case=False, na=False)]
    if j.empty: return pd.DataFrame(columns=OUT)
    g = j.groupby("company").agg(sector=("domain", lambda s: s.mode().iloc[0])).reset_index().rename(columns={"company": "name"})
    g["city"], g["domain"], g["registered_email"], g["source"] = city.title(), "", "", "Live jobs"
    return g[OUT]

def directory(city, uploaded=None, jobs=None, osm=None):
    terms = city_terms(city)
    seed = pd.read_csv(SEED); seed = seed[seed["city"].str.lower().isin(terms)].copy()
    seed["registered_email"], seed["source"] = "", "Starter list"
    mca = load_mca_folder(); mca = mca[mca["city"].astype(str).str.lower().isin(terms)]
    parts = [seed[OUT], mca, from_jobs(city, jobs)]
    if uploaded is not None: parts.append(normalize(uploaded, city))
    if osm is not None: parts.append(osm)
    df = pd.concat([p for p in parts if p is not None and not p.empty], ignore_index=True)
    df["_k"] = df["name"].str.lower().str.replace(r"[^a-z0-9]", "", regex=True)
    df = df.sort_values(["domain", "registered_email"], ascending=False).drop_duplicates("_k").drop(columns="_k")
    return attach_openings(df, jobs)

def attach_openings(df, jobs):
    if jobs is None or jobs.empty or df.empty:
        df["open_jobs"] = 0; return df.reset_index(drop=True)
    names = jobs["company"].str.lower()
    df["open_jobs"] = [int(names.str.contains(re.escape(n.lower().split(" ")[0]), na=False).sum()) if len(n.split(" ")[0]) > 2 else 0 for n in df["name"]]
    return df.sort_values(["open_jobs", "name"], ascending=[False, True]).reset_index(drop=True)
