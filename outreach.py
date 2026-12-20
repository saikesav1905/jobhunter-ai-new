"""Contact discovery (licensed providers / public data only), email drafting, guarded sending, follow-ups."""
import json, re, smtplib, ssl, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
import pandas as pd
from .ai import ai_text

LOG = Path("outreach_log.csv")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
BAD = re.compile(r"(no-?reply|donotreply|example\.|sentry|wixpress|\.png|\.jpg)", re.I)
DAILY_CAP = 20
CONTACT_COLS = ["email", "name", "position", "department", "confidence", "source"]

def emails_in_text(text):
    return sorted({e.strip(".,;:").lower() for e in EMAIL_RE.findall(text or "") if not BAD.search(e)})

def hunter_contacts(domain, key):
    rows = []
    for dept in ("hr", "management", "sales"):
        u = f"https://api.hunter.io/v2/domain-search?domain={urllib.parse.quote(domain)}&department={dept}&limit=10&api_key={key}"
        try:
            with urllib.request.urlopen(u, timeout=25) as r:
                for e in json.loads(r.read()).get("data", {}).get("emails", []):
                    rows.append(dict(email=e.get("value"), name=f"{e.get('first_name') or ''} {e.get('last_name') or ''}".strip(),
                                     position=e.get("position") or "", department=dept, confidence=e.get("confidence"), source="Hunter.io"))
        except Exception as ex:
            rows.append(dict(email="", name="", position=f"Hunter error: {ex}", department=dept, confidence=None, source="Hunter.io"))
    return pd.DataFrame(rows, columns=CONTACT_COLS)

def apollo_contacts(domain, key, titles=("HR", "Talent Acquisition", "Recruiter", "Head", "Director", "Manager")):
    """Apollo.io people search (your own key; plan limits apply; emails may be locked until you reveal them in Apollo)."""
    body = json.dumps({"q_organization_domains_list": [domain], "person_titles": list(titles), "page": 1, "per_page": 15}).encode()
    req = urllib.request.Request("https://api.apollo.io/api/v1/mixed_people/search", data=body,
                                 headers={"Content-Type": "application/json", "X-Api-Key": key, "Accept": "application/json"})
    rows = []
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            for p in json.loads(r.read()).get("people", []):
                em = p.get("email") or ""
                rows.append(dict(email="" if "not_unlocked" in em or "@" not in em else em, name=p.get("name") or "", position=p.get("title") or "",
                                 department="apollo", confidence=None, source="Apollo.io"))
    except Exception as ex:
        rows.append(dict(email="", name="", position=f"Apollo error: {ex}", department="apollo", confidence=None, source="Apollo.io"))
    return pd.DataFrame(rows, columns=CONTACT_COLS)

def research_links(company):
    q = urllib.parse.quote_plus
    return {"LinkedIn recruiters": f"https://www.linkedin.com/search/results/people/?keywords={q(company + ' talent acquisition recruiter')}",
            "LinkedIn hiring managers": f"https://www.linkedin.com/search/results/people/?keywords={q(company + ' head OR director OR manager')}",
            "Google: public HR email": f"https://www.google.com/search?q={q(chr(34) + company + chr(34) + ' careers@ OR hr@ OR talent@')}",
            "Careers page": f"https://www.google.com/search?q={q(company + ' careers')}"}

def template_email(contact, job, p):
    first = (contact.get("name") or "").split(" ")[0] or "there"
    body = (f"Hi {first},\n\nI'm {p.get('name') or '[Your name]'}, {p.get('headline') or '[your headline]'}. "
            f"{p.get('pitch') or 'I combine domain experience with data skills to deliver measurable results.'}\n\n"
            f"I noticed {job.get('company', 'your company')} is hiring for {job.get('title', 'a role')}. I'd love to contribute, and my resume is attached.\n\n"
            f"Would you be open to a quick chat, or pointing me to the right person?\n\nThanks,\n{p.get('name') or '[Your name]'}\n{p.get('contact') or ''}")
    return dict(subject=f"{job.get('title', 'Opportunity')} at {job.get('company', '')} - {p.get('name') or 'Application'}", body=body)

def ai_email(resume, job, contact, p, key, model):
    prompt = ("Write a short, polite, personalised cold email (max 120 words) from a job seeker to a recruiter/hiring manager. "
              "Use ONLY facts in the resume; never invent claims. One concrete value proposition tied to the role, one clear ask. No hype, no emojis. "
              'Return ONLY JSON: {"subject": "...", "body": "..."}. Sign off with the sender name and contact line.\n\n'
              f"SENDER: {p.get('name')} | {p.get('headline')} | {p.get('contact')}\nRESUME:\n{resume[:6000]}\n\n"
              f"ROLE: {job.get('title')} at {job.get('company')}\nJD EXCERPT: {str(job.get('desc', ''))[:2000]}\n"
              f"RECIPIENT: {contact.get('name') or 'Hiring team'} ({contact.get('position') or ''})")
    txt = ai_text(key, model, prompt, 700)
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0)) if m else dict(subject="", body=txt)

def mailto(to, subject, body):
    return f"mailto:{to}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(body)}"

def read_log():
    return pd.read_csv(LOG) if LOG.exists() else pd.DataFrame(columns=["time", "to", "company", "role", "subject", "status"])

def append_log(**row):
    d = read_log(); d.loc[len(d)] = {"time": datetime.now().isoformat(timespec="seconds"), **row}; d.to_csv(LOG, index=False)

def sent_today():
    d = read_log()
    return int(((d["time"].astype(str).str.startswith(str(date.today()))) & (d["status"] == "SENT")).sum()) if not d.empty else 0

def followups_due(days=6):
    d = read_log()
    if d.empty: return d
    d = d[d["status"] == "SENT"].copy(); d["t"] = pd.to_datetime(d["time"], errors="coerce")
    d = d[d["t"] < datetime.now() - timedelta(days=days)].drop_duplicates("to", keep="last")
    return d.drop(columns="t")

def send_email(cfg, to, subject, body, attachment=None, dry_run=True):
    """cfg = dict(host, port, user, password). Guarded: dry-run default, daily cap, no repeat address, opt-out line."""
    log = read_log()
    if not dry_run and to in set(log.loc[log["status"] == "SENT", "to"]): return "SKIPPED: already contacted"
    if not dry_run and sent_today() >= DAILY_CAP: return f"BLOCKED: daily cap {DAILY_CAP} reached"
    body = body.rstrip() + "\n\n--\nIf this isn't relevant, just reply 'stop' and I won't contact you again."
    if dry_run: return "DRY-RUN OK (nothing sent)"
    msg = EmailMessage(); msg["From"], msg["To"], msg["Subject"] = cfg["user"], to, subject; msg.set_content(body)
    if attachment: msg.add_attachment(attachment[1], maintype="application", subtype="octet-stream", filename=attachment[0])
    if int(cfg["port"]) == 587:
        with smtplib.SMTP(cfg["host"], 587) as s: s.starttls(context=ssl.create_default_context()); s.login(cfg["user"], cfg["password"]); s.send_message(msg)
    else:
        with smtplib.SMTP_SSL(cfg["host"], int(cfg["port"]), context=ssl.create_default_context()) as s: s.login(cfg["user"], cfg["password"]); s.send_message(msg)
    return "SENT"
