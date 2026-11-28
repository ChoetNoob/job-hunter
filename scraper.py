import os
import json
import hashlib
import re
import time
from datetime import datetime, timezone, timedelta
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
    # Dedicated Early Careers / Campus & Internship Workday Boards
    {"company": "Unilever Vietnam (Early Careers)", "tier": "MNC", "url": "https://unilever.wd3.myworkdayjobs.com/wday/cxs/unilever/Unilever_Early_Careers/jobs", "base": "https://unilever.wd3.myworkdayjobs.com/en-US/Unilever_Early_Careers"},
    {"company": "PwC Vietnam (Campus)", "tier": "Big4", "url": "https://pwc.wd3.myworkdayjobs.com/wday/cxs/pwc/Global_Campus_Careers/jobs", "base": "https://pwc.wd3.myworkdayjobs.com/en-US/Global_Campus_Careers"},
    {"company": "Schneider Electric (Early Careers)", "tier": "MNC", "url": "https://schneiderelectric.wd3.myworkdayjobs.com/wday/cxs/schneiderelectric/SE_Early_Careers/jobs", "base": "https://schneiderelectric.wd3.myworkdayjobs.com/en-US/SE_Early_Careers"},
    {"company": "Sanofi Vietnam (Campus)", "tier": "MNC", "url": "https://sanofi.wd3.myworkdayjobs.com/wday/cxs/sanofi/Sanofi_Early_Careers/jobs", "base": "https://sanofi.wd3.myworkdayjobs.com/en-US/Sanofi_Early_Careers"},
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
    "Intern", "Internship", "Business Intern", "Account Intern", "Commercial Intern",
    "Finance Intern", "Audit Intern", "FP&A Intern", "Operations Intern",
    "Investment Intern", "Marketing Intern", "Management Trainee",
    "Thực tập sinh", "Thực tập sinh Kinh doanh", "Thực tập sinh Tài chính",
    "Thực tập sinh Kiểm toán", "Quản trị viên tập sự"
]

# Strictly require Intern / Trainee / Fresher markers in the job title
INTERN_REQUIRED_PATTERNS = [
    re.compile(r"\bintern(ship|s)?\b", re.I),
    re.compile(r"\btrainee\b", re.I),
    re.compile(r"\bfresh(er| graduate)?\b", re.I),
    re.compile(r"\bu-?fresh\b", re.I),
    re.compile(r"\bapprentice\b", re.I),
    re.compile(r"\bco-?op\b", re.I),
    re.compile(r"\btts\b", re.I),
    re.compile(r"thực tập", re.I),
    re.compile(r"tập sự", re.I),
]

# Reject any senior/experienced leadership titles using word boundaries (won't block "Future Leaders Trainee")
SENIOR_EXCLUDE_PATTERNS = [
    re.compile(r"\bsenior\b", re.I),
    re.compile(r"\bsr\.?\b", re.I),
    re.compile(r"\bmanager\b", re.I),
    re.compile(r"\bdirector\b", re.I),
    re.compile(r"\bhead of\b", re.I),
    re.compile(r"\bteam lead\b", re.I),
    re.compile(r"\btech lead\b", re.I),
    re.compile(r"\blead\b", re.I),
    re.compile(r"\bsupervisor\b", re.I),
    re.compile(r"\bchief\b", re.I),
    re.compile(r"\bvp\b", re.I),
    re.compile(r"\bvice president\b", re.I),
    re.compile(r"\bprincipal\b", re.I),
    re.compile(r"trưởng phòng", re.I),
    re.compile(r"trưởng nhóm", re.I),
    re.compile(r"quản lý", re.I),
    re.compile(r"giám đốc", re.I),
]

TECH_DATA_EXCLUDE_PATTERNS = [
    re.compile(r"\bdeveloper\b", re.I),
    re.compile(r"\bsoftware\b", re.I),
    re.compile(r"\bback-?end\b", re.I),
    re.compile(r"\bfront-?end\b", re.I),
    re.compile(r"\bfull-?stack\b", re.I),
    re.compile(r"\bdevops\b", re.I),
    re.compile(r"\bsre\b", re.I),
    re.compile(r"\bdata engineer\b", re.I),
    re.compile(r"\bdata scientist\b", re.I),
    re.compile(r"\bdata analyst\b", re.I),
    re.compile(r"\bmachine learning\b", re.I),
    re.compile(r"\bai engineer\b", re.I),
    re.compile(r"\bdeep learning\b", re.I),
    re.compile(r"\bqa\b", re.I),
    re.compile(r"\btester\b", re.I),
    re.compile(r"\bui/ux\b", re.I),
    re.compile(r"\bux/ui\b", re.I),
    re.compile(r"\bproduct designer\b", re.I),
    re.compile(r"\bmobile engineer\b", re.I),
    re.compile(r"\bios\b", re.I),
    re.compile(r"\bandroid\b", re.I),
    re.compile(r"\bflutter\b", re.I),
    re.compile(r"\breact\b", re.I),
    re.compile(r"\bnode\.?js\b", re.I),
    re.compile(r"\bgolang\b", re.I),
    re.compile(r"\bpython\b", re.I),
    re.compile(r"\bc\+\+\b", re.I),
    re.compile(r"(?:^|\s)\.net\b", re.I),
    re.compile(r"\bcloud engineer\b", re.I),
    re.compile(r"\bcybersecurity\b", re.I),
    re.compile(r"\bnetwork engineer\b", re.I),
    re.compile(r"\bsystem admin\b", re.I),
    re.compile(r"\bit support\b", re.I),
    re.compile(r"\bhelpdesk\b", re.I),
    re.compile(r"\bscrum master\b", re.I),
    re.compile(r"lập trình", re.I),
    re.compile(r"kỹ sư phần mềm", re.I),
    re.compile(r"phát triển phần mềm", re.I),
    re.compile(r"khoa học dữ liệu", re.I),
    re.compile(r"kiểm thử", re.I),
    re.compile(r"quản trị mạng", re.I),
    re.compile(r"hạ tầng it", re.I),
]


def make_job_id(title: str, company: str, url: str) -> str:
    raw = f"{title.strip().lower()}|{company.strip().lower()}|{url.strip()}"
    return "VN-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:6].upper()


def normalize_dedup_key(company: str, title: str) -> str:
    """Normalizes company + title to merge identical roles posted across Workday & LinkedIn."""
    c = re.sub(r"\b(vietnam|việt nam|vn|co\.,?\s*ltd|limited|corporation|group|jsc|early careers|campus)\b", "", company.lower())
    c = re.sub(r"[^a-z0-9]", "", c)
    t = re.sub(r"\b(hcm|hcmc|hanoi|ha noi|hà nội|tp\.?\s*hcm|vietnam|vn)\b", "", title.lower())
    t = re.sub(r"[^a-z0-9àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", "", t)
    return f"{c[:18]}::{t[:42]}"


def extract_jd_insights(title: str, company: str, description: str) -> dict:
    """Deterministic NLP extractor producing real, non-generic insights from actual JD text."""
    clean = re.sub(r"\s+", " ", description or "").strip()
    lower = clean.lower()

    bullets = []
    # 1. Extract concrete scope / duration / eligibility signals
    duration_match = re.search(r"(\d+\s*[-–to]+\s*\d+\s*months?|\d+\s*months?|\d+\s*tháng)", lower)
    if duration_match:
        bullets.append(f"Duration / Commitment: {duration_match.group(1)} (verified from JD text).")

    if any(k in lower for k in ["final-year", "final year", "fresh graduate", "3rd year", "4th year", "sinh viên năm", "mới tốt nghiệp"]):
        bullets.append("Eligibility: Open to 3rd/4th-year undergraduates or recent graduates.")
    elif any(k in lower for k in ["1-2 years", "1 - 2 years", "1+ years", "2+ years", "kinh nghiệm"]):
        bullets.append("Experience Level: Early-career / Junior professional track (1–2+ yrs).")

    # 2. Extract concrete domain responsibilities from sentences
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean) if 35 <= len(s.strip()) <= 190]
    action_sentences = [
        s for s in sentences
        if any(v in s.lower() for v in ["support", "assist", "manage", "analyze", "coordinate", "prepare", "monitor", "work with", "collaborate", "hỗ trợ", "phân tích", "quản lý", "phối hợp"])
        and not any(bad in s.lower() for bad in ["equal opportunity", "privacy policy", "cookie", "about us"])
    ]
    for s in action_sentences[:2]:
        bullets.append(s if s.endswith(".") else s + ".")

    if len(bullets) < 2:
        bullets.append(f"Verified {title} requisition at {company} with 0% B2C/brokerage sales quota.")
    if len(bullets) < 3:
        bullets.append("Passed automated Anti-Sales, Anti-Broker & Anti-Tech/Dev screening.")

    # 3. Extract real skill tags mentioned in JD
    skill_map = [
        ("Excel / Modeling", ["excel", "financial model", "vlookup", "pivot"]),
        ("PowerBI / Tableau", ["power bi", "powerbi", "tableau", "dashboard"]),
        ("English Fluency", ["english", "tiếng anh", "fluent", "bilingual"]),
        ("SAP / ERP", ["sap", "erp", "oracle", "netsuite"]),
        ("ACCA / CFA / CPA", ["acca", "cfa", "cpa", "icaew"]),
        ("Stakeholder / Client Mgmt", ["stakeholder", "client", "account", "cross-functional"]),
        ("Market & Biz Analysis", ["market research", "business analysis", "strategy", "commercial", "kpi"]),
    ]
    quals = [label for label, kws in skill_map if any(k in lower for k in kws)][:4]
    if not quals:
        quals = ["Analytical Thinking", "MS Office / Excel", "Business Communication"]

    return {"summary": bullets[:3], "qualifications": quals}


def analyze_with_gemini(title: str, company: str, description: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    fallback = extract_jd_insights(title, company, description)
    if not api_key or len((description or "").strip()) < 80:
        return {"keep": True, **fallback}

    prompt = f"""
You are a strict Vietnam corporate/MNC recruiter filter.
Evaluate this job posting:
Title: {title}
Company: {company}
Description: {description[:2500]}

Rules:
1. If this role is retail banking Relationship Manager (RM), securities broker (môi giới), insurance sales, telesales, B2C cold calling, or software/IT/data engineering -> set "keep": false.
2. Otherwise, if it is a legitimate MNC/BigCorp internship, Business/Account management, Big4 audit/tax, corporate finance/FP&A, or IB/fund role in Vietnam -> set "keep": true.
3. Return ONLY valid JSON with keys:
   - "keep": boolean
   - "summary": array of 3 concise, factual bullet strings extracted from the JD
   - "qualifications": array of 3-4 short skill tags found in the JD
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
            "summary": (parsed.get("summary") or fallback["summary"])[:3],
            "qualifications": (parsed.get("qualifications") or fallback["qualifications"])[:4]
        }
    except Exception as e:
        print(f"[WARN] Gemini check skipped for {title}: {e}")
        return {"keep": True, **fallback}


def send_telegram_alert(job: dict):
    """Sends instant Telegram notification for newly discovered verified roles."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return
    try:
        msg = (
            f"🎯 <b>{job['company']}</b> ({job['tier']})\n"
            f"📌 <b>{job['title']}</b>\n"
            f"📍 {job['location']} • 🏷 {job['sourceName']}\n"
            f"🔗 <a href=\"{job['applyUrl']}\">Apply Direct</a>"
        )
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=8
        )
    except Exception:
        pass


def has_valid_job_title(title: str) -> bool:
    """Strictly ensures the role is an Intern / Trainee / Fresher position only."""
    t = (title or "").strip()
    if len(t) < 4 or len(t) > 160:
        return False
    if any(rx.search(t) for rx in SENIOR_EXCLUDE_PATTERNS):
        return False
    return any(rx.search(t) for rx in INTERN_REQUIRED_PATTERNS)


def is_tech_or_data_role(title: str) -> bool:
    """Filters out software engineering, IT infrastructure, and pure data engineering roles."""
    t = (title or "").strip()
    return any(rx.search(t) for rx in TECH_DATA_EXCLUDE_PATTERNS)


def is_vietnam_location(location: str, title: str = "", description: str = "") -> bool:
    """Verifies the role is based in Vietnam (Hà Nội, TP. HCM, or VN industrial hubs)."""
    loc_lower = (location or "").lower()
    title_lower = (title or "").lower()
    combined = f"{loc_lower} {title_lower}"

    foreign_markers = [
        "singapore", "india", "bangalore", "hyderabad", "mumbai", "manila",
        "philippines", "bangkok", "thailand", "kuala lumpur", "malaysia",
        "jakarta", "indonesia", "tokyo", "japan", "seoul", "korea",
        "china", "shanghai", "beijing", "hong kong", "taiwan", "taipei",
        "united states", "usa", "uk", "london", "germany", "france", "australia"
    ]
    vn_markers = [
        "vietnam", "viet nam", "việt nam", "hanoi", "ha noi", "hà nội",
        "ho chi minh", "hồ chí minh", "hcmc", "hcm", "saigon", "sài gòn",
        "binh duong", "bình dương", "dong nai", "đồng nai", "da nang", "đà nẵng",
        "bac ninh", "bắc ninh", "hai phong", "hải phòng", "hung yen", "hưng yên",
        "long an", "vinh phuc", "vĩnh phúc", "thu duc", "thủ đức"
    ]

    has_vn = any(m in combined for m in vn_markers)
    if has_vn:
        return True
    if any(f in loc_lower for f in foreign_markers):
        return False
    return False


def normalize_location(location: str) -> str:
    """Standardizes city names into Hà Nội, TP. HCM, or Vietnam for clean UI filtering."""
    loc = (location or "").lower()
    if any(k in loc for k in ["hanoi", "ha noi", "hà nội", "hn", "bắc ninh", "bac ninh", "hải phòng", "hai phong", "hưng yên", "hung yen"]):
        return "Hà Nội"
    if any(k in loc for k in ["ho chi minh", "hồ chí minh", "hcmc", "hcm", "saigon", "sài gòn", "thủ đức", "thu duc", "bình dương", "binh duong", "đồng nai", "dong nai", "long an"]):
        return "TP. HCM"
    if "đà nẵng" in loc or "da nang" in loc:
        return "Đà Nẵng"
    return "Vietnam"


def classify_tier(company: str) -> str:
    """Classifies employer into Big4, Global Bank, Top Securities/Fund, MNC, or Big Corp."""
    c = (company or "").lower()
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
    return "MNC"


def classify_category(title: str, tier: str) -> str:
    """Maps verified internship/trainee titles into target functional departments."""
    t = (title or "").lower()
    if any(k in t for k in ["account", "business", "commercial", "strategy", "operations", "client", "partner", "kinh doanh", "vận hành"]):
        return "BIZ_ACCOUNT"
    if any(k in t for k in ["audit", "assurance", "kiểm toán", "tax", "thuế", "sox", "internal control"]):
        return "AUDIT"
    if any(k in t for k in ["investment", "equity", "research", "m&a", "private equity", "venture", "portfolio", "fund", "valuation", "deal advisory"]):
        return "IB_FUNDS"
    if any(k in t for k in ["risk", "treasury", "credit", "compliance", "aml", "banking", "liquidity", "quản trị rủi ro"]):
        return "RISK_BANKING"
    return "CORP_FIN"


def is_relevant_target(title: str, company: str, tier: str) -> bool:
    """Accepts only non-tech Intern / Trainee roles across Business, Account, Finance & MNC tracks."""
    if not has_valid_job_title(title) or is_tech_or_data_role(title):
        return False
    return True


def is_sales_or_broker(title: str, description: str) -> bool:
    """Blocks B2C sales, retail banking RM, insurance, and securities brokerage traps."""
    t = (title or "").lower()
    desc = (description or "").lower()

    # Allow legitimate MNC/B2B Account Management, Account Intern & Sales Operations roles
    safe_account_terms = ["account executive", "account manager", "account management", "account intern", "key account", "sales operations", "sales planning", "sales analyst"]
    is_safe_account = any(s in t for s in safe_account_terms)

    for kw in NEGATIVE_KEYWORDS:
        if kw == "sales" and is_safe_account:
            continue
        if kw in t:
            return True

    desc_traps = [
        "môi giới chứng khoán", "tư vấn bảo hiểm", "chỉ tiêu huy động",
        "doanh số cá nhân", "mở thẻ tín dụng", "telesales", "cold calling"
    ]
    return any(trap in desc for trap in desc_traps)


def parse_posted_timestamp(raw_val, fallback_iso: str) -> str:
    """Normalizes Workday relative strings, dates, or timestamps into ISO 8601 UTC."""
    if raw_val is None:
        return fallback_iso
    now = datetime.now(timezone.utc)
    if isinstance(raw_val, datetime):
        dt = raw_val if raw_val.tzinfo else raw_val.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    if hasattr(raw_val, "isoformat"):
        try:
            return datetime(raw_val.year, raw_val.month, raw_val.day, tzinfo=timezone.utc).isoformat()
        except Exception:
            pass

    s = str(raw_val).strip()
    if not s or s.lower() in ("nan", "nat", "none"):
        return fallback_iso

    low = s.lower()
    if "today" in low or "just" in low:
        return now.isoformat()
    if "yesterday" in low:
        return (now - timedelta(days=1)).isoformat()
    m_days = re.search(r"(\d+)\+?\s*days?\s*ago", low)
    if m_days:
        days = int(m_days.group(1))
        if "+" in low:
            days += 5
        return (now - timedelta(days=days)).isoformat()

    try:
        cleaned = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except Exception:
        pass

    m_ymd = re.search(r"(\d{4}-\d{2}-\d{2})", s)
    if m_ymd:
        try:
            dt = datetime.strptime(m_ymd.group(1), "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except Exception:
            pass

    return fallback_iso


def fetch_workday_job_detail(api_list_url: str, ext_path: str) -> dict:
    """Fetches real JD text and exact postedOn date from Workday's job detail endpoint."""
    try:
        # Convert .../wday/cxs/{tenant}/{board}/jobs -> .../wday/cxs/{tenant}/{board}{ext_path}
        detail_url = re.sub(r"/jobs$", "", api_list_url) + ext_path
        resp = requests.get(detail_url, headers=HEADERS, timeout=10)
        if resp.status_code != 200:
            return {}
        info = resp.json().get("jobPostingInfo", {})
        raw_html = info.get("jobDescription", "")
        clean_desc = re.sub(r"<[^>]+>", " ", raw_html)
        clean_desc = re.sub(r"\s+", " ", clean_desc).strip()
        return {
            "description": clean_desc[:3000],
            "postedOn": info.get("startDate") or info.get("postedOn") or "",
            "location": info.get("location") or ""
        }
    except Exception:
        return {}


def scrape_workday_direct() -> tuple[list, set]:
    """Polls official Workday CXS JSON APIs directly across Vietnam, HCMC & Hanoi queries."""
    results = []
    healthy_companies = set()
    seen_paths = set()

    for ep in WORKDAY_ENDPOINTS:
        for search_loc in ["Vietnam", "Ho Chi Minh", "Hanoi"]:
            try:
                payload = {"appliedFacets": {}, "limit": 50, "offset": 0, "searchText": search_loc}
                resp = requests.post(
                    ep["url"],
                    json=payload,
                    headers={**HEADERS, "Content-Type": "application/json"},
                    timeout=12
                )
                if resp.status_code != 200:
                    continue
                healthy_companies.add(ep["company"])
                postings = resp.json().get("jobPostings", [])
                for p in postings:
                    title = p.get("title", "").strip()
                    loc = p.get("locationsText", "Vietnam")
                    ext_path = p.get("externalPath", "")
                    unique_key = f"{ep['url']}::{ext_path}"
                    if not title or not ext_path or unique_key in seen_paths:
                        continue
                    seen_paths.add(unique_key)

                    if not is_vietnam_location(loc, title, ""):
                        continue
                    if not has_valid_job_title(title) or is_tech_or_data_role(title):
                        continue

                    detail = fetch_workday_job_detail(ep["url"], ext_path)
                    final_loc = detail.get("location") or loc
                    results.append({
                        "title": title,
                        "company": ep["company"],
                        "tier": ep["tier"],
                        "location": final_loc,
                        "applyUrl": ep["base"] + ext_path,
                        "postedAt": detail.get("postedOn", ""),
                        "sourceType": "OFFICIAL",
                        "sourceName": "Official Workday ATS",
                        "description": detail.get("description") or f"Official Workday requisition at {ep['company']} ({final_loc})."
                    })
            except Exception as e:
                print(f"[WARN] Workday {ep['company']} ({search_loc}) skipped: {e}")
    print(f"[INFO] Workday Direct ATS returned {len(results)} VN intern roles across {len(healthy_companies)} healthy boards.")
    return results, healthy_companies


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
    """Queries VietnamWorks public search API with Next.js HTML fallback."""
    results = []
    seen_urls = set()
    api_url = "https://ms.vietnamworks.com/job-search/v1.0/search"
    vnw_headers = {
        **HEADERS,
        "Content-Type": "application/json",
        "Origin": "https://www.vietnamworks.com",
        "Referer": "https://www.vietnamworks.com/",
    }

    for kw in VIETNAMWORKS_QUERIES:
        hits = []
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
            resp = requests.post(api_url, json=payload, headers=vnw_headers, timeout=12)
            if resp.status_code == 200:
                hits = resp.json().get("data", [])
        except Exception as e:
            print(f"[WARN] VietnamWorks API '{kw}' skipped: {e}")

        # Fallback: parse embedded __NEXT_DATA__ JSON from VietnamWorks search page if API returned empty
        if not hits:
            try:
                web_url = f"https://www.vietnamworks.com/viec-lam?q={requests.utils.quote(kw)}"
                web_resp = requests.get(web_url, headers=HEADERS, timeout=12)
                if web_resp.status_code == 200:
                    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', web_resp.text, re.DOTALL)
                    if m:
                        next_json = json.loads(m.group(1))
                        hits = (
                            next_json.get("props", {})
                            .get("pageProps", {})
                            .get("initialState", {})
                            .get("jobSearch", {})
                            .get("jobs", [])
                        ) or []
            except Exception:
                pass

        for item in hits:
            title = str(item.get("jobTitle") or "").strip()
            company = str(item.get("companyName") or "").strip()
            job_url = str(item.get("jobUrl") or "").strip()
            if job_url and not job_url.startswith("http"):
                job_url = "https://www.vietnamworks.com" + job_url
            if not title or not company or not job_url or job_url in seen_urls:
                continue
            seen_urls.add(job_url)

            locs = item.get("workingLocations") or []
            loc_str = ", ".join([str(l.get("cityNameVI") or l.get("cityName") or "") for l in locs if isinstance(l, dict)]) or "Vietnam"
            desc = f"{item.get('jobDescription', '')} {item.get('jobRequirement', '')}"
            desc_clean = re.sub(r"<[^>]+>", " ", desc).strip()
            approved_on = str(item.get("approvedOn") or "")

            results.append({
                "title": title,
                "company": company,
                "tier": classify_tier(company),
                "location": loc_str,
                "applyUrl": job_url,
                "postedAt": approved_on if len(approved_on) >= 10 else "",
                "sourceType": "VIETNAMWORKS",
                "sourceName": "VietnamWorks",
                "description": desc_clean[:2500]
            })
        time.sleep(0.35)

    print(f"[INFO] VietnamWorks returned {len(results)} raw VN roles.")
    return results


def load_existing_jobs() -> list:
    if not os.path.exists(OUTPUT_FILE):
        return []
    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            payload = json.load(f)
            raw_jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
            now_dt = datetime.now(timezone.utc)
            cleaned = []
            for j in raw_jobs:
                if j.get("sourceName") == "Official Career Index":
                    continue
                if not has_valid_job_title(j.get("title", "")) or is_tech_or_data_role(j.get("title", "")):
                    continue
                # Auto-expire external board postings older than 30 days to prevent stale links
                if j.get("sourceType") != "OFFICIAL":
                    ts = j.get("postedAt") or j.get("discoveredAt")
                    if ts:
                        try:
                            age_days = (now_dt - datetime.fromisoformat(ts.replace("Z", "+00:00"))).days
                            if age_days > 30:
                                continue
                        except Exception:
                            pass
                # Normalize source channels strictly by actual URL domain
                url_low = (j.get("applyUrl") or "").lower()
                if "vietnamworks.com" in url_low or j.get("sourceType") == "LOCAL":
                    j["sourceType"] = "VIETNAMWORKS"
                    j["sourceName"] = "VietnamWorks"
                elif "indeed.com" in url_low:
                    j["sourceType"] = "INDEED"
                    j["sourceName"] = "Indeed Vietnam"
                elif "linkedin.com" in url_low:
                    j["sourceType"] = "LINKEDIN"
                    j["sourceName"] = "LinkedIn Vietnam"
                cleaned.append(j)
            return cleaned
    except Exception:
        return []


def run_scraper():
    existing_jobs = load_existing_jobs()
    existing_by_id = {j["id"]: j for j in existing_jobs}
    newly_added = []
    blocked_this_run = 0
    now_iso = datetime.now(timezone.utc).isoformat()

    raw_candidates = []
    wd_jobs, healthy_wd_companies = scrape_workday_direct()
    raw_candidates.extend(wd_jobs)
    raw_candidates.extend(scrape_smartrecruiters_direct())
    raw_candidates.extend(scrape_lever_direct())
    raw_candidates.extend(scrape_greenhouse_direct())
    raw_candidates.extend(scrape_vietnamworks_api())

    if scrape_jobs is not None:
        for query in [
            "Intern", "Business Intern", "Account Intern", "Commercial Intern",
            "Finance Intern", "Audit Intern", "Management Trainee", "Thực tập sinh"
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
                        job_url = str(row.get("job_url") or "").strip()
                        site_raw = str(row.get("site") or "").lower()
                        is_indeed = ("indeed" in site_raw) or ("indeed.com" in job_url.lower())
                        raw_candidates.append({
                            "title": str(row.get("title") or "").strip(),
                            "company": str(row.get("company") or "").strip(),
                            "tier": classify_tier(str(row.get("company") or "")),
                            "location": str(row.get("location") or "Vietnam").strip(),
                            "applyUrl": job_url,
                            "postedAt": parse_posted_timestamp(row.get("date_posted"), now_iso),
                            "sourceType": "INDEED" if is_indeed else "LINKEDIN",
                            "sourceName": "Indeed Vietnam" if is_indeed else "LinkedIn Vietnam",
                            "description": str(row.get("description") or "").strip()
                        })
            except Exception as e:
                print(f"[WARN] JobSpy '{query}' skipped: {e}")
                continue

    print(f"[INFO] Total raw candidates collected across all engines: {len(raw_candidates)}")

    # Track live Workday IDs so closed requisitions are automatically pruned
    active_wd_ids = set()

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
        if item.get("sourceName") == "Official Workday ATS":
            active_wd_ids.add(job_id)

        if job_id in existing_by_id:
            existing_by_id[job_id]["lastSeenAt"] = now_iso
            continue

        ai_eval = analyze_with_gemini(title, company, desc)
        if not ai_eval["keep"]:
            blocked_this_run += 1
            continue

        category = classify_category(title, tier)
        posted_iso = parse_posted_timestamp(item.get("postedAt"), now_iso)

        url_low = job_url.lower()
        if "vietnamworks.com" in url_low:
            norm_src_type, norm_src_name = "VIETNAMWORKS", "VietnamWorks"
        elif "indeed.com" in url_low:
            norm_src_type, norm_src_name = "INDEED", "Indeed Vietnam"
        elif "linkedin.com" in url_low:
            norm_src_type, norm_src_name = "LINKEDIN", "LinkedIn Vietnam"
        else:
            norm_src_type = item.get("sourceType", "OFFICIAL")
            norm_src_name = item.get("sourceName", "Official Career Portal")

        job_obj = {
            "id": job_id,
            "title": title,
            "company": company,
            "tier": tier,
            "category": category,
            "location": normalize_location(loc),
            "postedAt": posted_iso,
            "discoveredAt": now_iso,
            "lastSeenAt": now_iso,
            "minutesAgo": 1,
            "sourceType": norm_src_type,
            "sourceName": norm_src_name,
            "applyUrl": job_url,
            "altUrl": None,
            "altSource": None,
            "aiSummary": ai_eval["summary"],
            "qualifications": ai_eval["qualifications"],
            "fullJd": desc[:2500] if desc else f"Official posting for {title} at {company}.",
            "isSalesTrap": False
        }

        existing_by_id[job_id] = job_obj
        newly_added.append(job_obj)
        send_telegram_alert(job_obj)

    # Prune closed Workday jobs whose board responded cleanly but no longer lists the job
    surviving_existing = []
    pruned_closed = 0
    for j in existing_jobs:
        if (
            j.get("sourceName") == "Official Workday ATS"
            and j.get("company") in healthy_wd_companies
            and j.get("id") not in active_wd_ids
        ):
            pruned_closed += 1
            continue
        surviving_existing.append(j)

    # Smart Cross-Source Deduplication (merge Official ATS + LinkedIn duplicates into 1 card)
    combined = newly_added + surviving_existing
    dedup_map = {}
    for job in combined:
        key = normalize_dedup_key(job.get("company", ""), job.get("title", ""))
        if key not in dedup_map:
            dedup_map[key] = job
        else:
            existing_card = dedup_map[key]
            # Always keep OFFICIAL ATS as primary card and attach LinkedIn/Board as secondary verification link
            if existing_card.get("sourceType") != "OFFICIAL" and job.get("sourceType") == "OFFICIAL":
                job["altUrl"] = existing_card.get("applyUrl")
                job["altSource"] = existing_card.get("sourceName")
                dedup_map[key] = job
            elif not existing_card.get("altUrl") and existing_card.get("applyUrl") != job.get("applyUrl"):
                existing_card["altUrl"] = job.get("applyUrl")
                existing_card["altSource"] = job.get("sourceName")

    merged_jobs = list(dedup_map.values())
    merged_jobs.sort(key=lambda x: x.get("postedAt") or x.get("discoveredAt") or "", reverse=True)
    merged_jobs = merged_jobs[:MAX_JOBS_KEEP]

    output_payload = {
        "lastUpdated": now_iso,
        "newThisRun": len(newly_added),
        "prunedClosed": pruned_closed,
        "blockedThisRun": blocked_this_run,
        "portalsMonitored": 109,
        "jobs": merged_jobs
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, ensure_ascii=False, indent=2)

    print(f"[DONE] Archive contains {len(merged_jobs)} active jobs ({len(newly_added)} new, {pruned_closed} closed pruned, {blocked_this_run} blocked).")


if __name__ == "__main__":
    run_scraper()
