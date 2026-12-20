"""Pre-filled search links for portals that have no public API (LinkedIn, Naukri, Internshala, ...)."""
import re, urllib.parse

q = urllib.parse.quote_plus
INDEED = {"in": "in.indeed.com", "gb": "uk.indeed.com", "us": "www.indeed.com", "au": "au.indeed.com", "ca": "ca.indeed.com",
          "sg": "sg.indeed.com", "de": "de.indeed.com", "ae": "ae.indeed.com", "nl": "nl.indeed.com", "fr": "fr.indeed.com"}
GLASS = {"in": "glassdoor.co.in", "gb": "glassdoor.co.uk", "us": "glassdoor.com", "au": "glassdoor.com.au", "ca": "glassdoor.ca",
         "sg": "glassdoor.sg", "de": "glassdoor.de", "ae": "glassdoor.com", "nl": "glassdoor.nl", "fr": "glassdoor.fr"}
NAME = {"in": "India", "gb": "United Kingdom", "us": "United States", "au": "Australia", "ca": "Canada", "sg": "Singapore", "de": "Germany",
        "ae": "United Arab Emirates", "nl": "Netherlands", "fr": "France"}

def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

def portal_links(role, city="", cc="in", days=7):
    """-> list of (portal, url, note)."""
    loc = city or NAME.get(cc, ""); k = q(role); L = q(loc)
    tpr = f"&f_TPR=r{days * 86400}"
    out = [("LinkedIn", f"https://www.linkedin.com/jobs/search/?keywords={k}&location={L}{tpr}&sortBy=DD", "Easy Apply + recruiters"),
           ("LinkedIn Remote", f"https://www.linkedin.com/jobs/search/?keywords={k}&location={q(NAME.get(cc, ''))}&f_WT=2{tpr}", "Remote only"),
           ("Indeed", f"https://{INDEED.get(cc, 'www.indeed.com')}/jobs?q={k}&l={L}&fromage={days}", "Largest aggregator"),
           ("Glassdoor", f"https://www.{GLASS.get(cc, 'glassdoor.com')}/Job/jobs.htm?sc.keyword={k}&locKeyword={L}", "Salary + reviews"),
           ("Google Jobs", f"https://www.google.com/search?q={k}+jobs+in+{L}&ibp=htl;jobs", "Aggregates many portals")]
    if cc == "in":
        c = slug(city) if city else ""
        out += [("Naukri", f"https://www.naukri.com/{slug(role)}-jobs" + (f"-in-{c}" if c else ""), "India's biggest portal"),
                ("Internshala Jobs", f"https://internshala.com/jobs/{slug(role)}-jobs" + (f"-in-{c}" if c else "") + "/", "Fresher / early-career jobs"),
                ("Internshala Internships", f"https://internshala.com/internships/{slug(role)}-internship" + (f"-in-{c}" if c else "") + "/", "Internships"),
                ("Foundit (Monster)", f"https://www.foundit.in/srp/results?query={k}&locations={L}", "Mid/senior roles"),
                ("Shine", f"https://www.shine.com/job-search/{slug(role)}-jobs" + (f"-in-{c}" if c else ""), "Large Indian portal"),
                ("TimesJobs", f"https://www.timesjobs.com/candidate/job-search.html?txtKeywords={k}&txtLocation={L}", "Classic portal"),
                ("Cutshort", f"https://cutshort.io/jobs?q={k}", "Startups / tech"),
                ("Wellfound", f"https://wellfound.com/role/l/{slug(role)}/{slug(city or 'india')}", "Startup jobs")]
    else:
        out.append(("Wellfound", f"https://wellfound.com/role/{slug(role)}", "Startup jobs"))
    return out
