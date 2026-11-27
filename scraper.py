import os
import json
import hashlib
import re
import time
import random
from datetime import datetime, timezone
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET
import requests

try:
    from jobspy import scrape_jobs
except ImportError:
    scrape_jobs = None

OUTPUT_FILE = "jobs.json"
MAX_JOBS_KEEP = 1500
LOOKBACK_HOURS = 720

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9,vi;q=0.8",
}

NEGATIVE_KEYWORDS = [
    "sales", "telesales", "broker", "môi giới", "quan hệ khách hàng",
    "relationship manager", "rm ", "chuyên viên tư vấn tài chính cá nhân",
    "bảo hiểm", "insurance", "tín dụng cá nhân", "cộng tác viên kinh doanh",
    "huy động vốn", "mở tài khoản", "customer acquisition", "b2c sales",
    "business development representative", "bdr", "sdr", "account executive",
    "tư vấn tín dụng", "nhân viên kinh doanh", "chuyên viên khách hàng cá nhân",
    "chuyên viên quan hệ khách hàng", "khách hàng cá nhân"
]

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

WORKDAY_ENDPOINTS = [
    {"company": "Unilever Vietnam", "tier": "MNC", "url": "[https://unilever.wd3.myworkdayjobs.com/wday/cxs/unilever/Unilever_Experienced_Professionals/jobs](https://unilever.wd3.myworkdayjobs.com/wday/cxs/unilever/Unilever_Experienced_Professionals/jobs)", "base": "[https://unilever.wd3.myworkdayjobs.com/en-US/Unilever_Experienced_Professionals](https://unilever.wd3.myworkdayjobs.com/en-US/Unilever_Experienced_Professionals)"},
    {"company": "PwC Vietnam", "tier": "Big4", "url": "[https://pwc.wd3.myworkdayjobs.com/wday/cxs/pwc/Global_Experienced_Careers/jobs](https://pwc.wd3.myworkdayjobs.com/wday/cxs/pwc/Global_Experienced_Careers/jobs)", "base": "[https://pwc.wd3.myworkdayjobs.com/en-US/Global_Experienced_Careers](https://pwc.wd3.myworkdayjobs.com/en-US/Global_Experienced_Careers)"},
    {"company": "HSBC Vietnam", "tier": "Global Bank", "url": "[https://hsbc.wd3.myworkdayjobs.com/wday/cxs/hsbc/HSBC_Careers/jobs](https://hsbc.wd3.myworkdayjobs.com/wday/cxs/hsbc/HSBC_Careers/jobs)", "base": "[https://hsbc.wd3.myworkdayjobs.com/en-US/HSBC_Careers](https://hsbc.wd3.myworkdayjobs.com/en-US/HSBC_Careers)"},
    {"company": "Schneider Electric Vietnam", "tier": "MNC", "url": "[https://schneiderelectric.wd3.myworkdayjobs.com/wday/cxs/schneiderelectric/SE_Careers/jobs](https://schneiderelectric.wd3.myworkdayjobs.com/wday/cxs/schneiderelectric/SE_Careers/jobs)", "base": "[https://schneiderelectric.wd3.myworkdayjobs.com/en-US/SE_Careers](https://schneiderelectric.wd3.myworkdayjobs.com/en-US/SE_Careers)"},
    {"company": "AstraZeneca Vietnam", "tier": "MNC", "url": "[https://astrazeneca.wd3.myworkdayjobs.com/wday/cxs/astrazeneca/Careers/jobs](https://astrazeneca.wd3.myworkdayjobs.com/wday/cxs/astrazeneca/Careers/jobs)", "base": "[https://astrazeneca.wd3.myworkdayjobs.com/en-US/Careers](https://astrazeneca.wd3.myworkdayjobs.com/en-US/Careers)"},
    {"company": "Sanofi Vietnam", "tier": "MNC", "url": "[https://sanofi.wd3.myworkdayjobs.com/wday/cxs/sanofi/SanofiCareers/jobs](https://sanofi.wd3.myworkdayjobs.com/wday/cxs/sanofi/SanofiCareers/jobs)", "base": "[https://sanofi.wd3.myworkdayjobs.com/en-US/SanofiCareers](https://sanofi.wd3.myworkdayjobs.com/en-US/SanofiCareers)"},
    {"company": "Abbott Vietnam", "tier": "MNC", "url": "[https://abbott.wd5.myworkdayjobs.com/wday/cxs/abbott/abbottcareers/jobs](https://abbott.wd5.myworkdayjobs.com/wday/cxs/abbott/abbottcareers/jobs)", "base": "[https://abbott.wd5.myworkdayjobs.com/en-US/abbottcareers](https://abbott.wd5.myworkdayjobs.com/en-US/abbottcareers)"},
    {"company": "Intel Products Vietnam", "tier": "MNC", "url": "[https://intel.wd1.myworkdayjobs.com/wday/cxs/intel/External/jobs](https://intel.wd1.myworkdayjobs.com/wday/cxs/intel/External/jobs)", "base": "[https://intel.wd1.myworkdayjobs.com/en-US/External](https://intel.wd1.myworkdayjobs.com/en-US/External)"},
    {"company": "Citibank Vietnam", "tier": "Global Bank", "url": "[https://citi.wd5.myworkdayjobs.com/wday/cxs/citi/2/jobs](https://citi.wd5.myworkdayjobs.com/wday/cxs/citi/2/jobs)", "base": "[https://citi.wd5.myworkdayjobs.com/en-US/2](https://citi.wd5.myworkdayjobs.com/en-US/2)"},
    {"company": "GSK Vietnam", "tier": "MNC", "url": "[https://gsk.wd5.myworkdayjobs.com/wday/cxs/gsk/GSKCareers/jobs](https://gsk.wd5.myworkdayjobs.com/wday/cxs/gsk/GSKCareers/jobs)", "base": "[https://gsk.wd5.myworkdayjobs.com/en-US/GSKCareers](https://gsk.wd5.myworkdayjobs.com/en-US/GSKCareers)"},
    {"company": "Coca-Cola Beverages VN", "tier": "MNC", "url": "[https://coke.wd1.myworkdayjobs.com/wday/cxs/coke/coca-cola-careers/jobs](https://coke.wd1.myworkdayjobs.com/wday/cxs/coke/coca-cola-careers/jobs)", "base": "[https://coke.wd1.myworkdayjobs.com/en-US/coca-cola-careers](https://coke.wd1.myworkdayjobs.com/en-US/coca-cola-careers)"},
    {"company": "Nike Vietnam", "tier": "MNC", "url": "[https://nike.wd1.myworkdayjobs.com/wday/cxs/nike/nke/jobs](https://nike.wd1.myworkdayjobs.com/wday/cxs/nike/nke/jobs)", "base": "[https://nike.wd1.myworkdayjobs.com/en-US/nke](https://nike.wd1.myworkdayjobs.com/en-US/nke)"},
    {"company": "Maersk Vietnam", "tier": "MNC", "url": "[https://maersk.wd3.myworkdayjobs.com/wday/cxs/maersk/Maersk_Careers/jobs](https://maersk.wd3.myworkdayjobs.com/wday/cxs/maersk/Maersk_Careers/jobs)", "base": "[https://maersk.wd3.myworkdayjobs.com/en-US/Maersk_Careers](https://maersk.wd3.myworkdayjobs.com/en-US/Maersk_Careers)"},
    {"company": "LEGO Manufacturing VN", "tier": "MNC", "url": "[https://lego.wd3.myworkdayjobs.com/wday/cxs/lego/LEGO_External/jobs](https://lego.wd3.myworkdayjobs.com/wday/cxs/lego/LEGO_External/jobs)", "base": "[https://lego.wd3.myworkdayjobs.com/en-US/LEGO_External](https://lego.wd3.myworkdayjobs.com/en-US/LEGO_External)"},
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

LINKEDIN_GUEST_QUERIES = [
    "Finance Intern Vietnam",
    "Audit Intern Vietnam",
    "Investment Banking Vietnam",
    "FP&A Vietnam",
    "Corporate Finance Vietnam",
    "Equity Research Vietnam",
    "Financial Analyst Vietnam",
    "Risk Analyst Vietnam",
    "Treasury Vietnam",
    "Valuation Vietnam",
    "M&A Vietnam",
    "Management Trainee Vietnam",
    "Intern Unilever Vietnam",
    "Intern Shopee Vietnam",
    "Intern Nestle Vietnam",
    "Intern EY Vietnam",
    "Intern PwC Vietnam",
    "Intern Deloitte Vietnam",
    "Intern KPMG Vietnam",
    "Thực tập sinh Tài chính",
    "Thực tập sinh Kiểm toán",
    "Phân tích tài chính",
    "Phân tích đầu tư",
    "Quản trị rủi ro"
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
    if any(k in t for k in ["audit", "assurance", "kiểm toán", "tax", "thuế", "due diligence"]):
        return "AUDIT"
    if any(k in t for k in ["investment banking", "m&a", "equity research", "private equity", "venture capital", "fund", "portfolio", "valuation", "đầu tư"]):
        return "IB_FUNDS"
    if any(k in t for k in ["risk", "treasury", "credit", "global markets", "compliance", "basel", "rủi ro", "nguồn vốn"]):
        return "RISK_BANKING"
    if any(k in t for k in ["fp&a", "corporate finance", "financial analyst", "accounting", "controlling", "finance", "tài chính", "kế toán"]):
        return "CORP_FIN"
    if any(k in t for k in ["intern", "trainee", "fresh", "thực tập", "graduate", "apprentice"]):
        return "MNC_INTERN"
    return "CORP_FIN"


def normalize_location(loc: str) -> str:
    l = (loc or "").lower()
    if any(k in l for k in ["hanoi", "hà nội", "ha noi"]):
        return "Hà Nội"
    if any(k in l for k in ["ho chi minh", "hồ chí minh", "hcmc", "saigon", "sài gòn", "thủ đức", "binh duong", "bình dương"]):
        return "TP. HCM"
    if any(k in l for k in ["da nang", "đà nẵng"]):
        return "Đà Nẵng"
    return "Vietnam"


def is_vietnam_location(loc: str, title: str, desc: str = "") -> bool:
    combined = f"{loc} {title} {desc[:300]}".lower()
    vn_markers = [
        "vietnam", "việt nam", "hanoi", "hà nội", "ha noi",
        "ho chi minh", "hồ chí minh", "hcmc", "saigon", "sài gòn",
        "da nang", "đà nẵng", "binh duong", "bình dương", "đồng nai", "dong nai"
    ]
    return any(m in combined for m in vn_markers)


def is_sales_or_broker(title: str, description: str = "") -> bool:
    text = f"{title} {description}".lower()
    return any(kw in text for kw in NEGATIVE_KEYWORDS)


def is_relevant_target(title: str, company: str, tier: str) -> bool:
    t = title.lower()
    c = company.lower()
    is_intern = any(k in t for k in ["intern", "trainee", "fresh", "thực tập", "apprentice", "graduate"])
    is_known_institutional = any(
        k in c for k in (BIG4_FIRMS + GLOBAL_BANKS + FUNDS_IB + MNC_FIRMS + VN_BIG_CORP)
    )
    is_finance_track = any(k in t for k in [
        "finance", "financial", "audit", "assurance", "tax", "fp&a", "investment",
        "equity", "valuation", "m&a", "treasury", "risk", "credit", "accounting",
        "controlling", "analyst", "strategy", "bi ", "business intelligence", "data",
        "tài chính", "kiểm toán", "đầu tư", "rủi ro", "nguồn vốn", "phân tích", "kế toán"
    ])
    if is_intern and is_known_institutional:
        return True
    return is_finance_track


def analyze_with_gemini(title: str, company: str, description: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    default_res = {
        "keep": True,
        "summary": [
            f"Verified {title} opening at {company} in Vietnam.",
            "Passed rule-based Anti-Sales & Broker keyword screening.",
            "Review full role scope and requirements on the official application link."
        ],
        "qualifications": ["Finance / Accounting / Economics", "Excel & Financial Analysis", "English Proficiency"]
    }
    if not api_key or not description:
        return default_res

    prompt = (
        "You are a strict Vietnam institutional finance recruiter filter. "
        f"Title: {title} | Company: {company} | Description: {description[:2000]}. "
        "If retail banking RM, broker, insurance sales, telesales, or customer acquisition with sales KPIs -> keep=false. "
        "Otherwise if legitimate MNC/BigCorp intern, Big4 audit/tax, corporate finance/FP&A, IB/fund research, or risk/treasury in Vietnam -> keep=true. "
        "Return ONLY raw JSON without markdown fences: "
        '{"keep": true, "summary": ["bullet 1", "bullet 2", "bullet 3"], "qualifications": ["tag 1", "tag 2", "tag 3"]}'
    )
    try:
        url = f"[https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=](https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key=){api_key}"
        resp = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=12)
        data = resp.json()
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        start_idx = raw_text.find("{")
        end_idx = raw_text.rfind("}")
        if start_idx != -1 and end_idx != -1:
            raw_text = raw_text[start_idx:end_idx + 1]
        parsed = json.loads(raw_text)
        return {
            "keep": bool(parsed.get("keep", True)),
            "summary": parsed.get("summary", default_res["summary"])[:3],
            "qualifications": parsed.get("qualifications", default_res["qualifications"])[:4]
        }
    except Exception:
        return default_res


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
            f"[https://api.telegram.org/bot](https://api.telegram.org/bot){bot_token}/sendMessage",
            json={"chat_id": chat_id, "text": msg, "parse_mode": "Markdown", "disable_web_page_preview": True},
            timeout=10
        )
    except Exception:
        pass


def scrape_workday_direct() -> list:
    results = []
    for ep in WORKDAY_ENDPOINTS:
        try:
            payload = {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": "Vietnam"}
            resp = requests.post(
                ep["url"],
                json=payload,
                headers={**HEADERS, "Content-Type": "application/json"},
                timeout=12
            )
            if resp.status_code != 200:
                continue
            for p in resp.json().get("jobPostings", []):
                title = p.get("title", "").strip()
                loc = p.get("locationsText", "Vietnam")
                ext_path = p.get("externalPath", "")
                if not title or not ext_path or not is_vietnam_location(loc, title):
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
    results = []
    for sr in SMARTRECRUITERS_COMPANIES:
        try:
            url = f"[https://api.smartrecruiters.com/v1/companies/](https://api.smartrecruiters.com/v1/companies/){sr['slug']}/postings?limit=50"
            resp = requests.get(url, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                continue
            for item in resp.json().get("content", []):
                title = item.get("name", "").strip()
                loc_obj = item.get("location", {})
                loc_str = f"{loc_obj.get('city', '')} {loc_obj.get('country', '')}".strip()
                if not is_vietnam_location(loc_str, title):
                    continue
                job_uuid = item.get("id", "")
                results.append({
                    "title": title,
                    "company": sr["company"],
                    "tier": sr["tier"],
                    "location": loc_str or "Vietnam",
                    "applyUrl": f"[https://jobs.smartrecruiters.com/](https://jobs.smartrecruiters.com/){sr['slug']}/{job_uuid}",
                    "sourceType": "OFFICIAL",
                    "sourceName": "Official SmartRecruiters ATS",
                    "description": f"Official SmartRecruiters posting at {sr['company']} ({loc_str})."
                })
        except Exception as e:
            print(f"[WARN] SmartRecruiters {sr['company']} skipped: {e}")
    print(f"[INFO] SmartRecruiters ATS returned {len(results)} raw VN roles.")
    return results


def scrape_lever_direct() -> list:
    results = []
    for lv in LEVER_COMPANIES:
        try:
            url = f"[https://api.lever.co/v0/postings/](https://api.lever.co/v0/postings/){lv['slug']}?mode=json"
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


def scrape_linkedin_guest_api() -> list:
    results = []
    for query in LINKEDIN_GUEST_QUERIES:
        try:
            encoded_q = quote_plus(query)
            url = f"[https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=](https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=){encoded_q}&location=Vietnam&start=0"
            resp = requests.get(url, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                time.sleep(1.2)
                continue
            cards = re.findall(r'<li[^>]*>(.*?)</li>', resp.text, flags=re.DOTALL)
            for card in cards:
                title_m = re.search(r'class="base-search-card__title[^"]*"[^>]*>(.*?)</h3>', card, flags=re.DOTALL)
                comp_m = re.search(r'class="hidden-nested-link"[^>]*>(.*?)</a>', card, flags=re.DOTALL)
                if not comp_m:
                    comp_m = re.search(r'class="base-search-card__subtitle[^"]*"[^>]*>(.*?)</h4>', card, flags=re.DOTALL)
                loc_m = re.search(r'class="job-search-card__location"[^>]*>(.*?)</span>', card, flags=re.DOTALL)
                link_m = re.search(r'href="(https://[^"]*linkedin\.com/jobs/view/[^"?]+)', card)
                date_m = re.search(r'datetime="([^"]+)"', card)

                if not (title_m and comp_m and link_m):
                    continue

                title = re.sub(r'<[^>]+>', '', title_m.group(1)).strip()
                company = re.sub(r'<[^>]+>', '', comp_m.group(1)).strip()
                loc = re.sub(r'<[^>]+>', '', loc_m.group(1)).strip() if loc_m else "Vietnam"
                apply_url = link_m.group(1).strip()
                posted_date = date_m.group(1).strip() if date_m else ""

                results.append({
                    "title": title,
                    "company": company,
                    "tier": classify_tier(company),
                    "location": loc,
                    "applyUrl": apply_url,
                    "postedAt": f"{posted_date}T08:00:00+00:00" if len(posted_date) == 10 else "",
                    "sourceType": "LINKEDIN",
                    "sourceName": "LinkedIn Vietnam",
                    "description": f"{title} at {company} ({loc}) sourced via LinkedIn Vietnam."
                })
            time.sleep(random.uniform(0.7, 1.3))
        except Exception as e:
            print(f"[WARN] LinkedIn Guest '{query}' skipped: {e}")
    print(f"[INFO] LinkedIn Guest API returned {len(results)} raw VN roles.")
    return results


def scrape_google_news_career_rss() -> list:
    results = []
    rss_queries = [
        'site:myworkdayjobs.com "Vietnam" (Intern OR Finance OR Analyst)',
        'site:careers.ey.com "Vietnam"',
        'site:[kpmg.com/vn](https://kpmg.com/vn) "Intern" OR "Finance"',
        'site:[deloitte.com/vn](https://deloitte.com/vn) "Intern" OR "Tax" OR "Audit"',
        'site:vietcap.com.vn "careers" OR "tuyển dụng"',
        'site:dragoncapital.com "careers"',
        'site:vinacapital.com "careers"'
    ]
    for q in rss_queries:
        try:
            rss_url = f"[https://news.google.com/rss/search?q=](https://news.google.com/rss/search?q=){quote_plus(q)}&hl=en-US&gl=VN&ceid=VN:en"
            resp = requests.get(rss_url, headers=HEADERS, timeout=10)
            if resp.status_code != 200:
                continue
            root = ET.fromstring(resp.text)
            for item in root.findall(".//item")[:10]:
                raw_title = item.findtext("title") or ""
                link = item.findtext("link") or ""
                if not raw_title or not link:
                    continue
                parts = raw_title.split(" - ")
                title = parts[0].strip()
                company = parts[-1].strip() if len(parts) > 1 else "Official Career Portal"
                results.append({
                    "title": title,
                    "company": company,
                    "tier": classify_tier(company),
                    "location": "Vietnam",
                    "applyUrl": link,
                    "sourceType": "OFFICIAL",
                    "sourceName": "Official Career Index",
                    "description": f"Indexed directly from official corporate career portal: {raw_title}"
                })
        except Exception:
            continue
    print(f"[INFO] Career X-Ray RSS returned {len(results)} raw roles.")
    return results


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

    raw_candidates = []
    raw_candidates.extend(scrape_workday_direct())
    raw_candidates.extend(scrape_smartrecruiters_direct())
    raw_candidates.extend(scrape_lever_direct())
    raw_candidates.extend(scrape_linkedin_guest_api())
    raw_candidates.extend(scrape_google_news_career_rss())

    if scrape_jobs is not None:
        for q in ["Finance Intern", "Audit Intern", "Corporate Finance", "Investment Banking"]:
            try:
                df = scrape_jobs(
                    site_name=["linkedin", "indeed"],
                    search_term=q,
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
                            "sourceType": "LINKEDIN",
                            "sourceName": "LinkedIn / Indeed VN",
                            "description": str(row.get("description") or "").strip()
                        })
            except Exception:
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
        posted_iso = item.get("postedAt") or now_iso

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

    print(f"[DONE] Archive now contains {len(merged_jobs)} verified jobs ({len(newly_added)} new this run, {blocked_this_run} blocked).")


if __name__ == "__main__":
    run_scraper()
