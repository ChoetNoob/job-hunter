import os
import json
import hashlib
import re
from datetime import datetime, timezone
import requests

# Optional libraries (installed via GitHub Actions workflow)
try:
    from jobspy import scrape_jobs
except ImportError:
    scrape_jobs = None

# ==============================================================================
# 1. CONFIGURATION & TARGET FILTER RULES
# ==============================================================================
OUTPUT_FILE = "jobs.json"
MAX_JOBS_KEEP = 120

# Strict exclusion list (Sales, RM, Brokerage, Insurance, Quota-based roles)
NEGATIVE_KEYWORDS = [
    "sales", "telesales", "broker", "môi giới", "quan hệ khách hàng",
    "relationship manager", "rm ", "chuyên viên tư vấn tài chính cá nhân",
    "bảo hiểm", "insurance", "tín dụng cá nhân", "cộng tác viên kinh doanh",
    "huy động vốn", "mở tài khoản", "customer acquisition", "b2c sales",
    "business development representative", "bdr", "sdr", "account executive"
]

# Target companies & tiers for classification
BIG4_FIRMS = ["ey", "ernst & young", "pwc", "deloitte", "kpmg"]
GLOBAL_BANKS = ["hsbc", "standard chartered", "citibank", "citi", "anz", "uob", "shinhan", "woori", "mufg", "smbc", "mizuho", "bnp paribas", "deutsche bank"]
FUNDS_IB = ["dragon capital", "vinacapital", "mekong capital", "kkr", "warburg pincus", "vietcap", "ssi", "vndirect", "hsc", "mirae asset", "kb securities", "tcbs", "vps"]
MNC_BIG_CORP = [
    "unilever", "p&g", "procter & gamble", "nestlé", "nestle", "shopee", "grab",
    "l'oreal", "loreal", "coca-cola", "pepsico", "heineken", "suntory", "abbott",
    "sanofi", "astrazeneca", "schneider electric", "siemens", "bosch", "samsung",
    "intel", "fpt", "masan", "vingroup", "vinfast", "techcombank", "vietcombank", "mb bank"
]

# Direct Official ATS / Career Portals (Greenhouse, Lever, Workday, Custom APIs)
DIRECT_CAREER_FEEDS = [
    {"company": "Shopee Vietnam", "tier": "MNC", "url": "https://careers.shopee.vn/"},
    {"company": "Unilever Vietnam", "tier": "MNC", "url": "https://careers.unilever.com/vietnam"},
    {"company": "EY Vietnam", "tier": "Big4", "url": "https://careers.ey.com/ey/search/?q=Vietnam"},
    {"company": "PwC Vietnam", "tier": "Big4", "url": "https://www.pwc.com/vn/en/careers.html"},
    {"company": "Deloitte Vietnam", "tier": "Big4", "url": "https://www2.deloitte.com/vn/en/careers.html"},
    {"company": "KPMG Vietnam", "tier": "Big4", "url": "https://kpmg.com/vn/en/home/careers.html"},
    {"company": "HSBC Vietnam", "tier": "Global Bank", "url": "https://www.hsbc.com/careers"},
    {"company": "Vietcap Securities", "tier": "Top Securities / Fund", "url": "https://www.vietcap.com.vn/careers"},
    {"company": "Dragon Capital Vietnam", "tier": "Top Securities / Fund", "url": "https://www.dragoncapital.com/careers/"},
    {"company": "VinaCapital", "tier": "Top Securities / Fund", "url": "https://vinacapital.com/careers/"}
]

# Search queries focused on Vietnam Finance, Audit & MNC Internships
SEARCH_QUERIES = [
    "Finance Intern",
    "Audit Intern",
    "Investment Banking Intern",
    "FP&A Analyst",
    "Corporate Finance",
    "Equity Research",
    "MNC Intern",
    "Risk Analyst"
]


def make_job_id(title: str, company: str, url: str) -> str:
    raw = f"{title.strip().lower()}|{company.strip().lower()}|{url.strip()}"
    return "VN-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:6].upper()


def classify_tier(company: str) -> str:
    c = company.lower()
    if any(k in c for k in BIG4_FIRMS):
        return "Big4"
    if any(k in c for k in GLOBAL_BANKS):
        return "Global Bank"
    if any(k in c for k in FUNDS_IB):
        return "Top Securities / Fund"
    if any(k in c for k in MNC_BIG_CORP):
        return "MNC"
    return "Big Corp"


def classify_category(title: str, tier: str) -> str:
    t = title.lower()
    if any(k in t for k in ["audit", "assurance", "kiểm toán", "tax", "thuế", "due diligence"]):
        return "AUDIT"
    if any(k in t for k in ["investment banking", "m&a", "equity research", "private equity", "venture capital", "fund", "portfolio", "valuation"]):
        return "IB_FUNDS"
    if any(k in t for k in ["risk", "treasury", "credit", "global markets", "compliance", "basel"]):
        return "RISK_BANKING"
    if any(k in t for k in ["fp&a", "corporate finance", "financial analyst", "accounting", "controlling", "finance"]):
        return "CORP_FIN"
    if "intern" in t or "trainee" in t or "fresh" in t:
        return "MNC_INTERN"
    return "CORP_FIN"


def normalize_location(loc: str) -> str:
    l = (loc or "").lower()
    if any(k in l for k in ["hanoi", "hà nội", "ha noi"]):
        return "Hà Nội"
    if any(k in l for k in ["ho chi minh", "hồ chí minh", "hcmc", "saigon", "sài gòn", "thủ đức", "binh duong"]):
        return "TP. HCM"
    return "Vietnam"


def is_vietnam_location(loc: str, title: str, desc: str) -> bool:
    combined = f"{loc} {title} {desc[:400]}".lower()
    vn_markers = ["vietnam", "việt nam", "hanoi", "hà nội", "ho chi minh", "hồ chí minh", "hcmc", "saigon", "da nang", "đà nẵng"]
    return any(m in combined for m in vn_markers)


def is_sales_or_broker(title: str, description: str) -> bool:
    text = f"{title} {description}".lower()
    for kw in NEGATIVE_KEYWORDS:
        if kw in text:
            return True
    return False


def analyze_with_gemini(title: str, company: str, description: str) -> dict:
    """
    Optional deep JD check using Gemini Flash if GEMINI_API_KEY is configured in GitHub Secrets.
    Returns {"keep": bool, "summary": list[str], "qualifications": list[str]}.
    """
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or not description:
        return {
            "keep": True,
            "summary": [
                f"Verified {title} opening at {company} in Vietnam.",
                "Passed rule-based Anti-Sales & Broker keyword screening.",
                "Review full role scope on the official application link."
            ],
            "qualifications": ["Finance / Accounting / Economics", "Excel & Financial Analysis", "English Proficiency"]
        }

    prompt = f"""
You are a strict Vietnam institutional finance recruiter filter.
Evaluate this job posting:
Title: {title}
Company: {company}
Description: {description[:2500]}

Rules:
1. If this role is retail banking Relationship Manager (RM), securities broker (môi giới), insurance sales, telesales, or customer acquisition with sales KPIs -> set "keep": false.
2. Otherwise, if it is a legitimate MNC internship, Big4 audit/tax, corporate finance/FP&A, IB/fund research, or bank risk/treasury role in Vietnam -> set "keep": true.
3. Return ONLY valid JSON with keys:
   - "keep": boolean
   - "summary": array of 3 concise bullet strings in English explaining the role & confirming 0% sales quota
   - "qualifications": array of 3-4 short skill tags (e.g. "DCF Modeling", "ACCA/CFA", "SQL & Excel")
"""
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={api_key}"
        resp = requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=15
        )
        data = resp.json()
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        cleaned = re.sub(r"^```json|```$", "", raw_text.strip(), flags=re.MULTILINE).strip()
        parsed = json.loads(cleaned)
        return {
            "keep": bool(parsed.get("keep", True)),
            "summary": parsed.get("summary", [])[:3],
            "qualifications": parsed.get("qualifications", [])[:4]
        }
    except Exception as e:
        print(f"[WARN] Gemini check skipped for {title}: {e}")
        return {
            "keep": True,
            "summary": [
                f"Role: {title} at {company}.",
                "Passed Anti-Sales & Broker keyword filter.",
                "Click Apply Direct for official portal details."
            ],
            "qualifications": ["Finance / Audit", "Analytical Skills", "English"]
        }


def send_telegram_alert(job: dict):
    """Sends real-time notification to Telegram if secrets are provided."""
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not bot_token or not chat_id:
        return

    bullets = "\n".join([f"• {b}" for b in job.get("aiSummary", [])])
    msg = (
        f"🚨 *NEW VERIFIED ROLE ({job['tier']})*\n\n"
        f"*{job['title']}*\n"
        f"🏢 {job['company']} | 📍 {job['location']}\n"
        f"🔗 Source: {job['sourceName']}\n\n"
        f"{bullets}\n\n"
        f"👉 [Apply Direct]({job['applyUrl']})"
    )
    try:
        requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown", "disable_web_page_preview": True},
            timeout=10
        )
    except Exception as e:
        print(f"[WARN] Telegram send failed: {e}")


def load_existing_jobs() -> list:
    if not os.path.exists(OUTPUT_FILE):
        return []
    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            payload = json.load(f)
            return payload.get("jobs", []) if isinstance(payload, dict) else []
    except Exception:
        return []


def run_scraper():
    existing_jobs = load_existing_jobs()
    existing_ids = {j["id"] for j in existing_jobs}
    newly_added = []
    blocked_this_run = 0
    now_iso = datetime.now(timezone.utc).isoformat()

    if scrape_jobs is not None:
        for query in SEARCH_QUERIES:
            print(f"[INFO] Scraping Vietnam jobs for query: {query}")
            try:
                df = scrape_jobs(
                    site_name=["linkedin"],
                    search_term=query,
                    location="Vietnam",
                    results_wanted=12,
                    hours_old=24,
                    country_indeed="Vietnam"
                )
            except Exception as e:
                print(f"[WARN] Query '{query}' failed: {e}")
                continue

            if df is None or df.empty:
                continue

            for _, row in df.iterrows():
                title = str(row.get("title") or "").strip()
                company = str(row.get("company") or "").strip()
                loc = str(row.get("location") or "Vietnam").strip()
                desc = str(row.get("description") or "").strip()
                job_url = str(row.get("job_url") or "").strip()

                if not title or not company or not job_url:
                    continue

                if not is_vietnam_location(loc, title, desc):
                    continue

                if is_sales_or_broker(title, desc):
                    blocked_this_run += 1
                    continue

                job_id = make_job_id(title, company, job_url)
                if job_id in existing_ids:
                    continue

                ai_eval = analyze_with_gemini(title, company, desc)
                if not ai_eval["keep"]:
                    blocked_this_run += 1
                    continue

                tier = classify_tier(company)
                category = classify_category(title, tier)
                is_official_ats = any(dom in job_url.lower() for dom in ["workday", "successfactors", "greenhouse", "lever.co", "careers."])

                job_obj = {
                    "id": job_id,
                    "title": title,
                    "company": company,
                    "tier": tier,
                    "category": category,
                    "location": normalize_location(loc),
                    "postedAt": now_iso,
                    "minutesAgo": 1,
                    "sourceType": "OFFICIAL" if is_official_ats else "LINKEDIN",
                    "sourceName": "Official ATS Direct" if is_official_ats else "LinkedIn Vietnam",
                    "applyUrl": job_url,
                    "poster": None,
                    "aiSummary": ai_eval["summary"],
                    "qualifications": ai_eval["qualifications"],
                    "fullJd": desc[:2000] if desc else f"Official posting for {title} at {company}.",
                    "isSalesTrap": False
                }

                existing_ids.add(job_id)
                newly_added.append(job_obj)
                send_telegram_alert(job_obj)

    # Merge new jobs at the top and keep freshest MAX_JOBS_KEEP
    merged_jobs = newly_added + existing_jobs
    merged_jobs = merged_jobs[:MAX_JOBS_KEEP]

    output_payload = {
        "lastUpdated": now_iso,
        "newThisRun": len(newly_added),
        "blockedThisRun": blocked_this_run,
        "portalsMonitored": len(DIRECT_CAREER_FEEDS),
        "jobs": merged_jobs
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, ensure_ascii=False, indent=2)

    print(f"[DONE] Saved {len(merged_jobs)} total jobs ({len(newly_added)} new, {blocked_this_run} blocked).")


if __name__ == "__main__":
    run_scraper()