"""Resume <-> JD analysis for ANY domain: weighted skill match, experience gap, keyword gaps, ATS health, tailoring."""
import io, re
from collections import Counter
from .ai import ai_text

CATS = {
 "data": "python,sql,power bi,tableau,excel,advanced excel,vba,google sheets,looker,r programming,statistics,machine learning,deep learning,forecasting,etl,data modeling,data visualization,dashboards,kpi,reporting,a/b testing,sas,spss,pandas,numpy,data analysis,business intelligence,snowflake,bigquery,spark,dax,power query,nlp,data warehousing,mis reporting",
 "sales": "business development,lead generation,b2b,b2c,account management,key account,negotiation,pre-sales,presales,proposal,tender,rfp,gtm,go-to-market,pricing,channel partners,sales operations,revenue operations,cold calling,crm,salesforce,hubspot,zoho crm,upselling,cross-selling,sales forecasting,pipeline management,client relationship,market research,competitive analysis,territory management,enterprise sales,inside sales,customer acquisition",
 "marketing": "seo,sem,google ads,meta ads,email marketing,content marketing,branding,digital marketing,social media,marketing automation,performance marketing,product marketing,copywriting,google analytics,campaign management,influencer marketing,crm marketing,event marketing,market segmentation,public relations",
 "finance": "financial modeling,financial analysis,accounting,tally,gst,taxation,audit,ifrs,budgeting,fp&a,valuation,accounts payable,accounts receivable,sap fico,investment banking,equity research,risk management,credit analysis,treasury,costing,compliance",
 "hr": "recruitment,talent acquisition,payroll,hris,onboarding,employee engagement,performance management,compensation,labour law,learning and development,sourcing,workday",
 "ops": "supply chain,procurement,logistics,inventory management,warehouse,vendor management,sap,erp,six sigma,lean,process improvement,quality assurance,production planning,demand planning,sourcing,import export,operations management,project management,pmp,program management",
 "eng": "autocad,solidworks,catia,matlab,plc,scada,embedded systems,vlsi,cad,cfd,ansys,electrical design,solar pv,pvsyst,helioscope,renewable energy,solar,wind,ev,battery,energy storage,power electronics,ppa,tariff,energy audit,hvac,instrumentation,civil engineering,mechanical design,iot",
 "software": "java,javascript,typescript,react,node.js,angular,c++,c#,.net,golang,php,django,flask,fastapi,spring boot,rest api,api,microservices,docker,kubernetes,git,aws,azure,gcp,linux,ci/cd,devops,selenium,testing,mongodb,postgresql,mysql,android,ios,swift,kotlin,flutter",
 "design": "figma,photoshop,illustrator,canva,ui design,ux design,video editing,premiere pro,after effects,content writing,graphic design,motion graphics",
 "health_legal_edu": "clinical research,pharmacovigilance,regulatory affairs,nursing,patient care,medical coding,contract drafting,legal research,litigation,teaching,curriculum design,instructional design",
 "soft": "communication,presentation,leadership,team management,stakeholder management,problem solving,time management,customer service,customer success,agile,scrum,jira,decision making,mentoring,cross-functional",
}
VOCAB = sorted({s.strip().lower() for v in CATS.values() for s in v.split(",") if s.strip()}, key=len, reverse=True)
SKILL_RE = re.compile(r"(?<![\w+#])(" + "|".join(re.escape(s) for s in VOCAB) + r")(?![\w+#])", re.I)
ALIAS = [(re.compile(a, re.I), b) for a, b in [(r"\bpowerbi\b", "power bi"), (r"\b(ms|microsoft) excel\b", "excel"), (r"\bgo to market\b", "go-to-market"),
         (r"\bbd\b", "business development"), (r"\bpresale\b", "presales"), (r"\bnodejs\b", "node.js"), (r"\bms office\b", "excel"), (r"\bscikit-learn\b", "machine learning")]]
LEARN = {"python": "Build a small sales-forecast or lead-scoring notebook with pandas and publish it on GitHub.",
         "sql": "Practise joins, window functions and CTEs on a real dataset; add a 'SQL analysis' project.",
         "power bi": "Publish a sales-funnel dashboard (DAX measures, drill-through) and state the business impact in numbers.",
         "tableau": "Recreate your best dashboard on Tableau Public.", "crm": "Learn HubSpot CRM (free) and cite pipeline/conversion metrics.",
         "salesforce": "Finish the Salesforce Trailhead 'Sales Admin' path and list the badge.",
         "forecasting": "Add a forecasting project (moving average / Prophet) with accuracy figures.", "agile": "Add Scrum/Jira examples from your projects.",
         "go-to-market": "Document one GTM plan you executed: segment, pricing, channel, results.", "financial modeling": "Build a 3-statement model on a listed company and upload it.",
         "seo": "Run a small SEO project on a site and report traffic growth.", "project management": "Take the Google PM certificate or PMP-prep; quote project scope/budget/timeline in bullets."}
STOP_EXTRA = set("experience work team ability strong skills role responsibilities candidate company looking years knowledge working including etc must will able good excellent required preferred join opportunity description job position requirements responsible".split())
PREF_RE = re.compile(r"(preferred|nice to have|good to have|bonus|desirable|added advantage|a plus|plus points?)", re.I)

def norm(t):
    t = (t or "").lower()
    for rx, b in ALIAS: t = rx.sub(b, t)
    return t

def extract_skills(text):
    return {m.lower() for m in SKILL_RE.findall(norm(text))}

def read_resume(file):
    name, data = file.name.lower(), file.getvalue()
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        return " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    if name.endswith(".docx"):
        import docx
        return " ".join(p.text for p in docx.Document(io.BytesIO(data)).paragraphs)
    return data.decode("utf-8", "ignore")

def split_jd(jd):
    m = PREF_RE.search(jd)
    return (jd[:m.start()], jd[m.start():]) if m and m.start() > len(jd) * 0.25 else (jd, "")

def jd_years(jd):
    m = re.search(r"(\d{1,2})\s*(?:\+|-|–|to)?\s*(?:\d{1,2}\s*)?(?:\+\s*)?(?:years?|yrs)", jd or "", re.I)
    return int(m.group(1)) if m and 0 < int(m.group(1)) <= 25 else None

def _score(rs, jd, sim, years):
    rt, pt = split_jd(jd)
    req = extract_skills(rt); pref = extract_skills(pt) - req
    rm, pm = req & rs, pref & rs
    denom = len(req) + 0.5 * len(pref)
    cov = (len(rm) + 0.5 * len(pm)) / denom if denom else None
    txt = min(sim * 3, 1.0)
    base = 100 * (0.65 * cov + 0.35 * txt) if cov is not None else 100 * txt
    need = jd_years(jd); gap = max(0, need - years) if (need and years) else 0
    return dict(score=max(0, round(base - min(15, gap * 4))), matched=sorted(rm | pm), missing=sorted((req - rs) | (pref - rs)),
                req_missing=sorted(req - rs), pref_missing=sorted(pref - rs),
                req_cov=round(100 * len(rm) / len(req)) if req else None, pref_cov=round(100 * len(pm) / len(pref)) if pref else None,
                need_years=need, exp_gap=gap)

def score_many(resume, jds, years=None):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    jds = list(jds)
    if not jds: return []
    X = TfidfVectorizer(stop_words="english", max_features=6000, ngram_range=(1, 2)).fit_transform([resume] + jds)
    sims = cosine_similarity(X[0], X[1:])[0]
    rs = extract_skills(resume)
    return [_score(rs, jd, float(s), years) for jd, s in zip(jds, sims)]

def keyword_gap(resume, jd, n=14):
    """Domain-agnostic: frequent JD terms missing from the resume (add only if they are true for you)."""
    from sklearn.feature_extraction.text import CountVectorizer
    try:
        cv = CountVectorizer(stop_words="english", ngram_range=(1, 2), token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z+#.&-]{2,}\b")
        X = cv.fit_transform([jd])
    except ValueError:
        return []
    rl = resume.lower()
    cand = [(t, c) for t, c in zip(cv.get_feature_names_out(), X.toarray()[0]) if t not in rl and not (set(t.split()) & STOP_EXTRA)]
    cand.sort(key=lambda x: (-x[1], -len(x[0].split()), x[0]))
    return [t for t, _ in cand[:n]]

def resume_health(text):
    w = len(text.split()); t = text; ck = []
    add = lambda n, ok, tip: ck.append((n, bool(ok), tip))
    add("Email present", re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t), "Add a professional email at the top.")
    add("Phone present", re.search(r"\+?\d[\d\s-]{8,}\d", t), "Add a phone number.")
    add("LinkedIn link", "linkedin.com" in t.lower(), "Add your LinkedIn URL - recruiters check it.")
    for pat, nm in [("summary|profile|objective", "Summary"), ("experience|employment", "Experience"), ("education", "Education"), ("skills", "Skills")]:
        add(f"{nm} section", re.search(pat, t, re.I), f"Add a clear '{nm}' heading (ATS parsers look for it).")
    add("Length 350-900 words", 350 <= w <= 900, f"Now {w} words. Aim for 1-2 pages.")
    nums = len(re.findall(r"\d+(?:\.\d+)?\s*(?:%|k\b|lakhs?|lpa|cr\b|crore|x\b)|₹|\$|\b\d{2,}\b", t))
    add("Quantified results (6+ numbers)", nums >= 6, "Add numbers: revenue, % growth, leads, hours saved, team size.")
    verbs = len(re.findall(r"\b(led|built|launched|increased|reduced|managed|developed|drove|generated|improved|negotiated|implemented|created|analy[sz]ed|automated|closed|grew|delivered)\b", t, re.I))
    add("Action verbs (5+)", verbs >= 5, "Start bullets with verbs like Led, Built, Increased, Reduced.")
    return round(100 * sum(o for _, o, _ in ck) / len(ck)), ck

def verdict(r):
    s, gap = r["score"], r["exp_gap"]
    if s >= 70 and gap <= 1: return "success", "✅ Apply now - strong match. Do a 10-minute keyword tweak first."
    if s >= 50: return "warning", "✍️ Tailor your resume first - you are close. Fix the gaps below, then apply."
    return "error", "📚 Skill up or target a closer role - or skip the portal and cold-mail a manager with a project as proof."

def suggestions(r):
    tips = [f"**{m}** - {LEARN.get(m, 'Add a project or measurable achievement proving this, then list it under Skills.')}" for m in (r["req_missing"] or r["missing"])[:8]]
    if r["exp_gap"]: tips.append(f"Experience: JD asks ~{r['need_years']}+ years; you entered fewer. Emphasise scope, results and ownership to offset it.")
    tips += ["Mirror the JD's exact wording where it is true for you (ATS keyword filters).", "Open with a 3-line summary: target role, years, 3 strongest skills, one headline result."]
    return tips

def top_skills(descs, n=20):
    c = Counter()
    for d in descs: c.update(extract_skills(d))
    return c.most_common(n)

def ai_review(resume, jd, key, model):
    return ai_text(key, model, "You are a senior recruiter and resume coach. Compare the RESUME with the JOB DESCRIPTION. Give: 1) verdict with score /100, "
        "2) matched strengths, 3) missing skills/experience and how to bridge them honestly, 4) 5 specific resume edits (rewrite weak bullets using ONLY facts present in the resume; "
        "never invent experience), 5) a 3-line tailored summary. Concise markdown.\n\n"
        f"RESUME:\n{resume[:9000]}\n\nJOB DESCRIPTION:\n{jd[:6000]}", 1400)

def tailor_ai(resume, jd, key, model):
    return ai_text(key, model, "Rewrite the RESUME so it is tailored to the JOB DESCRIPTION for ATS and recruiters. STRICT RULES: use only facts already in the resume - "
        "never invent employers, titles, dates, metrics, tools or degrees; if a useful metric is missing write [ADD NUMBER]. Reorder and reword bullets to mirror the JD's language, "
        "put the most relevant skills first, add a 3-line summary. Output clean markdown: # Name, contact line, ## Summary, ## Skills, ## Experience, ## Education.\n\n"
        f"RESUME:\n{resume[:9000]}\n\nJOB DESCRIPTION:\n{jd[:6000]}", 2500)

def tailor_fallback(resume, jd, r):
    sk = ", ".join(r["matched"] + [m for m in r["missing"] if False]) or "see original"
    return (f"# TAILORED RESUME (draft - no AI key)\n\n## Summary\n[Write 3 lines: target role + years + {', '.join(r['matched'][:3]) or 'your top skills'} + one headline result]\n\n"
            f"## Skills (prioritised for this JD)\n{sk}\n\n## Add only if TRUE for you\n{', '.join(r['missing'][:10]) or 'nothing critical'}\n\n---\n{resume}")

def cover_letter(resume, jd, profile, key, model):
    return ai_text(key, model, "Write a concise cover letter (max 180 words) for this job. Use ONLY facts from the resume, no invented claims, no cliches. "
        f"Candidate: {profile.get('name')}.\n\nRESUME:\n{resume[:6000]}\n\nJOB DESCRIPTION:\n{jd[:4000]}", 700)

def md_to_docx(text):
    import docx
    d = docx.Document()
    for line in text.splitlines():
        s = line.rstrip()
        if not s or s == "---": continue
        if s.startswith("# "): d.add_heading(s[2:].replace("**", ""), 0)
        elif s.startswith("## "): d.add_heading(s[3:].replace("**", ""), 1)
        elif s.startswith("### "): d.add_heading(s[4:].replace("**", ""), 2)
        elif re.match(r"^[-*•]\s+", s): d.add_paragraph(re.sub(r"^[-*•]\s+", "", s).replace("**", ""), style="List Bullet")
        else: d.add_paragraph(s.replace("**", ""))
    b = io.BytesIO(); d.save(b); return b.getvalue()
