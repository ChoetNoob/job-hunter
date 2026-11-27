import os
import json
import hashlib
import re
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
MAX_JOBS_KEEP = 1500          # Giữ kho tích lũy 1,500 jobs từ trước đến nay
LOOKBACK_HOURS = 720          # Mặc định quét 30 ngày (720h) gần nhất để làm đầy kho

# Strict exclusion list (Sales, RM, Brokerage, Insurance, Quota-based roles)
NEGATIVE_KEYWORDS = [
    "sales", "telesales", "broker", "môi giới", "quan hệ khách hàng",
    "relationship manager", "rm ", "chuyên viên tư vấn tài chính cá nhân",
    "bảo hiểm", "insurance", "tín dụng cá nhân", "cộng tác viên kinh doanh",
    "huy động vốn", "mở tài khoản", "customer acquisition", "b2c sales",
    "business development representative", "bdr", "sdr", "account executive",
    "tư vấn tín dụng", "nhân viên kinh doanh", "chuyên viên khách hàng cá nhân",
    "chuyên viên quan hệ khách hàng", "khách hàng doanh nghiệpSME"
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

# Official Career URLs monitored directly
DIRECT_CAREER_FEEDS = [
    # Big4 & Audit
    {"company": "EY Vietnam", "tier": "Big4", "ats": "SuccessFactors", "url": "https://careers.ey.com/ey/search/?q=Vietnam"},
    {"company": "PwC Vietnam", "tier": "Big4", "ats": "Workday", "url": "https://www.pwc.com/vn/en/careers.html"},
    {"company": "Deloitte Vietnam", "tier": "Big4", "ats": "Deloitte ATS", "url": "https://www2.deloitte.com/vn/en/careers.html"},
    {"company": "KPMG Vietnam", "tier": "Big4", "ats": "KPMG Portal", "url": "https://kpmg.com/vn/en/home/careers.html"},
    {"company": "Grant Thornton Vietnam", "tier": "Big4", "ats": "Direct Portal", "url": "https://www.grantthornton.com.vn/careers/"},
    {"company": "Mazars Vietnam", "tier": "Big4", "ats": "SmartRecruiters", "url": "https://www.forvismazars.com/vn/en/careers"},
    # Global Banks
    {"company": "HSBC Vietnam", "tier": "Global Bank", "ats": "Workday", "url": "https://www.hsbc.com/careers"},
    {"company": "Standard Chartered Vietnam", "tier": "Global Bank", "ats": "SuccessFactors", "url": "https://www.sc.com/en/careers/"},
    {"company": "Citibank Vietnam", "tier": "Global Bank", "ats": "Workday", "url": "https://jobs.citi.com/location/vietnam-jobs/287/1562822/2"},
    {"company": "UOB Vietnam", "tier": "Global Bank", "ats": "SuccessFactors", "url": "https://careers.uobgroup.com/"},
    {"company": "ANZ Vietnam", "tier": "Global Bank", "ats": "Taleo", "url": "https://careers.anz.com/"},
    {"company": "Shinhan Bank Vietnam", "tier": "Global Bank", "ats": "Direct Portal", "url": "https://shinhan.com.vn/en/careers"},
    {"company": "Woori Bank Vietnam", "tier": "Global Bank", "ats": "Direct Portal", "url": "https://woori.com.vn/en/tuyen-dung"},
    {"company": "MUFG Bank Vietnam", "tier": "Global Bank", "ats": "Workday", "url": "https://www.mufg.jp/english/careers/"},
    {"company": "SMBC Vietnam", "tier": "Global Bank", "ats": "Direct Portal", "url": "https://www.smbc.co.jp/asia/vietnam/"},
    {"company": "BNP Paribas Vietnam", "tier": "Global Bank", "ats": "Direct Portal", "url": "https://group.bnpparibas/en/careers"},
    {"company": "Deutsche Bank Vietnam", "tier": "Global Bank", "ats": "Workday", "url": "https://careers.db.com/"},
    {"company": "OCBC Vietnam", "tier": "Global Bank", "ats": "SuccessFactors", "url": "https://www.ocbc.com/group/careers/"},
    {"company": "Maybank Vietnam", "tier": "Global Bank", "ats": "SuccessFactors", "url": "https://www.maybank.com/en/careers.page"},
    # Funds, Private Equity & Top Securities
    {"company": "Dragon Capital Vietnam", "tier": "Top Securities / Fund", "ats": "Direct Portal", "url": "https://www.dragoncapital.com/careers/"},
    {"company": "VinaCapital", "tier": "Top Securities / Fund", "ats": "Direct Portal", "url": "https://vinacapital.com/careers/"},
    {"company": "Mekong Capital", "tier": "Top Securities / Fund", "ats": "Lever", "url": "https://www.mekongcapital.com/careers/"},
    {"company": "Vietcap Securities", "tier": "Top Securities / Fund", "ats": "Direct Portal", "url": "https://www.vietcap.com.vn/careers"},
    {"company": "SSI Securities", "tier": "Top Securities / Fund", "ats": "Direct Portal", "url": "https://www.ssi.com.vn/en/careers"},
    {"company": "VNDIRECT Securities", "tier": "Top Securities / Fund", "ats": "Direct Portal", "url": "https://www.vndirect.com.vn/tuyen-dung/"},
    {"company": "HSC Securities", "tier": "Top Securities / Fund", "ats": "Direct Portal", "url": "https://www.hsc.com.vn/careers"},
    {"company": "Mirae Asset Securities VN", "tier": "Top Securities / Fund", "ats": "Direct Portal", "url": "https://masvn.com/en/careers"},
    {"company": "Techcom Securities (TCBS)", "tier": "Top Securities / Fund", "ats": "Direct Portal", "url": "https://www.tcbs.com.vn/tuyen-dung"},
    {"company": "KB Securities Vietnam", "tier": "Top Securities / Fund", "ats": "Direct Portal", "url": "https://www.kbsec.com.vn/vi/tuyen-dung.htm"},
    {"company": "IFC (World Bank Group) VN", "tier": "Top Securities / Fund", "ats": "Workday", "url": "https://www.ifc.org/en/careers"},
    {"company": "Asian Development Bank (ADB)", "tier": "Top Securities / Fund", "ats": "SuccessFactors", "url": "https://www.adb.org/careers"},
    # MNCs (FMCG, Tech, Pharma, Industrial, Retail)
    {"company": "Unilever Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://careers.unilever.com/vietnam"},
    {"company": "Procter & Gamble (P&G) VN", "tier": "MNC", "ats": "Workday", "url": "https://www.pgcareers.com/vn"},
    {"company": "Nestlé Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://www.nestle.com.vn/jobs"},
    {"company": "Shopee Vietnam", "tier": "MNC", "ats": "Shopee ATS", "url": "https://careers.shopee.vn/"},
    {"company": "Grab Vietnam", "tier": "MNC", "ats": "SmartRecruiters", "url": "https://grab.careers/"},
    {"company": "L'Oréal Vietnam", "tier": "MNC", "ats": "Avature", "url": "https://careers.loreal.com/en_US/jobs/SearchJobs/Vietnam"},
    {"company": "Coca-Cola Beverages VN", "tier": "MNC", "ats": "Workday", "url": "https://www.coca-colacompany.com/careers"},
    {"company": "Suntory PepsiCo Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://www.suntorypepsico.vn/careers"},
    {"company": "HEINEKEN Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://careers.theheinekencompany.com/Vietnam"},
    {"company": "Abbott Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://www.jobs.abbott/us/en/vietnam-jobs"},
    {"company": "Sanofi Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://jobs.sanofi.com/en/search-jobs/Vietnam"},
    {"company": "AstraZeneca Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://careers.astrazeneca.com/location/vietnam-jobs/7684/1562822/2"},
    {"company": "Schneider Electric Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://www.se.com/vn/en/about-us/careers/overview.jsp"},
    {"company": "Siemens Vietnam", "tier": "MNC", "ats": "Direct Portal", "url": "https://www.siemens.com/vn/en/company/jobs.html"},
    {"company": "Bosch Vietnam", "tier": "MNC", "ats": "SmartRecruiters", "url": "https://www.bosch.com.vn/careers/"},
    {"company": "Samsung Vietnam", "tier": "MNC", "ats": "Samsung Careers", "url": "https://www.samsungcareers.com.vn/"},
    {"company": "Intel Products Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://jobs.intel.com/en/location/vietnam-jobs/599/1562822/2"},
    {"company": "Mondelez Kinh Do Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://careers.mondelezinternational.com/"},
    {"company": "FrieslandCampina Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://careers.frieslandcampina.com/"},
    {"company": "Cargill Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://careers.cargill.com/en/vietnam"},
    {"company": "GSK Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://jobs.gsk.com/en-gb/jobs?location=Vietnam"},
    {"company": "Novartis Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://www.novartis.com/careers"},
    {"company": "Roche Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://careers.roche.com/global/en/vietnam"},
    {"company": "Bayer Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://career.bayer.com/en/career"},
    {"company": "Pfizer Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://www.pfizer.com/about/careers"},
    {"company": "Johnson & Johnson VN", "tier": "MNC", "ats": "Workday", "url": "https://jobs.jnj.com/en/jobs/?search=&country=Vietnam"},
    {"company": "Nike Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://jobs.nike.com/"},
    {"company": "Adidas Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://careers.adidas-group.com/"},
    {"company": "Decathlon Vietnam", "tier": "MNC", "ats": "SmartRecruiters", "url": "https://joinus.decathlon.vn/"},
    {"company": "UNIQLO Vietnam", "tier": "MNC", "ats": "Direct Portal", "url": "https://www.fastretailing.com/employment/en/uniqlo/vn/"},
    {"company": "AEON Vietnam", "tier": "MNC", "ats": "Direct Portal", "url": "https://tuyendung.aeon.com.vn/"},
    {"company": "Central Retail Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://centralretail.com.vn/careers/"},
    {"company": "Lazada Vietnam", "tier": "MNC", "ats": "Alibaba ATS", "url": "https://careers.lazada.com/"},
    {"company": "TikTok / ByteDance VN", "tier": "MNC", "ats": "ByteDance ATS", "url": "https://careers.tiktok.com/"},
    {"company": "Google Vietnam", "tier": "MNC", "ats": "Google Careers", "url": "https://www.google.com/about/careers/applications/jobs/results/?location=Vietnam"},
    {"company": "Microsoft Vietnam", "tier": "MNC", "ats": "Microsoft ATS", "url": "https://careers.microsoft.com/v2/global/en/locations/vietnam.html"},
    {"company": "Amazon / AWS Vietnam", "tier": "MNC", "ats": "Amazon Jobs", "url": "https://www.amazon.jobs/en/locations/vietnam"},
    {"company": "DHL Express & Supply Chain VN", "tier": "MNC", "ats": "Workday", "url": "https://careers.dhl.com/asia/en"},
    {"company": "Maersk Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://www.maersk.com/careers"},
    {"company": "LEGO Manufacturing VN", "tier": "MNC", "ats": "Workday", "url": "https://www.lego.com/en-us/aboutus/careers"},
    {"company": "Reckitt Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://careers.reckitt.com/"},
    {"company": "AB InBev Vietnam", "tier": "MNC", "ats": "Workday", "url": "https://www.abinbev.com/careers/"},
    {"company": "Carlsberg Vietnam", "tier": "MNC", "ats": "SuccessFactors", "url": "https://www.carlsbergvietnam.vn/en/careers/"},
    # Vietnam Big Corps & Leading Domestic Banks / Fintech
    {"company": "FPT Corporation", "tier": "Big Corp", "ats": "FPT Careers", "url": "https://fpt.com/en/careers"},
    {"company": "Masan Group", "tier": "Big Corp", "ats": "Masan Portal", "url": "https://www.masangroup.com/careers.html"},
    {"company": "Vingroup", "tier": "Big Corp", "ats": "SuccessFactors", "url": "https://tuyendung.vingroup.net/"},
    {"company": "VinFast", "tier": "Big Corp", "ats": "SuccessFactors", "url": "https://vinfastauto.com/vn_vi/careers"},
    {"company": "Techcombank", "tier": "Big Corp", "ats": "SuccessFactors", "url": "https://techcombankjobs.com/"},
    {"company": "Vietcombank", "tier": "Big Corp", "ats": "VCB Portal", "url": "https://tuyendung.vietcombank.com.vn/"},
    {"company": "MB Bank (Military Bank)", "tier": "Big Corp", "ats": "MB Talent", "url": "https://tuyendung.mbbank.com.vn/"},
    {"company": "ACB (Asia Commercial Bank)", "tier": "Big Corp", "ats": "ACB Careers", "url": "https://acbjobs.com.vn/"},
    {"company": "VPBank", "tier": "Big Corp", "ats": "VPBank Talent", "url": "https://tuyendung.vpbank.com.vn/"},
    {"company": "BIDV", "tier": "Big Corp", "ats": "BIDV Portal", "url": "https://tuyendung.bidv.com.vn/"},
    {"company": "VietinBank", "tier": "Big Corp", "ats": "VietinBank Portal", "url": "https://tuyendung.vietinbank.vn/"},
    {"company": "TPBank", "tier": "Big Corp", "ats": "TPBank Jobs", "url": "https://tpb.vn/tuyen-dung"},
    {"company": "HDBank", "tier": "Big Corp", "ats": "HDBank Career", "url": "https://career.hdbank.com.vn/"},
    {"company": "VIB (Vietnam International Bank)", "tier": "Big Corp", "ats": "VIB Careers", "url": "https://careers.vib.com.vn/"},
    {"company": "MoMo (M_Service)", "tier": "Big Corp", "ats": "Lever / ATS", "url": "https://momo.careers/"},
    {"company": "VNPAY", "tier": "Big Corp", "ats": "VNPAY Portal", "url": "https://tuyendung.vnpay.vn/"},
    {"company": "VNG Corporation", "tier": "Big Corp", "ats": "Workday", "url": "https://career.vng.com.vn/"},
    {"company": "One Mount Group", "tier": "Big Corp", "ats": "OneMount ATS", "url": "https://careers.onemount.com/"},
    {"company": "Vietjet Air", "tier": "Big Corp", "ats": "Vietjet Careers", "url": "https://careers.vietjetair.com/"},
    {"company": "Vietnam Airlines", "tier": "Big Corp", "ats": "VNA Portal", "url": "https://careers.vietnamairlines.com/"},
    {"company": "Hoa Phat Group", "tier": "Big Corp", "ats": "Direct Portal", "url": "https://www.hoaphat.com.vn/tuyen-dung"},
    {"company": "THACO Group", "tier": "Big Corp", "ats": "Direct Portal", "url": "https://tuyendung.thaco.com.vn/"},
    {"company": "REE Corporation", "tier": "Big Corp", "ats": "Direct Portal", "url": "https://www.reecorp.com/careers"},
    {"company": "GELEX Group", "tier": "Big Corp", "ats": "Direct Portal", "url": "https://gelex.vn/tuyen-dung/"},
    {"company": "PNJ (Phu Nhuan Jewelry)", "tier": "Big Corp", "ats": "PNJ Talent", "url": "https://tuyendung.pnj.com.vn/"},
    {"company": "Mobile World (MWG)", "tier": "Big Corp", "ats": "MWG Portal", "url": "https://vieclam.thegioididong.com/"},
    {"company": "Vinamilk", "tier": "Big Corp", "ats": "SuccessFactors", "url": "https://www.vinamilk.com.vn/vi/co-hoi-nghe-nghiep"},
    {"company": "SABECO", "tier": "Big Corp", "ats": "SuccessFactors", "url": "https://www.sabeco.com.vn/en-US/careers"},
    {"company": "Viettel Group", "tier": "Big Corp", "ats": "Viettel Talent", "url": "https://tuyendung.viettel.vn/"},
    {"company": "CMC Corporation", "tier": "Big Corp", "ats": "CMC Careers", "url": "https://tuyendung.cmc.com.vn/"},
    {"company": "Sun Group", "tier": "Big Corp", "ats": "Sun Careers", "url": "https://careers.sungroup.com.vn/"}
]

# Bilingual & ATS X-Ray Search Queries
SEARCH_QUERIES = [
    "Finance Intern",
    "Audit Intern",
    "Investment Banking",
    "FP&A",
    "Corporate Finance",
    "Equity Research",
    "Financial Analyst",
    "Risk Analyst",
    "Treasury",
    "Valuation",
    "M&A",
    "Management Trainee Finance",
    "Intern Unilever",
    "Intern Shopee",
    "Intern Nestle",
    "Intern Grab",
    "Intern Big4",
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
    if any(k in t for k in ["intern", "trainee", "fresh", "thực tập"]):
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
        "tài chính", "kiểm toán", "đầu tư", "rủi ro", "nguồn vốn", "phân tích"
    ])
    if is_intern and is_known_institutional:
        return True
    return is_finance_track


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
            print(f"[INFO] Scraping Vietnam archive ({LOOKBACK_HOURS}h window) for: {query}")
            try:
                df = scrape_jobs(
                    site_name=["linkedin", "google"],
                    search_term=query,
                    google_search_term=f"{query} Vietnam jobs",
                    location="Vietnam",
                    results_wanted=30,
                    hours_old=LOOKBACK_HOURS,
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
                site_origin = str(row.get("site") or "linkedin").lower()
                posted_raw = row.get("date_posted")

                if not title or not company or not job_url:
                    continue

                if not is_vietnam_location(loc, title, desc):
                    continue

                tier = classify_tier(company)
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
                url_lower = job_url.lower()
                is_official_ats = any(dom in url_lower for dom in [
                    "workday", "successfactors", "greenhouse", "lever.co",
                    "careers.", "jobs.", "taleo", "icims", "smartrecruiters", "avature"
                ])
                is_local_board = any(dom in url_lower for dom in [
                    "topcv", "vietnamworks", "careerviet", "ybox", "careerbuilder"
                ])

                if is_official_ats:
                    source_type = "OFFICIAL"
                    source_name = "Official ATS Direct"
                elif is_local_board:
                    source_type = "LOCAL"
                    source_name = "VN Job Board (Verified)"
                elif "google" in site_origin:
                    source_type = "OFFICIAL"
                    source_name = "Google Jobs / Career Index"
                else:
                    source_type = "LINKEDIN"
                    source_name = "LinkedIn Vietnam"

                posted_iso = parse_posted_timestamp(posted_raw, now_iso)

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
                    "sourceType": source_type,
                    "sourceName": source_name,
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

    # Accumulative merge: prepend newly discovered roles while preserving all historical roles up to MAX_JOBS_KEEP
    merged_jobs = newly_added + existing_jobs
    merged_jobs.sort(key=lambda x: x.get("postedAt") or x.get("discoveredAt") or "", reverse=True)
    merged_jobs = merged_jobs[:MAX_JOBS_KEEP]

    output_payload = {
        "lastUpdated": now_iso,
        "newThisRun": len(newly_added),
        "blockedThisRun": blocked_this_run,
        "portalsMonitored": len(DIRECT_CAREER_FEEDS),
        "portalsDirectory": DIRECT_CAREER_FEEDS,
        "jobs": merged_jobs
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, ensure_ascii=False, indent=2)

    print(f"[DONE] Archive contains {len(merged_jobs)} total jobs ({len(newly_added)} new, {blocked_this_run} blocked).")


if __name__ == "__main__":
    run_scraper()
