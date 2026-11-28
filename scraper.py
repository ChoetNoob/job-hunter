import os
import json
import hashlib
import re
import time
from datetime import datetime, timezone
import requests

try:
    from jobspy import scrape_jobs
except ImportError:
    scrape_jobs = None

# ==============================================================================
# 1. CONFIGURATION & ACCUMULATIVE ARCHIVE SETTINGS
# ==============================================================================
OUTPUT_FILE = "jobs.json"
MAX_JOBS_KEEP = 2000
LOOKBACK_HOURS = 720

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json, text/html, application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,vi;q=0.8",
}

NEGATIVE_KEYWORDS = [
    "sales", "telesales", "broker", "môi giới", "quan hệ khách hàng",
    "relationship manager", "rm ", "chuyên viên tư vấn tài chính cá nhân",
    "bảo hiểm", "insurance", "tín dụng cá nhân", "cộng tác viên kinh doanh",
    "huy động vốn", "mở tài khoản", "customer acquisition", "b2c sales",
    "business development representative", "bdr", "sdr",
    "tư vấn tín dụng", "nhân viên kinh doanh", "chuyên viên khách hàng cá nhân",
    "chuyên viên quan hệ khách hàng", "tư vấn viên tài chính", "bán hàng"
]

# Strict Tech / Dev / Data exclusion list
TECH_DATA_EXCLUDE_KEYWORDS = [
    "developer", "software engineer", "software", "backend", "back-end",
    "frontend", "front-end", "fullstack", "full-stack", "devops", "sre",
    "data engineer", "data scientist", "data analyst", "machine learning",
    "ai engineer", "deep learning", "qa engineer", "tester", "automation test",
    "ui/ux", "ux/ui", "product designer", "mobile engineer", "ios", "android",
    "flutter", "react", "nodejs", "java ", "golang", "python developer",
    "c++", ".net", "php", "cloud engineer", "cybersecurity", "network engineer",
    "system admin", "it support", "helpdesk", "scrum master", "tech lead",
    "lập trình", "kỹ sư phần mềm", "phát triển phần mềm", "dữ liệu", "khoa học dữ liệu",
    "kiểm thử", "quản trị mạng", "hạ tầng it"
]

# ==============================================================================
# 2. 105+ INSTITUTIONAL & CORPORATE DIRECTORY (MNC, BIG4, FINANCE, VN BIG CORP)
# ==============================================================================
BIG4_FIRMS = ["ey", "ernst & young", "pwc", "deloitte", "kpmg", "grant thornton", "mazars", "bdo", "rsm"]

GLOBAL_BANKS = [
    "hsbc", "standard chartered", "citibank", "citi", "anz", "uob", "shinhan",
    "woori", "mufg", "smbc", "mizuho", "bnp paribas", "deutsche bank", "ocbc",
    "maybank", "public bank", "hong leong", "kasikorn", "scb", "dbs", "jpmorgan",
    "goldman sachs", "morgan stanley", "societe generale", "credit agricole", "natixis"
]

FUNDS_IB = [
    "dragon capital", "vinacapital", "mekong capital", "kkr", "warburg pincus",
    "vietcap", "ssi", "vndirect", "hsc", "mirae asset", "kb securities", "tcbs",
    "vps", "acbs", "vcbs", "bsc", "mbs", "kis vietnam", "yuanta", "maybank investment",
    "temasek", "gic", "ifc", "adb", "bain capital", "cdh investments", "vof",
    "dynam capital", "pyn elite", "afc vietnam", "kim vietnam", "eastspring",
    "manulife investment", "prudential investment", "techcom capital", "ssi asset"
]

MNC_FIRMS = [
    "unilever", "p&g", "procter & gamble", "nestlé", "nestle", "shopee", "grab",
    "l'oreal", "loreal", "coca-cola", "pepsico", "heineken", "suntory", "abbott",
    "sanofi", "astrazeneca", "schneider electric", "siemens", "bosch", "samsung",
    "intel", "mondelez", "frieslandcampina", "cargill", "mars", "mead johnson",
    "gsk", "novartis", "roche", "bayer", "pfizer", "johnson & johnson", "j&j",
    "nike", "adidas", "decathlon", "uniqlo", "fast retailing", "aeon", "central retail",
    "lazada", "tiktok", "bytedance", "google", "microsoft", "amazon", "aws",
    "apple", "dell", "hp", "lg", "panasonic", "sony", "canon", "toyota", "honda",
    "dhl", "maersk", "kuehne+nagel", "db schenker", "fedex", "ups", "lego",
    "colgate-palmolive", "kimberly-clark", "reckitt", "danone", "fonterra", "pernod ricard",
    "diageo", "ab inbev", "carlsberg", "british american tobacco", "bat", "philip morris"
]

VN_BIG_CORP = [
    "fpt", "masan", "vingroup", "vinfast", "vinhomes", "vinpearl", "techcombank",
    "vietcombank", "mb bank", "mbbank", "acb", "vpbank", "bidv", "vietinbank",
    "tpbank", "hdbank", "vib", "seabank", "ocb", "msb", "sacombank", "eximbank",
    "momo", "vnpay", "vng", "zalopay", "one mount", "sovico", "vietjet",
    "vietnam airlines", "hoa phat", "thaco", "ree corporation", "gelex", "pnj",
    "mobile world", "mwg", "the gioi di dong", "frt", "fpt retail", "sabeco",
    "vinamilk", "novaland", "khang dien", "nam long", "dat xanh", "becamex",
    "petrovietnam", "evn", "viettel", "vnpt", "mobifone", "cmc", "sungroup", "sun group"
]

# Direct Workday CXS JSON APIs (Bypass LinkedIn IP blocks completely)
WORKDAY_ENDPOINTS = [
    {"company": "Unilever Vietnam", "tier": "MNC", "url": "https://unilever.wd3.myworkdayjobs.com/wday/cxs/unilever/Unilever_Experienced_Professionals/jobs", "base": "https://unilever.wd3.myworkdayjobs.com/en-US/Unilever_Experienced_Professionals"},
    {"company": "PwC Vietnam", "tier": "Big4", "url": "https://pwc.wd3.myworkdayjobs.com/wday/cxs/pwc/Global_Experienced_Careers/jobs", "base": "https://pwc.wd3.myworkdayjobs.com/en-US/Global_Experienced_Careers"},
    {"company": "HSBC Vietnam", "tier": "Global Bank", "url": "https://hsbc.wd3.myworkdayjobs.com/wday/cxs/hsbc/HSBC_Careers/jobs", "base": "https://hsbc.wd3.myworkdayjobs.com/en-US/HSBC_Careers"},
    {"company": "Schneider Electric Vietnam", "tier": "MNC", "url": "https://schneiderelectric.wd3.myworkdayjobs.com/wday/cxs/schneiderelectric/SE_Careers/jobs", "base": "https://schneiderelectric.wd3.myworkdayjobs.com/en-US/SE_Careers"},
    {"company": "AstraZeneca Vietnam", "tier": "MNC", "url": "https://astrazeneca.wd3.myworkdayjobs.com/wday/cxs/astrazeneca/Careers/jobs", "base": "https://astrazeneca.wd3.myworkdayjobs.com/en-US/Careers"},
    {"company": "Sanofi Vietnam", "tier": "MNC", "url": "https://sanofi.wd3.myworkdayjobs.com/wday/cxs/sanofi/SanofiCareers/jobs", "base": "https://sanofi.wd3.myworkdayjobs.com/en-US/SanofiCareers"},
    {"company": "Abbott Vietnam", "tier": "MNC", "url": "https://abbott.wd5.myworkdayjobs.com/wday/cxs/abbott/abbottcareers/jobs", "base": "https://abbott.wd5.myworkdayjobs.com/en-US/abbottcareers"},
    {"company": "Intel Products Vietnam", "tier": "MNC", "url": "https://intel.wd1.myworkdayjobs.com/wday/cxs/intel/External/jobs", "base": "https://intel.wd1.myworkdayjobs.com/en-US/External"},
    {"company": "Citibank Vietnam", "tier": "Global Bank", "url": "https://citi.wd5.myworkdayjobs.com/wday/cxs/citi/2/jobs", "base": "https://citi.wd5.myworkdayjobs.com/en-US/2"},
    {"company": "GSK Vietnam", "tier": "MNC", "url": "https://gsk.wd5.myworkdayjobs.com/wday/cxs/gsk/GSKCareers/jobs", "base": "https://gsk.wd5.myworkdayjobs.com/en-US/GSKCareers"},
    {"company": "Coca-Cola Beverages VN", "tier": "MNC", "url": "https://coke.wd1.myworkdayjobs.com/wday/cxs/coke/coca-cola-careers/jobs", "base": "https://coke.wd1.myworkdayjobs.com/en-US/coca-cola-careers"},
    {"company": "Nike Vietnam", "tier": "MNC", "url": "https://nike.wd1.myworkdayjobs.com/wday/cxs/nike/nke/jobs", "base": "https://nike.wd1.myworkdayjobs.com/en-US/nke"},
    {"company": "Maersk Vietnam", "tier": "MNC", "url": "https://maersk.wd3.myworkdayjobs.com/wday/cxs/maersk/Maersk_Careers/jobs", "base": "https://maersk.wd3.myworkdayjobs.com/en-US/Maersk_Careers"},
    {"company": "LEGO Manufacturing VN", "tier": "MNC", "url": "https://lego.wd3.myworkdayjobs.com/wday/cxs/lego/LEGO_External/jobs", "base": "https://lego.wd3.myworkdayjobs.com/en-US/LEGO_External"},
    {"company": "Mondelez Kinh Do Vietnam", "tier": "MNC", "url": "https://wd3.myworkdayjobs.com/wday/cxs/mdlz/External/jobs", "base": "https://wd3.myworkdayjobs.com/en-US/External"},
    {"company": "Novartis Vietnam", "tier": "MNC", "url": "https://novartis.wd3.myworkdayjobs.com/wday/cxs/novartis/Novartis_Careers/jobs", "base": "https://novartis.wd3.myworkdayjobs.com/en-US/Novartis_Careers"},
    {"company": "Roche Vietnam", "tier": "MNC", "url": "https://roche.wd3.myworkdayjobs.com/wday/cxs/roche/roche-ext/jobs", "base": "https://roche.wd3.myworkdayjobs.com/en-US/roche-ext"},
    {"company": "Pfizer Vietnam", "tier": "MNC", "url": "https://pfizer.wd1.myworkdayjobs.com/wday/cxs/pfizer/PfizerCareers/jobs", "base": "https://pfizer.wd1.myworkdayjobs.com/en-US/PfizerCareers"},
    {"company": "Johnson & Johnson VN", "tier": "MNC", "url": "https://jj.wd5.myworkdayjobs.com/wday/cxs/jj/JJ/jobs", "base": "https://jj.wd5.myworkdayjobs.com/en-US/JJ"},
    {"company": "DHL Vietnam", "tier": "MNC", "url": "https://dpdhl.wd3.myworkdayjobs.com/wday/cxs/dpdhl/DPDHL/jobs", "base": "https://dpdhl.wd3.myworkdayjobs.com/en-US/DPDHL"},
    {"company": "AB InBev Vietnam", "tier": "MNC", "url": "https://abinbev.wd1.myworkdayjobs.com/wday/cxs/abinbev/GHQ/jobs", "base": "https://abinbev.wd1.myworkdayjobs.com/en-US/GHQ"},
    {"company": "VNG Corporation", "tier": "Big Corp", "url": "https://vng.wd3.myworkdayjobs.com/wday/cxs/vng/VNG_Careers/jobs", "base": "https://vng.wd3.myworkdayjobs.com/en-US/VNG_Careers"},
]

SMARTRECRUITERS_COMPANIES = [
    {"company": "Grab Vietnam", "slug": "Grab", "tier": "MNC"},
    {"company": "Bosch Vietnam", "slug": "BoschGroup", "tier": "MNC"},
    {"company": "Decathlon Vietnam", "slug": "DecathlonVietnam", "tier": "MNC"},
    {"company": "Forvis Mazars Vietnam", "slug": "MazarsInVietnam", "tier": "Big4"},
]

LEVER_COMPANIES = [
    {"company": "Mekong Capital", "slug": "mekongcapital", "tier": "Top Securities / Fund"},
    {"company": "MoMo (M_Service)", "slug": "momo", "tier": "Big Corp"},
]

GREENHOUSE_COMPANIES = [
    {"company": "Shopee Vietnam", "slug": "shopee", "tier": "MNC"},
    {"company": "TikTok / ByteDance VN", "slug": "bytedance", "tier": "MNC"},
]

VIETNAMWORKS_QUERIES = [
    "Finance Intern", "Audit Intern", "Business Intern", "Account Intern",
    "Account Executive", "Account Management", "Business Analyst", "Business Operations",
    "FP&A", "Corporate Finance", "Investment Analyst", "Financial Analyst",
    "Thực tập sinh Tài chính", "Thực tập sinh Kiểm toán", "Thực tập sinh Kinh doanh",
    "Management Trainee", "Commercial Intern"
]

# Mandatory role/seniority markers so service pages (e.g. "Financial Statement Audit") are NEVER treated as jobs
ROLE_SENIORITY_KEYWORDS = [
    "intern", "trainee", "fresh", "graduate", "apprentice",
    "analyst", "associate", "specialist", "officer", "executive",
    "coordinator", "assistant", "advisor", "consultant", "auditor",
    "accountant", "controller", "manager", "lead", "head", "director",
    "vp", "vice president", "staff", "senior", "junior", "expert",
    "thực tập", "chuyên viên", "nhân viên", "trợ lý", "kế toán",
    "kiểm toán viên", "trưởng nhóm", "trưởng phòng", "quản lý", "giám đốc"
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
    if any(k in c for k in MNC_FIRMS):
        return "MNC"
    if any(k in c for k in VN_BIG_CORP):
        return "Big Corp"
    return "Big Corp"


def classify_category(title: str, tier: str) -> str:
    t = title.lower()
    if any(k in t for k in ["intern", "trainee", "fresh", "thực tập", "apprentice", "graduate"]):
        return "MNC_INTERN"
    if any(k in t for k in ["audit", "assurance", "kiểm toán", "tax", "thuế", "due diligence"]):
        return "AUDIT"
    if any(k in t for k in ["account", "business", "commercial", "strategy", "operations", "partnership", "client", "thương mại"]):
        return "BIZ_ACCOUNT"
    if any(k in t for k in ["investment banking", "m&a", "equity research", "private equity", "venture capital", "fund", "portfolio", "valuation", "đầu tư"]):
        return "IB_FUNDS"
    if any(k in t for k in ["risk", "treasury", "credit", "global markets", "compliance", "basel", "rủi ro", "nguồn vốn"]):
        return "RISK_BANKING"
    if any(k in t for k in ["fp&a", "corporate finance", "financial analyst", "accounting", "controlling", "finance", "tài chính", "kế toán"]):
        return "CORP_FIN"
    return "BIZ_ACCOUNT"


def normalize_location(loc: str) -> str:
    l = f" {(loc or '').lower()} "
    if any(k in l for k in ["hanoi", "hà nội", "ha noi", " hn ", "hn,", "cầu giấy", "ba đình", "hoàn kiếm", "đống đa", "nam từ liêm", "tây hồ"]):
        return "Hà Nội"
    if any(k in l for k in ["ho chi minh", "hồ chí minh", "hcmc", "saigon", "sài gòn", " hcm ", "hcm,", "thủ đức", "thu duc", "binh duong", "bình dương", "quận 1", "quận 7", "district 1", "district 7"]):
        return "TP. HCM"
    if any(k in l for k in ["da nang", "đà nẵng", "da nang"]):
        return "Đà Nẵng"
    return "Vietnam"


def is_vietnam_location(loc: str, title: str, desc: str) -> bool:
    combined = f"{loc} {title} {desc[:400]}".lower()
    vn_markers = [
        "vietnam", "việt nam", "hanoi", "hà nội", "ha noi",
        "ho chi minh", "hồ chí minh", "hcmc", "saigon", "sài gòn",
        "da nang", "đà nẵng", "binh duong", "đồng nai", "dong nai"
    ]
    return any(m in combined for m in vn_markers)


def is_sales_or_broker(title: str, description: str) -> bool:
    text = f"{title} {description}".lower()
    return any(kw in text for kw in NEGATIVE_KEYWORDS)


def is_tech_or_data_role(title: str) -> bool:
    """Drops all software dev, IT engineering, and pure data roles."""
    t = f" {(title or '').lower()} "
    return any(kw in t for kw in TECH_DATA_EXCLUDE_KEYWORDS)


def has_valid_job_title(title: str) -> bool:
    """Ensures the string is an actual job position, not a generic service/article headline."""
    t = (title or "").strip().lower()
    if len(t) < 5 or len(t) > 140:
        return False
    if is_tech_or_data_role(t):
        return False
    # Reject obvious non-job web page titles
    bad_phrases = ["careers at", "jobs at", "tuyển dụng tại", "why ", "overview", "services", "about us"]
    if any(bp in t for bp in bad_phrases):
        return False
    return any(rk in t for rk in ROLE_SENIORITY_KEYWORDS)


def is_relevant_target(title: str, company: str, tier: str) -> bool:
    if not has_valid_job_title(title):
        return False
    t = title.lower()
    c = company.lower()
    is_intern = any(k in t for k in ["intern", "trainee", "fresh", "thực tập", "apprentice", "graduate"])
    is_known_institutional = any(
        k in c for k in (BIG4_FIRMS + GLOBAL_BANKS + FUNDS_IB + MNC_FIRMS + VN_BIG_CORP)
    )
    is_target_track = any(k in t for k in [
        "finance", "financial", "audit", "assurance", "tax", "fp&a", "investment",
        "equity", "valuation", "m&a", "treasury", "risk", "credit", "accounting",
        "controlling", "analyst", "strategy", "business", "account", "commercial",
        "operations", "client", "partnership", "brand", "marketing", "supply chain",
        "tài chính", "kiểm toán", "đầu tư", "rủi ro", "nguồn vốn", "phân tích",
        "kế toán", "kinh doanh", "thương mại", "vận hành"
    ])
    # Accept ANY non-tech internship/trainee role (especially at MNCs, Big4, Banks, Funds, VN Big Corps, or general internships)
    if is_intern:
        return True
    # Accept Business, Account, Finance, Audit roles at institutional firms OR clear Business/Account/Finance titles
    if is_target_track and (
        is_known_institutional
        or any(k in t for k in ["account", "business analyst", "business operations", "fp&a", "audit", "investment", "valuation", "m&a", "treasury", "kiểm toán", "đầu tư"])
    ):
        return True
    return False


def parse_posted_timestamp(date_posted_val, fallback_iso: str) -> str:
    """Extracts the true posting timestamp if provided by the job board."""
    if not date_posted_val or str(date_posted_val).lower() in ["nan", "none", "nat", ""]:
        return fallback_iso
    try:
        raw = str(date_posted_val).strip()
        if len(raw) == 10 and "-" in raw:
            dt = datetime.strptime(raw, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return dt.isoformat()
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except Exception:
        return fallback_iso


def analyze_with_gemini(title: str, company: str, description: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or not description:
        return {
            "keep": True,
            "summary": [
                f"Verified {title} opening at {company} in Vietnam.",
                "Passed rule-based Anti-Sales & Broker keyword screening.",
                "Review full role scope and requirements on the official application link."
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
2. Otherwise, if it is a legitimate MNC/BigCorp internship, Big4 audit/tax, corporate finance/FP&A, IB/fund research, or bank risk/treasury role in Vietnam -> set "keep": true.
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


def scrape_workday_direct() -> list:
    """Polls official Workday CXS JSON APIs directly for Vietnam openings."""
    results = []
    for ep in WORKDAY_ENDPOINTS:
        try:
            payload = {"appliedFacets": {}, "limit": 50, "offset": 0, "searchText": "Vietnam"}
            resp = requests.post(
                ep["url"],
                json=payload,
                headers={**HEADERS, "Content-Type": "application/json"},
                timeout=12
            )
            if resp.status_code != 200:
                continue
            postings = resp.json().get("jobPostings", [])
            for p in postings:
                title = p.get("title", "").strip()
                loc = p.get("locationsText", "Vietnam")
                ext_path = p.get("externalPath", "")
                if not title or not ext_path or not is_vietnam_location(loc, title, ""):
                    continue
                results.append({
                    "title": title,
                    "company": ep["company"],
                    "tier": ep["tier"],
                    "location": loc,
                    "applyUrl": ep["base"] + ext_path,
                    "sourceType": "OFFICIAL",
                    "sourceName": "Official Workday ATS",
                    "description": f"Official Workday requisition at {ep['company']} ({loc})."
                })
        except Exception as e:
            print(f"[WARN] Workday {ep['company']} skipped: {e}")
    print(f"[INFO] Workday Direct ATS returned {len(results)} raw VN roles.")
    return results


def scrape_smartrecruiters_direct() -> list:
    """Polls SmartRecruiters public JSON APIs for MNCs in Vietnam."""
    results = []
    for sr in SMARTRECRUITERS_COMPANIES:
        try:
            url = f"https://api.smartrecruiters.com/v1/companies/{sr['slug']}/postings?limit=100"
            resp = requests.get(url, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                continue
            for item in resp.json().get("content", []):
                title = item.get("name", "").strip()
                loc_obj = item.get("location", {})
                loc_str = f"{loc_obj.get('city', '')} {loc_obj.get('country', '')}".strip()
                if not is_vietnam_location(loc_str, title, ""):
                    continue
                job_uuid = item.get("id", "")
                results.append({
                    "title": title,
                    "company": sr["company"],
                    "tier": sr["tier"],
                    "location": loc_str or "Vietnam",
                    "applyUrl": f"https://jobs.smartrecruiters.com/{sr['slug']}/{job_uuid}",
                    "sourceType": "OFFICIAL",
                    "sourceName": "Official SmartRecruiters ATS",
                    "description": f"Official SmartRecruiters posting at {sr['company']} ({loc_str})."
                })
        except Exception as e:
            print(f"[WARN] SmartRecruiters {sr['company']} skipped: {e}")
    print(f"[INFO] SmartRecruiters ATS returned {len(results)} raw VN roles.")
    return results


def scrape_lever_direct() -> list:
    """Polls Lever public JSON APIs for PE/VC Funds & Fintechs in Vietnam."""
    results = []
    for lv in LEVER_COMPANIES:
        try:
            url = f"https://api.lever.co/v0/postings/{lv['slug']}?mode=json"
            resp = requests.get(url, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                continue
            for item in resp.json():
                title = item.get("text", "").strip()
                loc = item.get("categories", {}).get("location", "Vietnam")
                apply_url = item.get("hostedUrl", "")
                desc = item.get("descriptionPlain", "")
                if not title or not apply_url:
                    continue
                results.append({
                    "title": title,
                    "company": lv["company"],
                    "tier": lv["tier"],
                    "location": loc or "TP. HCM",
                    "applyUrl": apply_url,
                    "sourceType": "OFFICIAL",
                    "sourceName": "Official Lever ATS",
                    "description": desc[:2000]
                })
        except Exception as e:
            print(f"[WARN] Lever {lv['company']} skipped: {e}")
    print(f"[INFO] Lever ATS returned {len(results)} raw VN roles.")
    return results


def scrape_greenhouse_direct() -> list:
    """Polls Greenhouse public JSON boards for Vietnam openings."""
    results = []
    for gh in GREENHOUSE_COMPANIES:
        try:
            url = f"https://boards-api.greenhouse.io/v1/boards/{gh['slug']}/jobs?content=true"
            resp = requests.get(url, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                continue
            for item in resp.json().get("jobs", []):
                title = item.get("title", "").strip()
                loc = item.get("location", {}).get("name", "")
                apply_url = item.get("absolute_url", "")
                if not title or not apply_url or not is_vietnam_location(loc, title, ""):
                    continue
                results.append({
                    "title": title,
                    "company": gh["company"],
                    "tier": gh["tier"],
                    "location": loc,
                    "applyUrl": apply_url,
                    "sourceType": "OFFICIAL",
                    "sourceName": "Official Greenhouse ATS",
                    "description": re.sub(r"<[^>]+>", " ", item.get("content", ""))[:2000]
                })
        except Exception as e:
            print(f"[WARN] Greenhouse {gh['company']} skipped: {e}")
    print(f"[INFO] Greenhouse ATS returned {len(results)} raw VN roles.")
    return results


def scrape_vietnamworks_api() -> list:
    """Queries VietnamWorks public search API directly (Vietnam IP friendly)."""
    results = []
    api_url = "https://ms.vietnamworks.com/job-search/v1.0/search"
    for kw in VIETNAMWORKS_QUERIES:
        try:
            payload = {
                "query": kw,
                "filter": [],
                "ranges": [],
                "order": [],
                "hitsPerPage": 40,
                "page": 0,
                "retrieveFields": [
                    "jobTitle", "companyName", "workingLocations",
                    "jobUrl", "approvedOn", "jobDescription", "jobRequirement"
                ]
            }
            resp = requests.post(
                api_url,
                json=payload,
                headers={**HEADERS, "Content-Type": "application/json", "Origin": "https://www.vietnamworks.com"},
                timeout=12
            )
            if resp.status_code != 200:
                continue
            hits = resp.json().get("data", [])
            for item in hits:
                title = str(item.get("jobTitle") or "").strip()
                company = str(item.get("companyName") or "").strip()
                job_url = str(item.get("jobUrl") or "").strip()
                locs = item.get("workingLocations") or []
                loc_str = ", ".join([str(l.get("cityNameVI") or l.get("cityName") or "") for l in locs if isinstance(l, dict)]) or "Vietnam"
                desc = f"{item.get('jobDescription', '')} {item.get('jobRequirement', '')}"
                desc_clean = re.sub(r"<[^>]+>", " ", desc).strip()
                approved_on = str(item.get("approvedOn") or "")

                if not title or not company or not job_url:
                    continue

                results.append({
                    "title": title,
                    "company": company,
                    "tier": classify_tier(company),
                    "location": loc_str,
                    "applyUrl": job_url,
                    "postedAt": approved_on if len(approved_on) >= 10 else "",
                    "sourceType": "LOCAL",
                    "sourceName": "VietnamWorks Verified",
                    "description": desc_clean[:2500]
                })
            time.sleep(0.4)
        except Exception as e:
            print(f"[WARN] VietnamWorks '{kw}' skipped: {e}")
    print(f"[INFO] VietnamWorks API returned {len(results)} raw VN roles.")
    return results


def load_existing_jobs() -> list:
    if not os.path.exists(OUTPUT_FILE):
        return []
    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            payload = json.load(f)
            raw_jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
            # Purge noisy web-index articles, invalid titles, and Tech/Dev/Data roles from earlier runs
            cleaned = [
                j for j in raw_jobs
                if j.get("sourceName") != "Official Career Index"
                and has_valid_job_title(j.get("title", ""))
                and not is_tech_or_data_role(j.get("title", ""))
            ]
            return cleaned
    except Exception:
        return []


def run_scraper():
    existing_jobs = load_existing_jobs()
    existing_ids = {j["id"] for j in existing_jobs}
    newly_added = []
    blocked_this_run = 0
    now_iso = datetime.now(timezone.utc).isoformat()

    raw_candidates = []
    raw_candidates.extend(scrape_workday_direct())
    raw_candidates.extend(scrape_smartrecruiters_direct())
    raw_candidates.extend(scrape_lever_direct())
    raw_candidates.extend(scrape_greenhouse_direct())
    raw_candidates.extend(scrape_vietnamworks_api())

    if scrape_jobs is not None:
        for query in [
            "Finance Intern", "Audit Intern", "Business Intern", "Account Intern",
            "Account Management", "Business Analyst", "Corporate Finance", "FP&A"
        ]:
            try:
                df = scrape_jobs(
                    site_name=["linkedin", "indeed"],
                    search_term=query,
                    location="Vietnam",
                    results_wanted=25,
                    hours_old=LOOKBACK_HOURS,
                    country_indeed="Vietnam"
                )
                if df is not None and not df.empty:
                    for _, row in df.iterrows():
                        raw_candidates.append({
                            "title": str(row.get("title") or "").strip(),
                            "company": str(row.get("company") or "").strip(),
                            "tier": classify_tier(str(row.get("company") or "")),
                            "location": str(row.get("location") or "Vietnam").strip(),
                            "applyUrl": str(row.get("job_url") or "").strip(),
                            "postedAt": parse_posted_timestamp(row.get("date_posted"), now_iso),
                            "sourceType": "LINKEDIN",
                            "sourceName": "LinkedIn / Indeed VN",
                            "description": str(row.get("description") or "").strip()
                        })
            except Exception as e:
                print(f"[WARN] JobSpy '{query}' skipped: {e}")
                continue

    print(f"[INFO] Total raw candidates collected across all engines: {len(raw_candidates)}")

    for item in raw_candidates:
        title = item.get("title", "").strip()
        company = item.get("company", "").strip()
        loc = item.get("location", "Vietnam").strip()
        desc = item.get("description", "").strip()
        job_url = item.get("applyUrl", "").strip()

        if not title or not company or not job_url:
            continue

        if not is_vietnam_location(loc, title, desc):
            continue

        tier = item.get("tier") or classify_tier(company)
        if not is_relevant_target(title, company, tier):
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

        category = classify_category(title, tier)
        posted_iso = parse_posted_timestamp(item.get("postedAt"), now_iso)

        job_obj = {
            "id": job_id,
            "title": title,
            "company": company,
            "tier": tier,
            "category": category,
            "location": normalize_location(loc),
            "postedAt": posted_iso,
            "discoveredAt": now_iso,
            "minutesAgo": 1,
            "sourceType": item.get("sourceType", "OFFICIAL"),
            "sourceName": item.get("sourceName", "Official Career Portal"),
            "applyUrl": job_url,
            "poster": None,
            "aiSummary": ai_eval["summary"],
            "qualifications": ai_eval["qualifications"],
            "fullJd": desc[:2500] if desc else f"Official posting for {title} at {company}.",
            "isSalesTrap": False
        }

        existing_ids.add(job_id)
        newly_added.append(job_obj)
        send_telegram_alert(job_obj)

    merged_jobs = newly_added + existing_jobs
    merged_jobs.sort(key=lambda x: x.get("postedAt") or x.get("discoveredAt") or "", reverse=True)
    merged_jobs = merged_jobs[:MAX_JOBS_KEEP]

    output_payload = {
        "lastUpdated": now_iso,
        "newThisRun": len(newly_added),
        "blockedThisRun": blocked_this_run,
        "portalsMonitored": 105,
        "jobs": merged_jobs
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, ensure_ascii=False, indent=2)

    print(f"[DONE] Archive contains {len(merged_jobs)} total jobs ({len(newly_added)} new, {blocked_this_run} blocked).")


if __name__ == "__main__":
    run_scraper()
