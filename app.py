import html as H
import random, time
from datetime import datetime
import altair as alt
import pandas as pd
import streamlit as st
from engine import ai, companies as C, jobs as J, match as M, outreach as O, playbook as PB, portals as P
from engine.config import secret

st.set_page_config(page_title="JobHunter AI", page_icon="🎯", layout="wide")
COUNTRIES = {"India": "in", "UK": "gb", "USA": "us", "Australia": "au", "Canada": "ca", "Singapore": "sg", "Germany": "de", "UAE": "ae", "Netherlands": "nl", "France": "fr"}
CODE2NAME = {v: k for k, v in COUNTRIES.items()}
INDIA_CITIES = ["Chennai", "Bengaluru", "Hyderabad", "Kochi", "Mumbai", "Pune", "Delhi", "Coimbatore", "Kolkata", "Ahmedabad"]
DIR_CITIES = ["Chennai", "Bengaluru", "Hyderabad", "Kochi", "Mumbai", "Pune", "Delhi NCR", "Coimbatore", "Other"]
ROLES = ["business analyst", "business development", "sales operations", "marketing analytics", "growth manager", "data analyst",
         "account manager", "product marketing", "strategy", "customer success", "project manager", "operations manager"]
AI_KEY, AI_MODEL = secret("ANTHROPIC_API_KEY"), secret("ANTHROPIC_MODEL", "claude-sonnet-5-5")
KEYS = dict(adzuna_id=secret("ADZUNA_ID"), adzuna_key=secret("ADZUNA_KEY"), jooble=secret("JOOBLE_KEY"))
HUNTER, APOLLO = secret("HUNTER_API_KEY"), secret("APOLLO_API_KEY")
SMTP = dict(host=secret("SMTP_HOST", "smtp.gmail.com"), port=secret("SMTP_PORT", 465),
            user=secret("SMTP_USER") or secret("GMAIL_USER"), password=secret("SMTP_PASSWORD") or secret("GMAIL_APP_PASSWORD"))
ss = st.session_state
for k, v in dict(resume="", resume_name="", resume_bytes=None, jobs=pd.DataFrame(), sel_job=None, osm={}, uploads={}, drafts=pd.DataFrame(),
                 contacts=pd.DataFrame(columns=O.CONTACT_COLS), company=None,
                 tracker=pd.DataFrame(columns=["company", "role", "url", "status", "date", "notes"]),
                 profile=dict(name="", headline="Manager - Sales & Marketing at SRJ Energy Technology (IIT Madras Research Park)", contact="", pitch="", years=5)).items():
    ss.setdefault(k, v)

st.markdown("""<style>
.block-container{padding-top:1.2rem;max-width:1400px}
.hero{background:linear-gradient(120deg,#1e3a8a,#2563eb 55%,#06b6d4);color:#fff;padding:22px 26px;border-radius:16px;margin-bottom:14px}
.hero h1{margin:0;font-size:28px;color:#fff}.hero p{margin:4px 0 0;opacity:.92}
.card{border:1px solid rgba(128,128,128,.25);background:rgba(128,128,128,.06);border-radius:14px;padding:14px 16px;height:100%}
.card h4{margin:0 0 2px;font-size:15px}.card .co{font-weight:600}.mut{opacity:.7;font-size:12.5px}
.pill{display:inline-block;padding:1px 9px;border-radius:12px;font-size:11.5px;font-weight:600;margin:2px 4px 2px 0;background:rgba(37,99,235,.14);color:#2563eb}
.pill.g{background:rgba(22,163,74,.15);color:#16a34a}.pill.o{background:rgba(217,119,6,.15);color:#d97706}.pill.r{background:rgba(220,38,38,.14);color:#dc2626}
.score{float:right;font-weight:800;font-size:18px;color:#2563eb}
div[data-testid="stMetric"]{background:rgba(128,128,128,.07);border:1px solid rgba(128,128,128,.2);padding:10px 14px;border-radius:12px}
</style>""", unsafe_allow_html=True)

@st.cache_data(ttl=3600, show_spinner=False)
def get_jobs(queries, countries, cities, keys, days):
    return J.fetch_jobs(list(queries), tuple(countries), tuple(cities), dict(keys), days)

@st.cache_data(show_spinner=False)
def match_all(resume, descs, years):
    return M.score_many(resume, list(descs), years)

def esc(x): return H.escape(str(x if x is not None else ""))

def card(r):
    m = r.get("match"); mode_c = {"Remote": "g", "Hybrid": "o"}.get(r["mode"], "")
    age = "" if pd.isna(r.get("age_days")) else ("today" if r["age_days"] < 1 else f"{int(r['age_days'])}d ago")
    return (f'<div class="card"><span class="score">{"" if m is None or pd.isna(m) else int(m)}</span><h4>{esc(r["title"])}</h4><div class="co">{esc(r["company"])}</div>'
            f'<span class="pill {mode_c}">{esc(r["mode"])}</span><span class="pill">{esc(r["country"])}</span><span class="pill">{esc(r["source"])}</span>'
            f'<div class="mut">{esc(r["location"])} · {age}</div><div style="color:#16a34a;font-weight:600">{esc(r["salary"])}</div></div>')

def track(company, role, url, status="Saved"):
    ss.tracker.loc[len(ss.tracker)] = dict(company=company, role=role, url=url, status=status, date=datetime.now().strftime("%Y-%m-%d"), notes="")

# ======================= SIDEBAR =======================
with st.sidebar:
    st.markdown("### 🎯 JobHunter AI")
    f = st.file_uploader("① Upload resume (PDF/DOCX/TXT)", type=["pdf", "docx", "txt"])
    if f:
        ss.resume, ss.resume_name, ss.resume_bytes = M.read_resume(f), f.name, f.getvalue()
        st.success(f"{len(M.extract_skills(ss.resume))} skills detected")
    with st.expander("② Your profile (used in emails & matching)"):
        p = ss.profile
        p["name"] = st.text_input("Full name", p["name"]); p["headline"] = st.text_input("Headline", p["headline"])
        p["contact"] = st.text_input("Phone | LinkedIn", p["contact"]); p["pitch"] = st.text_area("Your 1-2 line pitch", p["pitch"])
        p["years"] = st.number_input("Years of experience", 0, 40, int(p["years"]))
    st.markdown("**③ Search**")
    countries = st.multiselect("Countries", list(COUNTRIES), default=["India"])
    cities = st.multiselect("India cities", INDIA_CITIES, default=INDIA_CITIES[:4]) if "India" in countries else []
    roles = st.multiselect("Roles / keywords (any domain)", ROLES, default=ROLES[:5])
    extra = st.text_input("Add custom keywords (comma separated)")
    roles = roles + [x.strip() for x in extra.split(",") if x.strip()]
    days = st.slider("Posted within (days)", 3, 60, 30)
    if st.button("🔎 Fetch live jobs", type="primary", width="stretch"):
        with st.spinner("Sourcing jobs from all feeds..."):
            ss.jobs = get_jobs(tuple(roles), tuple(COUNTRIES[c] for c in countries), tuple(cities), tuple(KEYS.items()), days)
        st.error("No jobs returned - check internet/keys.") if ss.jobs.empty else st.success(f"{len(ss.jobs)} jobs loaded")
    st.caption(" · ".join(f"{n}: {'✅' if ok else '—'}" for n, ok in [("Adzuna", KEYS['adzuna_id']), ("Jooble", KEYS['jooble']), ("AI", AI_KEY),
                                                                         ("Hunter", HUNTER), ("Apollo", APOLLO), ("Mail", SMTP['user'] and SMTP['password'])]))

jobs = ss.jobs.copy()
if not jobs.empty and ss.resume:
    res = match_all(ss.resume, tuple(jobs["desc"].fillna("")), ss.profile["years"] or None)
    jobs["match"] = [r["score"] for r in res]
    jobs["missing_skills"] = [", ".join(r["req_missing"][:5] or r["missing"][:5]) for r in res]
    jobs["verdict"] = ["Apply now" if r["score"] >= 70 else "Tailor first" if r["score"] >= 50 else "Skill up" for r in res]
    jobs = jobs.sort_values("match", ascending=False).reset_index(drop=True)

st.markdown(f'<div class="hero"><h1>🎯 JobHunter AI</h1><p>Find jobs in any domain & country · check your resume against every JD · tailor it · reach the right people. '
            f'{"" if jobs.empty else f"<b>{len(jobs)}</b> live jobs loaded."}</p></div>', unsafe_allow_html=True)
T = st.tabs(["🏠 Dashboard", "💼 Jobs", "🌍 Countries", "🔗 Portals hub", "🧠 Resume studio", "🏢 Companies & outreach", "📊 Insights", "📋 Tracker", "📚 Playbook"])

# ======================= DASHBOARD =======================
with T[0]:
    if jobs.empty:
        st.info("**Start here:** ① upload your resume → ② fill your profile → ③ choose countries/roles → click **Fetch live jobs** in the sidebar.")
        st.markdown("Add free keys (Adzuna, Jooble) in Streamlit *Secrets* for many more real listings. Open **Portals hub** to search LinkedIn, Naukri, Internshala and more instantly.")
    else:
        has = "match" in jobs
        k = st.columns(6)
        k[0].metric("Live jobs", len(jobs)); k[1].metric("New (≤2 days)", int((jobs["age_days"].fillna(99) <= 2).sum()))
        k[2].metric("Apply-now (70+)", int((jobs["match"] >= 70).sum()) if has else "—"); k[3].metric("Remote", int((jobs["mode"] == "Remote").sum()))
        k[4].metric("Countries", jobs["country"].nunique()); k[5].metric("Companies", jobs["company"].nunique())
        l, r = st.columns([3, 2])
        with l:
            st.subheader("Top matches for you" if has else "Newest jobs")
            top = jobs.head(8) if has else jobs.sort_values("age_days").head(8)
            for i in range(0, len(top), 2):
                c = st.columns(2)
                for col, (_, row) in zip(c, top.iloc[i:i + 2].iterrows()):
                    col.markdown(card(row), unsafe_allow_html=True); col.link_button("Open posting", row["url"], key=f"d{row['url'][-30:]}{i}")
        with r:
            st.subheader("Today's action plan")
            if not ss.resume: st.warning("Upload your resume to unlock match scores and a personalised plan.")
            else:
                a, t_, s_ = int((jobs["match"] >= 70).sum()), int(((jobs["match"] >= 50) & (jobs["match"] < 70)).sum()), M.top_skills(jobs["desc"].fillna(""), 30)
                mine = M.extract_skills(ss.resume); gaps = [s for s, _ in s_ if s not in mine][:5]
                st.markdown(f"1. **Apply now** to the top {min(a, 10)} jobs scoring 70+ ({a} available).\n2. **Tailor & apply** to {t_} jobs scoring 50-69 in *Resume studio*.\n"
                            f"3. **Close these gaps** (most demanded, missing from your resume): {', '.join(gaps) or 'none 🎉'}.\n"
                            f"4. **Cold-mail 3 companies** with no listing in *Companies & outreach*.\n5. Update the **Tracker**.")
            st.altair_chart(alt.Chart(jobs["country"].value_counts().head(8).rename_axis("country").reset_index(name="jobs")).mark_bar(color="#2563eb")
                            .encode(x="jobs:Q", y=alt.Y("country:N", sort="-x")).properties(height=220, title="Jobs by country"), width="stretch")

# ======================= JOBS =======================
with T[1]:
    if jobs.empty: st.info("Click **Fetch live jobs** in the sidebar.")
    else:
        a, b, c, d = st.columns(4)
        fc = a.multiselect("Country", sorted(jobs["country"].unique())); fm = b.multiselect("Work mode", sorted(jobs["mode"].unique()))
        fd = c.multiselect("Domain", sorted(jobs["domain"].unique())); fl = d.text_input("Location / keyword contains")
        e, f2, g, h = st.columns(4)
        fv = e.multiselect("Verdict", ["Apply now", "Tailor first", "Skill up"]) if "match" in jobs else []
        mn = f2.slider("Min match %", 0, 100, 0) if "match" in jobs else 0
        fa = g.selectbox("Posted", ["Any", "24h", "3 days", "7 days"]); fs = h.checkbox("Salary listed only")
        v = jobs
        if fc: v = v[v["country"].isin(fc)]
        if fm: v = v[v["mode"].isin(fm)]
        if fd: v = v[v["domain"].isin(fd)]
        if fl: v = v[(v["location"] + " " + v["title"] + " " + v["company"]).str.contains(fl, case=False, na=False)]
        if fv: v = v[v["verdict"].isin(fv)]
        if "match" in v: v = v[v["match"] >= mn]
        lim = {"24h": 1, "3 days": 3, "7 days": 7}.get(fa)
        if lim: v = v[v["age_days"].fillna(99) <= lim]
        if fs: v = v[v["salary"] != ""]
        cols = [c for c in ["match", "verdict", "title", "company", "country", "location", "mode", "domain", "salary", "age_days", "source", "missing_skills", "url"] if c in v]
        st.caption(f"{len(v)} jobs · click a row to analyse it in Resume studio" + ("" if "match" in jobs else " · upload a resume for Match %"))
        ev = st.dataframe(v[cols], width="stretch", hide_index=True, on_select="rerun", selection_mode="single-row", key="jt", column_config={
            "url": st.column_config.LinkColumn("Apply", display_text="Open"), "match": st.column_config.ProgressColumn("Match %", min_value=0, max_value=100, format="%d"),
            "age_days": st.column_config.NumberColumn("Days ago")})
        if ev.selection.rows:
            ss.sel_job = v.iloc[ev.selection.rows[0]].to_dict(); j = ss.sel_job
            x, y = st.columns([4, 1]); x.success(f"Selected: **{j['title']}** at **{j['company']}** → open the *Resume studio* tab.")
            if y.button("💾 Save to tracker"): track(j["company"], j["title"], j["url"]); st.toast("Saved")
        st.download_button("⬇️ Download jobs CSV", v[cols].to_csv(index=False), "jobs.csv")

# ======================= COUNTRIES =======================
with T[2]:
    if jobs.empty: st.info("Fetch jobs first (choose several countries in the sidebar).")
    else:
        g = jobs.groupby("country").agg(jobs=("title", "count"), companies=("company", "nunique"), remote=("mode", lambda s: int((s == "Remote").sum())),
                                        new_3d=("age_days", lambda s: int((s.fillna(99) <= 3).sum())), median_salary_min=("salary_min", "median"),
                                        avg_match=("match", "mean") if "match" in jobs else ("title", "count")).reset_index().sort_values("jobs", ascending=False)
        st.dataframe(g, hide_index=True, width="stretch")
        pick = st.pills("Drill into a country", list(g["country"]), selection_mode="single", default=g["country"].iloc[0])
        if pick:
            cj = jobs[jobs["country"] == pick]; x, y, z = st.columns(3)
            x.altair_chart(alt.Chart(cj["domain"].value_counts().rename_axis("domain").reset_index(name="n")).mark_bar(color="#06b6d4").encode(
                x="n:Q", y=alt.Y("domain:N", sort="-x")).properties(title=f"Domains in {pick}", height=240), width="stretch")
            y.altair_chart(alt.Chart(cj["company"].value_counts().head(10).rename_axis("company").reset_index(name="n")).mark_bar(color="#2563eb").encode(
                x="n:Q", y=alt.Y("company:N", sort="-x")).properties(title="Top hiring companies", height=240), width="stretch")
            z.altair_chart(alt.Chart(cj["mode"].value_counts().rename_axis("mode").reset_index(name="n")).mark_arc().encode(theta="n:Q", color="mode:N").properties(title="Work mode", height=240), width="stretch")
            st.dataframe(cj[[c for c in ["match", "title", "company", "location", "mode", "salary", "age_days", "url"] if c in cj]].head(60), hide_index=True, width="stretch",
                         column_config={"url": st.column_config.LinkColumn("Apply", display_text="Open")})

# ======================= PORTALS HUB =======================
with T[3]:
    st.subheader("Search LinkedIn, Naukri, Internshala & more - pre-filled")
    st.caption("These portals have no public API and forbid scraping, so the app builds the exact search for you; you apply on their site. Then paste any JD into Resume studio to check your match.")
    a, b, c = st.columns(3)
    role = a.selectbox("Role", ROLES + ["(custom)"]); role = a.text_input("Custom role") if role == "(custom)" else role
    cn = b.selectbox("Country", list(COUNTRIES)); city = c.text_input("City (optional)", "Chennai" if cn == "India" else "")
    links = P.portal_links(role, city, COUNTRIES[cn])
    for i in range(0, len(links), 4):
        cols = st.columns(4)
        for col, (n, u, note) in zip(cols, links[i:i + 4]): col.link_button(n, u, width="stretch"); col.caption(note)

# ======================= RESUME STUDIO =======================
with T[4]:
    if not ss.resume: st.info("Upload your resume in the sidebar.")
    else:
        src = st.radio("Job description source", ["Selected job (from Jobs tab)", "Paste JD from any portal"], horizontal=True, index=0 if ss.sel_job else 1)
        job = ss.sel_job or {}
        jd = st.text_area("Job description", job.get("desc", "") if src.startswith("Selected") else "", height=200, key=f"jd{src}{job.get('url', '')}")
        title = job.get("title", "") if src.startswith("Selected") else st.text_input("Role title (for tracker/cover letter)")
        if jd.strip():
            years = ss.profile["years"] or None
            r = M.score_many(ss.resume, [jd], years)[0]; sc, checks = M.resume_health(ss.resume)
            lvl, msg = M.verdict(r); getattr(st, lvl)(msg)
            k = st.columns(5); k[0].metric("Match score", f"{r['score']}%"); k[1].metric("Required skills", "n/a" if r["req_cov"] is None else f"{r['req_cov']}%")
            k[2].metric("Preferred skills", "n/a" if r["pref_cov"] is None else f"{r['pref_cov']}%")
            k[3].metric("Experience", f"asks {r['need_years']}+ yrs" if r["need_years"] else "not stated", f"-{r['exp_gap']} yr gap" if r["exp_gap"] else None, delta_color="inverse")
            k[4].metric("Resume ATS health", f"{sc}%")
            x, y = st.columns(2)
            x.success("✅ Matched: " + (", ".join(r["matched"]) or "none")); y.error("❌ Missing (required): " + (", ".join(r["req_missing"]) or "none") +
                                                                                     ("\n\n🟡 Missing (preferred): " + ", ".join(r["pref_missing"]) if r["pref_missing"] else ""))
            st.markdown("**Other JD keywords not in your resume** (add only if true): " + (", ".join(f"`{w}`" for w in M.keyword_gap(ss.resume, jd)) or "—"))
            q1, q2 = st.columns(2)
            with q1:
                st.markdown("#### Before you apply - fixes to raise accuracy")
                for t in M.suggestions(r): st.markdown("- " + t)
            with q2:
                st.markdown("#### Resume health checklist")
                for n, ok, tip in checks: st.markdown(f"{'✅' if ok else '⚠️'} **{n}**" + ("" if ok else f" - {tip}"))
            st.divider(); b = st.columns(5)
            if b[0].button("🤖 AI review", disabled=not AI_KEY):
                with st.spinner("Reviewing..."): ss.review = M.ai_review(ss.resume, jd, AI_KEY, AI_MODEL)
            if b[1].button("✍️ Tailor resume to this JD"):
                with st.spinner("Tailoring (facts only)..."):
                    try: ss.tailored = M.tailor_ai(ss.resume, jd, AI_KEY, AI_MODEL) if AI_KEY else M.tailor_fallback(ss.resume, jd, r)
                    except Exception as e: st.error(f"AI error: {e}")
            if b[2].button("📝 Cover letter", disabled=not AI_KEY):
                with st.spinner("Writing..."): ss.letter = M.cover_letter(ss.resume, jd, ss.profile, AI_KEY, AI_MODEL)
            if b[3].button("💾 Save to tracker"): track(job.get("company", ""), title or job.get("title", ""), job.get("url", "")); st.toast("Saved")
            if not AI_KEY: st.caption("Add ANTHROPIC_API_KEY in Secrets to enable AI review, tailoring and cover letters.")
            if "review" in ss: st.markdown(ss.review)
            if "tailored" in ss:
                st.markdown("#### Tailored resume - edit, verify every fact, then download")
                ss.tailored = st.text_area("Tailored resume (markdown)", ss.tailored, height=380)
                d1, d2 = st.columns(2)
                d1.download_button("⬇️ Word (.docx)", M.md_to_docx(ss.tailored), "tailored_resume.docx"); d2.download_button("⬇️ Markdown", ss.tailored, "tailored_resume.md")
            if "letter" in ss: st.markdown("#### Cover letter"); ss.letter = st.text_area("Cover letter", ss.letter, height=240)

# ======================= COMPANIES & OUTREACH =======================
with T[5]:
    st.subheader("City-wise company directory → contacts → cold-mail campaign")
    st.info("Flow: pick a city → pick a company → if it has an opening apply on the portal, otherwise find contacts and send a personalised cold email. Every email is reviewed by you first.")
    sub = st.tabs(["🏙️ City directory", "👥 Contacts", "📨 Campaign & send"])
    with sub[0]:
        city = st.pills("City", DIR_CITIES, selection_mode="single", default="Chennai") or "Chennai"
        if city == "Other": city = st.text_input("City name", "Trivandrum")
        c1, c2 = st.columns([1, 2])
        if c1.button(f"🛰️ Discover more in {city} (OpenStreetMap)"):
            with st.spinner("Querying OpenStreetMap..."):
                try: ss.osm[city] = C.osm_companies(city); st.success(f"{len(ss.osm[city])} found")
                except Exception as e: st.error(f"OSM query failed: {e}")
        up = c2.file_uploader("Add MCA/ROC or any company CSV for this city (all registered companies)", type=["csv"], key=f"up{city}")
        if up: ss.uploads[city] = pd.read_csv(up, encoding_errors="ignore", low_memory=False)
        dd = C.directory(city, ss.uploads.get(city), ss.jobs if not ss.jobs.empty else None, ss.osm.get(city))
        m = st.columns(4); m[0].metric("Companies", len(dd)); m[1].metric("With website/domain", int((dd["domain"] != "").sum()))
        m[2].metric("With public email", int((dd["registered_email"] != "").sum())); m[3].metric("Hiring now", int((dd["open_jobs"] > 0).sum()))
        q = st.text_input("Filter by name / sector", key=f"q{city}")
        view = dd[(dd["name"] + " " + dd["sector"].astype(str)).str.contains(q, case=False, na=False)] if q else dd
        ev = st.dataframe(view, width="stretch", hide_index=True, on_select="rerun", selection_mode="single-row", key=f"dir{city}", height=380)
        if ev.selection.rows:
            row = view.iloc[ev.selection.rows[0]].to_dict(); ss.company = row
            st.success(f"Selected **{row['name']}** ({row['open_jobs']} openings found). Go to **Contacts** →")
            for kx, u in O.research_links(row["name"]).items(): st.markdown(f"- [{kx}]({u})")
        st.download_button("⬇️ Download directory", view.to_csv(index=False), f"companies_{city}.csv")
        st.caption("To cover every registered company: run `python scripts/prepare_mca.py <mca.csv> \"%s\"` and commit data/mca/*.csv - the app loads them automatically." % city)
    co = ss.company
    with sub[1]:
        if not co: st.info("Select a company in the City directory first.")
        else:
            st.markdown(f"### {co['name']}"); domain = st.text_input("Company domain", co.get("domain", ""))
            cj = jobs[jobs["company"].str.contains(co["name"].split(" ")[0], case=False, na=False)] if not jobs.empty else pd.DataFrame()
            if len(cj): st.success(f"{len(cj)} opening(s) - apply via portal first"); st.dataframe(cj[[c for c in ["match", "title", "location", "mode", "url"] if c in cj]], hide_index=True, width="stretch", column_config={"url": st.column_config.LinkColumn("Apply", display_text="Open")})
            else: st.warning("No listing found - cold mail is the right route.")
            b = st.columns(5); new = []
            if b[0].button("From postings") and len(cj): new.append(pd.DataFrame([dict(email=e, name="", position="from posting", department="posting", confidence=None, source="Job posting") for d_ in cj["desc"] for e in O.emails_in_text(d_)], columns=O.CONTACT_COLS))
            if b[1].button("Registered / OSM email") and co.get("registered_email"): new.append(pd.DataFrame([dict(email=co["registered_email"], name="", position="company public email", department="general", confidence=None, source=co.get("source", ""))]))
            if b[2].button("Hunter.io", disabled=not (HUNTER and domain)): new.append(O.hunter_contacts(domain, HUNTER))
            if b[3].button("Apollo.io", disabled=not (APOLLO and domain)): new.append(O.apollo_contacts(domain, APOLLO))
            mc = b[4].file_uploader("CSV", type=["csv"], label_visibility="collapsed")
            if mc: new.append(pd.read_csv(mc))
            if new: ss.contacts = pd.concat([ss.contacts] + new).drop_duplicates(subset=["email", "name"]).reset_index(drop=True)
            if not (HUNTER or APOLLO): st.caption("Add HUNTER_API_KEY or APOLLO_API_KEY in Secrets to source HR/manager contacts with a lead provider.")
            ss.contacts = st.data_editor(ss.contacts, num_rows="dynamic", width="stretch", key="ce")
    with sub[2]:
        if not co: st.info("Select a company first.")
        else:
            valid = ss.contacts[ss.contacts["email"].astype(str).str.contains("@", na=False)]
            sel = st.multiselect("Recipients (max 10 at a time)", list(valid["email"]), max_selections=10)
            cj = jobs[jobs["company"].str.contains(co["name"].split(" ")[0], case=False, na=False)] if not jobs.empty else pd.DataFrame()
            jb = (cj.iloc[0].to_dict() if len(cj) else {}); jb["company"] = co["name"]; jb["title"] = st.text_input("Role to ask about", jb.get("title", "Business Development Manager"))
            if st.button("✍️ Generate drafts") and sel:
                rows = []
                for em in sel:
                    ct = valid[valid["email"] == em].iloc[0].to_dict()
                    try: dr = O.ai_email(ss.resume, jb, ct, ss.profile, AI_KEY, AI_MODEL) if AI_KEY and ss.resume else O.template_email(ct, jb, ss.profile)
                    except Exception as e: dr = O.template_email(ct, jb, ss.profile)
                    rows.append(dict(approve=False, to=em, company=co["name"], role=jb["title"], subject=dr.get("subject", ""), body=dr.get("body", "")))
                ss.drafts = pd.DataFrame(rows)
            if not ss.drafts.empty:
                ss.drafts = st.data_editor(ss.drafts, width="stretch", key="de", column_config={"body": st.column_config.TextColumn(width="large")})
                st.caption("Tick **approve** only after reading each email. Edit subject/body right in the table.")
                s1, s2, s3 = st.columns(3); dry = s1.toggle("Dry run (don't send)", True); delay = s2.slider("Seconds between emails", 10, 60, 25)
                s3.metric("Sent today / cap", f"{O.sent_today()} / {O.DAILY_CAP}")
                if st.button("📤 Send approved emails", type="primary"):
                    ap = ss.drafts[ss.drafts["approve"]]
                    if ap.empty: st.warning("Nothing approved.")
                    elif not dry and not (SMTP["user"] and SMTP["password"]): st.error("Add SMTP_USER/SMTP_PASSWORD (or GMAIL_USER/GMAIL_APP_PASSWORD) in Secrets.")
                    else:
                        pb = st.progress(0.0)
                        for i, (_, r_) in enumerate(ap.iterrows()):
                            try: stt = O.send_email(SMTP, r_["to"], r_["subject"], r_["body"], (ss.resume_name, ss.resume_bytes) if ss.resume_bytes else None, dry)
                            except Exception as e: stt = f"ERROR: {e}"
                            O.append_log(to=r_["to"], company=r_["company"], role=r_["role"], subject=r_["subject"], status=stt)
                            st.write(f"{r_['to']}: {stt}"); pb.progress((i + 1) / len(ap))
                            if not dry and stt == "SENT" and i < len(ap) - 1: time.sleep(delay + random.uniform(0, 8))
                        if not dry: track(co["name"], jb["title"], "", "Cold email sent")
                st.markdown("**No SMTP set up?** Open the draft in your own mail app:")
                for _, r_ in ss.drafts[ss.drafts["approve"]].head(10).iterrows(): st.link_button(f"✉️ {r_['to']}", O.mailto(r_["to"], r_["subject"], r_["body"]))

# ======================= INSIGHTS =======================
with T[6]:
    if jobs.empty: st.info("Fetch jobs first.")
    else:
        l, r = st.columns(2)
        l.altair_chart(alt.Chart(jobs["domain"].value_counts().rename_axis("domain").reset_index(name="n")).mark_bar(color="#2563eb").encode(x="n:Q", y=alt.Y("domain:N", sort="-x")).properties(title="Most posted domains", height=260), width="stretch")
        r.altair_chart(alt.Chart(jobs["company"].value_counts().head(12).rename_axis("company").reset_index(name="n")).mark_bar(color="#06b6d4").encode(x="n:Q", y=alt.Y("company:N", sort="-x")).properties(title="Top hiring companies", height=260), width="stretch")
        sk = M.top_skills(jobs["desc"].fillna(""), 25); mine = M.extract_skills(ss.resume)
        sdf = pd.DataFrame(sk, columns=["skill", "jobs"]); sdf["status"] = ["you have it" if s in mine else "gap" for s in sdf["skill"]]
        st.altair_chart(alt.Chart(sdf).mark_bar().encode(x="jobs:Q", y=alt.Y("skill:N", sort="-x"), color=alt.Color("status:N", scale=alt.Scale(domain=["you have it", "gap"], range=["#16a34a", "#dc2626"]))).properties(title="In-demand skills across these jobs", height=520), width="stretch")
        if mine: st.warning("Top gaps to learn first: " + ", ".join([x for x, _ in sk if x not in mine][:8]))

# ======================= TRACKER =======================
with T[7]:
    st.subheader("Application tracker")
    up = st.file_uploader("Restore a saved tracker CSV", type=["csv"], key="trup")
    if up and st.button("Load tracker"): ss.tracker = pd.read_csv(up)
    ss.tracker = st.data_editor(ss.tracker, num_rows="dynamic", width="stretch", key="tr", column_config={
        "status": st.column_config.SelectboxColumn("Status", options=["Saved", "Applied", "Cold email sent", "Interview", "Offer", "Rejected", "Ghosted"]),
        "url": st.column_config.LinkColumn("Link")})
    st.download_button("⬇️ Download tracker (Streamlit Cloud forgets data on restart)", ss.tracker.to_csv(index=False), "tracker.csv")
    if len(ss.tracker): st.bar_chart(ss.tracker["status"].value_counts())
    st.subheader("Email log"); lg = O.read_log(); st.dataframe(lg, hide_index=True, width="stretch")
    fu = O.followups_due()
    if len(fu): st.warning(f"{len(fu)} email(s) sent 6+ days ago - send ONE polite follow-up:"); st.dataframe(fu, hide_index=True, width="stretch")

# ======================= PLAYBOOK =======================
with T[8]:
    st.subheader("How to crack the job - strategy, tips & checklists")
    for i, (t, body) in enumerate(PB.SECTIONS.items()):
        with st.expander(t, expanded=i == 0): st.markdown(body)
