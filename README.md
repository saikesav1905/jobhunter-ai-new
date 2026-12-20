# 🎯 JobHunter AI v2
Find jobs in any domain/country → check your resume against every JD → tailor it → reach the right people.

| Tab | Purpose |
|---|---|
| Dashboard | KPIs, top matches, daily action plan |
| Jobs | Filter by country, mode, domain, verdict (Apply now / Tailor first / Skill up), match %, salary, date |
| Countries | Per-country stats + drill-down |
| Portals hub | Pre-filled searches: LinkedIn, Naukri, Internshala, Indeed, Glassdoor, Foundit, Shine, TimesJobs, Cutshort, Wellfound, Google Jobs |
| Resume studio | Weighted skill match (required vs preferred), experience gap, keyword gaps, ATS health, AI review, resume tailoring (.docx), cover letter |
| Companies & outreach | City pills (Chennai, Bengaluru, Hyderabad, Kochi, Mumbai, Pune, Delhi NCR, Coimbatore, any) → company → contacts (postings, Hunter, Apollo, CSV) → reviewed AI emails → send via SMTP/Gmail or your mail app |
| Insights | Domains, companies, in-demand skills vs yours |
| Tracker | Application pipeline, email log, follow-up reminders |
| Playbook | Strategy, resume, LinkedIn, cold email, interviews, negotiation, 30-day plan |

## Files (keep this folder structure!)
`app.py`, `requirements.txt`, `engine/*.py`, `data/seed_companies.csv`, `data/mca/` (your city company files), `scripts/prepare_mca.py`, `.streamlit/config.toml`

## All registered companies per city
Download the MCA/ROC company master CSV (data.gov.in), then `python scripts/prepare_mca.py file.csv "Chennai"`; commit `data/mca/chennai.csv`. The app auto-loads it.

## Responsible use
LinkedIn/Naukri/Internshala have no public API and prohibit scraping - the app builds search links instead. Contacts come from licensed providers, public postings or your own CSV. Emails are human-approved, capped at 20/day, one per address, with an opt-out line.
