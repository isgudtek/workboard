#!/usr/bin/env python3
"""Scrape, normalize and rank AI training / data annotation jobs.

The scraper is intentionally defensive: every platform runs inside its own
try/except block, so a layout change, timeout or network error on one site
never prevents the remaining platforms from being collected.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from typing import Any, Callable, Iterator
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit, urlunsplit

try:
    from config import (
        MAX_SCROLL_STEPS,
        NAVIGATION_TIMEOUT_MS,
        OUTPUT_PATH,
        PLATFORM_ORDER,
        PLATFORMS,
        README_CATEGORY_NAME,
        README_CATEGORY_SLUG,
        README_FALLBACK_URL,
        README_JOB_LIMIT,
        README_MARKER_END,
        README_MARKER_START,
        README_PATH,
        RENDER_WAIT_MS,
        REQUEST_TIMEOUT,
        USER_AGENT,
    )
except ImportError:  # pragma: no cover - allows `python -m scraper.scraper`
    from scraper.config import (  # type: ignore
        MAX_SCROLL_STEPS,
        NAVIGATION_TIMEOUT_MS,
        OUTPUT_PATH,
        PLATFORM_ORDER,
        PLATFORMS,
        README_CATEGORY_NAME,
        README_CATEGORY_SLUG,
        README_FALLBACK_URL,
        README_JOB_LIMIT,
        README_MARKER_END,
        README_MARKER_START,
        README_PATH,
        RENDER_WAIT_MS,
        REQUEST_TIMEOUT,
        USER_AGENT,
    )

LOGGER = logging.getLogger("ai-jobs-scraper")

PAY_FALLBACK = "Pay not listed"

CATEGORIES = {
    "engineering-coding": "Engineering & Coding",
    "language-translation": "Language & Translation",
    "healthcare-medical": "Healthcare & Medical",
    "finance-accounting": "Finance & Accounting",
    "legal": "Legal",
    "design-creative-media": "Design, Creative & Media",
    "general-annotation": "General Annotation",
}

REGIONS = {
    "open-worldwide": "Open Worldwide",
    "north-america": "North America",
    "europe": "Europe",
    "asia": "Asia",
    "latin-america": "Latin America",
}

# Ordered keyword rules. First matching category wins; general-annotation is
# the fallback for generalist / evaluator roles.
CATEGORY_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "engineering-coding",
        (
            "software",
            "developer",
            "python",
            "coding",
            "code",
            "coder",
            "engineer",
            "engineering",
            "llm",
            "data scientist",
            "data science",
            "programming",
            "programmer",
            "full stack",
            "fullstack",
            "frontend",
            "front end",
            "backend",
            "back end",
            "devops",
            "machine learning",
            "web developer",
            "java",
            "javascript",
            "typescript",
            "react",
            "sql",
            "computer science",
            "data engineer",
            "ml engineer",
            "ai engineer",
            "prompt engineer",
        ),
    ),
    (
        "language-translation",
        (
            "translator",
            "translate",
            "translation",
            "localization",
            "localisation",
            "linguist",
            "bilingual",
            "multilingual",
            "language",
            "spanish",
            "french",
            "german",
            "italian",
            "portuguese",
            "japanese",
            "korean",
            "chinese",
            "mandarin",
            "cantonese",
            "arabic",
            "russian",
            "dutch",
            "polish",
            "turkish",
            "vietnamese",
            "hindi",
            "indonesian",
            "thai",
            "interpreter",
            "interpretation",
            "localizer",
        ),
    ),
    (
        "healthcare-medical",
        (
            "physician",
            "doctor",
            "nurse",
            "nursing",
            "medical",
            "clinical",
            "biology",
            "biologist",
            "pharmacy",
            "pharmacist",
            "healthcare",
            "health care",
            "dentist",
            "dental",
            "medicine",
            "therapist",
            "therapy",
            "psychology",
            "psychologist",
            "biomedical",
            "anatomy",
            "pharmacology",
            "veterinary",
            "veterinarian",
            "radiology",
            "pathology",
            "surgeon",
            "surgery",
        ),
    ),
    (
        "finance-accounting",
        (
            "finance",
            "financial",
            "accounting",
            "accountant",
            "tax",
            "audit",
            "auditor",
            "investment",
            "investing",
            "economics",
            "economist",
            "bookkeeping",
            "bookkeeper",
            "cpa",
            "cfa",
            "fintech",
            "banking",
            "portfolio",
            "equity research",
            "private equity",
            "venture capital",
            "payroll",
            "actuary",
            "actuarial",
        ),
    ),
    (
        "legal",
        (
            "lawyer",
            "attorney",
            "legal",
            "law",
            "paralegal",
            "counsel",
            "litigation",
            "contract review",
            "compliance",
            "jurisprudence",
            "judicial",
            "patent",
        ),
    ),
    (
        "design-creative-media",
        (
            "photographer",
            "photography",
            "photo",
            "video",
            "audio",
            "design",
            "designer",
            "creative",
            "voice",
            "voiceover",
            "music",
            "musician",
            "illustration",
            "illustrator",
            "graphic",
            "animation",
            "animator",
            "film",
            "editing",
            "editor",
            "podcast",
            "sound",
            "visual",
            "art",
            "artist",
            "ux",
            "ui",
            "user experience",
            "user interface",
            "drawing",
            "3d modeling",
            "motion graphics",
            "cinematography",
            "storyboard",
        ),
    ),
]

# More specific regions are checked before the worldwide fallback.
REGION_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "north-america",
        (
            "united states",
            "usa",
            "us",
            "north america",
            "canada",
            "canadian",
            "us only",
            "us-based",
            "us based",
        ),
    ),
    (
        "europe",
        (
            "europe",
            "european",
            "uk",
            "united kingdom",
            "britain",
            "british",
            "england",
            "germany",
            "france",
            "spain",
            "italy",
            "eu",
            "netherlands",
            "portugal",
            "ireland",
            "switzerland",
            "austria",
            "belgium",
            "sweden",
            "norway",
            "denmark",
            "finland",
            "poland",
            "czech republic",
            "czechia",
            "romania",
            "greece",
            "hungary",
        ),
    ),
    (
        "asia",
        (
            "asia",
            "asian",
            "india",
            "indian",
            "philippines",
            "filipino",
            "japan",
            "japanese",
            "singapore",
            "indonesia",
            "indonesian",
            "pakistan",
            "pakistani",
            "bangladesh",
            "vietnam",
            "vietnamese",
            "thailand",
            "thai",
            "malaysia",
            "malaysian",
            "south korea",
            "korea",
            "korean",
            "china",
            "chinese",
            "taiwan",
            "hong kong",
            "sri lanka",
            "nepal",
        ),
    ),
    (
        "latin-america",
        (
            "latin america",
            "latin american",
            "latam",
            "brazil",
            "brazilian",
            "mexico",
            "mexican",
            "argentina",
            "argentinian",
            "colombia",
            "colombian",
            "chile",
            "chilean",
            "peru",
            "peruvian",
            "venezuela",
            "ecuador",
            "uruguay",
            "paraguay",
            "bolivia",
            "central america",
            "costa rica",
            "panama",
            "guatemala",
            "dominican republic",
        ),
    ),
    (
        "open-worldwide",
        (
            "worldwide",
            "world wide",
            "global",
            "globally",
            "anywhere",
            "any location",
            "all countries",
            "international",
            "remote",
            "work from home",
            "wfh",
            "distributed",
        ),
    ),
]

EXCLUDE_TITLES = {
    "jobs",
    "job",
    "roles",
    "role",
    "careers",
    "career",
    "apply",
    "apply now",
    "view job",
    "view role",
    "view all jobs",
    "view all roles",
    "see all jobs",
    "see all roles",
    "explore jobs",
    "browse jobs",
    "open positions",
    "all jobs",
    "all roles",
    "learn more",
    "join us",
    "join now",
    "sign up",
    "sign in",
    "log in",
    "login",
    "home",
    "about",
    "about us",
    "contact",
    "contact us",
    "privacy",
    "privacy policy",
    "terms",
    "terms of service",
    "blog",
    "pricing",
    "faq",
    "help",
    "support",
    "how it works",
    "get started",
    "book a call",
    "companies",
    "for companies",
    "for talent",
    "mercor",
    "micro1",
    "begun",
    "turing",
    "outlier",
}

TITLE_KEYS = (
    "title",
    "jobTitle",
    "job_title",
    "roleTitle",
    "role_title",
    "roleName",
    "role_name",
    "positionTitle",
    "position",
    "role",
    "name",
)

URL_KEYS = (
    "url",
    "applyUrl",
    "apply_url",
    "jobUrl",
    "job_url",
    "postingUrl",
    "posting_url",
    "externalUrl",
    "applicationUrl",
    "hostedUrl",
    "link",
    "href",
    "path",
)

SLUG_KEYS = ("slug", "jobSlug", "job_slug", "postSlug", "post_slug", "permalink")

DESCRIPTION_KEYS = (
    "descriptionPlain",
    "description_plain",
    "description",
    "shortDescription",
    "short_description",
    "summary",
    "excerpt",
    "overview",
)

LOCATION_KEYS = ("location", "locations", "locationName", "location_name", "workplace", "city", "country")

PAY_KEY_NAMES = {
    "pay",
    "payrate",
    "payrange",
    "payment",
    "salary",
    "salaryrange",
    "compensation",
    "compensationsummary",
    "compensationtiers",
    "compensationtiersummary",
    "rate",
    "hourlyrate",
    "hourlypay",
    "hourlyrange",
    "wage",
    "wagerate",
    "minhourlyrate",
    "maxhourlyrate",
    "minrate",
    "maxrate",
    "minpay",
    "maxpay",
    "hourlymin",
    "hourlymax",
}

JSON_LINK_PREFIXES = {
    "mercor": "https://mercor.com/jobs/",
    "micro1": "https://jobs.micro1.ai/post/",
    "begun": "https://begun.com/jobs/",
    "turing": "https://www.turing.com/jobs/",
    "outlier": "https://outlier.ai/opportunities/",
}

CURRENCY = r"(?:US\s?\$|USD\s?|\$|€|£)"
AMOUNT = r"\d[\d,]*(?:\.\d+)?\s*[kKmM]?"
PAY_RE = re.compile(
    CURRENCY
    + r"\s?"
    + AMOUNT
    + r"(?:\s*(?:-|–|—|\bto\b)\s*"
    + CURRENCY
    + r"?\s?"
    + AMOUNT
    + r")?"
    + r"(?:\s*(?:/|per\s+)\s*(?:hr|hour|hourly|h|mo|month|monthly|yr|year|yearly|annum|week|wk|day|task|project)\b)?",
    re.IGNORECASE,
)
PAY_RANGE_RE = re.compile(
    r"\b\d[\d,]*(?:\.\d+)?\s*(?:-|–|—)\s*\d[\d,]*(?:\.\d+)?\s*(?:/|per\s+)\s*(?:hr|hour|month|mo|year|yr)\b",
    re.IGNORECASE,
)
US_PRONOUN_RE = re.compile(
    r"\b(?:join|contact|about|with|for|follow|email|call|message|tell|help|reach|send|give|let|ask|"
    r"pay|pays|paying|paid|hiring|hire|meet|visit|trust|choose|use|using|work\s+with|partner\s+with)\s+us\b",
    re.IGNORECASE,
)

EXTRACT_LINKS_JS = r"""
(args) => {
  const hostRe = new RegExp(args.hostPattern, 'i');
  const pathRe = new RegExp(args.pathPattern, 'i');
  const exclude = new Set((args.excludeTitles || []).map((t) => t.toLowerCase()));
  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim();
  const seen = new Set();
  const results = [];
  const anchors = Array.from(document.querySelectorAll('a[href]'));
  for (const a of anchors) {
    let url;
    try {
      url = new URL(a.getAttribute('href'), location.href);
    } catch (e) {
      continue;
    }
    if (url.protocol !== 'http:' && url.protocol !== 'https:') continue;
    if (!hostRe.test(url.hostname)) continue;
    if (!pathRe.test(url.pathname)) continue;
    if (url.pathname.replace(/\/+$/, '').length < 2) continue;

    let container = a.closest(
      'article, li, [role="listitem"], [data-testid*="job"], [data-testid*="role"], ' +
      '[class*="jobCard"], [class*="JobCard"], [class*="job-card"], [class*="roleCard"], [class*="RoleCard"]'
    );
    if (!container) {
      let node = a;
      for (let i = 0; i < 2 && node.parentElement; i++) node = node.parentElement;
      container = node;
    }

    let title = '';
    const ownHeading = a.querySelector('h1, h2, h3, h4, h5');
    if (ownHeading) title = clean(ownHeading.innerText);
    if (!title) {
      const lines = (a.innerText || '').split('\n').map(clean).filter(Boolean);
      const candidate = lines.find((line) => line.length > 2 && !exclude.has(line.toLowerCase()));
      if (candidate) title = candidate;
    }
    if (!title && container) {
      const heading = container.querySelector('h1, h2, h3, h4, h5, [class*="title"], [class*="Title"]');
      if (heading) title = clean(heading.innerText);
    }
    if (!title) title = clean(a.getAttribute('aria-label') || a.getAttribute('title') || '');
    title = title.slice(0, 160);
    if (title.length < 3) continue;
    if (exclude.has(title.toLowerCase())) continue;

    let text = '';
    if (container) text = clean(container.innerText).slice(0, 1500);
    if (!text) text = clean(a.innerText).slice(0, 1500);

    const href = url.href;
    const key = (title + '|' + href).toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    results.push({ title, url: href, text });
  }
  return results;
}
"""


# ---------------------------------------------------------------------------
# Generic text / URL helpers
# ---------------------------------------------------------------------------


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def clean_title(value: Any) -> str:
    title = normalize_text(value)
    title = title.strip(" \t\n\r\u00a0|-–—•·,:")
    return title[:160].strip()


def is_plausible_title(title: str) -> bool:
    if not title or len(title) < 3 or len(title) > 160:
        return False
    lowered = title.lower()
    if lowered in EXCLUDE_TITLES:
        return False
    if re.fullmatch(r"[\d\s.,$€£%/-]+", title):
        return False
    return True


def normalize_pay(value: Any) -> str:
    if not value:
        return ""
    pay = normalize_text(value)
    pay = re.sub(r"\s*/\s*", "/", pay)
    return pay.strip(" ,.;|·•")[:80]


def extract_pay(text: Any) -> str:
    if not text:
        return ""
    haystack = normalize_text(text)
    match = PAY_RE.search(haystack)
    if match:
        return normalize_pay(match.group(0))
    match = PAY_RANGE_RE.search(haystack)
    if match:
        return normalize_pay(match.group(0))
    return ""


def keyword_in_text(text: str, keyword: str, allow_suffix: bool) -> bool:
    suffix = r"(?:s|es|ing|ed)?" if allow_suffix else ""
    pattern = r"\b" + re.escape(keyword) + suffix + r"\b"
    return re.search(pattern, text, re.IGNORECASE) is not None


def detect_category(text: str) -> str:
    haystack = normalize_text(text)
    for slug, keywords in CATEGORY_RULES:
        for keyword in keywords:
            if keyword_in_text(haystack, keyword, allow_suffix=True):
                return slug
    return "general-annotation"


def prepare_region_text(text: str) -> str:
    haystack = normalize_text(text).lower()
    haystack = haystack.replace("u.s.a.", " usa ").replace("u.s.", " us ").replace("u.k.", " uk ")
    haystack = US_PRONOUN_RE.sub(" ", haystack)
    return normalize_text(haystack)


def detect_region(text: str) -> str:
    haystack = prepare_region_text(text)
    for slug, keywords in REGION_RULES:
        for keyword in keywords:
            if keyword_in_text(haystack, keyword, allow_suffix=False):
                return slug
    return "open-worldwide"


def canonicalize_url(platform_key: str, raw_url: str) -> str:
    raw_url = normalize_text(raw_url)
    if not raw_url:
        return ""
    try:
        parts = urlsplit(raw_url)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    path = parts.path or "/"
    if platform_key == "micro1" and path.startswith("/post/"):
        parts = parts._replace(scheme="https", netloc="jobs.micro1.ai", fragment="")
    return urlunsplit((parts.scheme, parts.netloc.lower(), path, parts.query, ""))


def host_is(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def is_valid_job_url(platform_key: str, url: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    host = parts.netloc.lower().split(":")[0]
    path = parts.path.rstrip("/") or "/"
    if platform_key == "micro1":
        return host == "jobs.micro1.ai" and path.startswith("/post/") and len(path) > len("/post/")
    if platform_key == "mercor":
        if host_is(host, "mercor.com"):
            return re.search(r"/(?:jobs?|roles?|opportunit\w*|positions?|gigs?|work)/[^/]+", path) is not None
        if host == "jobs.ashbyhq.com":
            return path.lower().startswith("/mercor/")
        return False
    if platform_key == "begun":
        return host_is(host, "begun.com") and re.search(
            r"/(?:jobs?|roles?|opportunit\w*|positions?|openings?|gigs?|careers?|work)/[^/]+", path
        ) is not None
    if platform_key == "turing":
        return host_is(host, "turing.com") and re.search(r"/jobs?/[^/]+", path) is not None
    if platform_key == "outlier":
        return host_is(host, "outlier.ai") and re.search(
            r"/(?:jobs?|opportunit\w*|roles?|tasks?|positions?|gigs?|careers?|work)/[^/]+", path
        ) is not None
    return True


def make_affiliate_url(source_url: str, platform_key: str) -> str:
    affiliate = PLATFORMS[platform_key]["affiliate"]
    mode = affiliate.get("mode")
    if mode == "gateway":
        return str(affiliate.get("url") or source_url)
    if mode == "append_param":
        param = str(affiliate.get("param") or "").strip()
        value = str(affiliate.get("id") or "").strip()
        if not param or not value:
            return source_url
        try:
            parts = urlsplit(source_url)
            query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != param]
            query.append((param, value))
            return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
        except ValueError:
            return source_url
    return source_url


def make_job_id(platform_key: str, title: str, source_url: str) -> str:
    digest = hashlib.sha1(f"{platform_key}|{title.lower()}|{source_url}".encode("utf-8")).hexdigest()[:12]
    return f"{platform_key}-{digest}"


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------------------
# JSON payload extraction helpers
# ---------------------------------------------------------------------------


def iter_dicts(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from iter_dicts(value)
    elif isinstance(node, list):
        for item in node:
            yield from iter_dicts(item)


def flatten_text(value: Any, limit: int = 1600) -> str:
    parts: list[str] = []

    def walk(node: Any) -> None:
        if len(" ".join(parts)) > limit:
            return
        if isinstance(node, str):
            parts.append(node)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            parts.append(str(node))
        elif isinstance(node, dict):
            for item in node.values():
                walk(item)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(value)
    return normalize_text(" ".join(parts))[:limit]


def first_text(node: dict[str, Any], keys: tuple[str, ...]) -> str:
    lowered = {str(k).lower(): v for k, v in node.items()}
    for key in keys:
        value = lowered.get(key.lower())
        if isinstance(value, str):
            text = normalize_text(value)
            if text:
                return text
        elif isinstance(value, dict):
            nested = first_text(value, ("name", "title", "label"))
            if nested:
                return nested
    return ""


def is_pay_key(key: Any) -> bool:
    normalized = re.sub(r"[^a-z]", "", str(key).lower())
    return (
        normalized in PAY_KEY_NAMES
        or normalized.endswith(("pay", "salary", "wage"))
        or normalized.startswith("compensation")
        or "hourlyrate" in normalized
    )


def format_amount(value: float | int) -> str:
    number = float(value)
    if number.is_integer():
        return f"{number:,.0f}"
    return f"{number:,.2f}"


def interval_suffix(interval: Any) -> str:
    text = str(interval or "").lower()
    if "hour" in text or text in {"hr", "hourly", "h"}:
        return "/hr"
    if "month" in text or text in {"mo", "monthly"}:
        return "/mo"
    if "year" in text or "annual" in text or text in {"yr", "yearly"}:
        return "/yr"
    if "week" in text or text == "wk":
        return "/wk"
    if "day" in text:
        return "/day"
    if "task" in text:
        return "/task"
    return ""


def numeric(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    if isinstance(value, str):
        cleaned = value.replace(",", "").strip()
        if re.fullmatch(r"\d+(?:\.\d+)?", cleaned):
            parsed = float(cleaned)
            return parsed if parsed > 0 else None
    return None


def pay_from_compensation(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return extract_pay(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return ""

    def walk(node: Any) -> str:
        if isinstance(node, str):
            return extract_pay(node)
        if isinstance(node, list):
            for item in node:
                found = walk(item)
                if found:
                    return found
            return ""
        if isinstance(node, dict):
            interval = (
                node.get("interval")
                or node.get("intervalType")
                or node.get("interval_type")
                or node.get("period")
                or node.get("payInterval")
            )
            min_value = numeric(
                node.get("minValue", node.get("min_value", node.get("min", node.get("minimum", node.get("minAmount")))))
            )
            max_value = numeric(
                node.get("maxValue", node.get("max_value", node.get("max", node.get("maximum", node.get("maxAmount")))))
            )
            if min_value is not None and (interval or max_value is not None):
                suffix = interval_suffix(interval)
                if max_value is not None and max_value >= min_value:
                    return f"${format_amount(min_value)}–${format_amount(max_value)}{suffix}"
                return f"${format_amount(min_value)}{suffix}"
            for item in node.values():
                found = walk(item)
                if found:
                    return found
        return ""

    found = walk(value)
    if found:
        return found
    return extract_pay(flatten_text(value))


def pay_from_dict(node: dict[str, Any]) -> str:
    for key, value in node.items():
        if is_pay_key(key):
            found = pay_from_compensation(value)
            if found:
                return found
    for key in DESCRIPTION_KEYS:
        value = node.get(key)
        if isinstance(value, str):
            found = extract_pay(value)
            if found:
                return found
    return ""


def record_to_raw(item: dict[str, Any], platform_key: str, base_url: str) -> dict[str, str] | None:
    title = clean_title(first_text(item, TITLE_KEYS))
    if not is_plausible_title(title):
        return None

    link_prefix = JSON_LINK_PREFIXES.get(platform_key, "")
    raw_url = ""
    for key in URL_KEYS:
        lowered = {str(k).lower(): v for k, v in item.items()}
        value = lowered.get(key.lower())
        if isinstance(value, str):
            candidate = normalize_text(value)
            if candidate.startswith(("http://", "https://")):
                raw_url = candidate
                break
            if candidate.startswith(("/", "./")):
                raw_url = urljoin(base_url, candidate)
                break
    if not raw_url:
        lowered = {str(k).lower(): v for k, v in item.items()}
        for key in SLUG_KEYS:
            value = lowered.get(key.lower())
            if isinstance(value, str):
                slug = normalize_text(value).strip("/")
                if re.fullmatch(r"[A-Za-z0-9._~-]{2,160}", slug) and link_prefix:
                    raw_url = link_prefix + slug
                    break
    if not raw_url:
        return None

    url = canonicalize_url(platform_key, raw_url)
    if not url or not is_valid_job_url(platform_key, url):
        return None

    description = ""
    for key in DESCRIPTION_KEYS:
        value = item.get(key)
        if isinstance(value, str) and normalize_text(value):
            description = normalize_text(value)[:1200]
            break
    location = first_text(item, LOCATION_KEYS)
    if location:
        description = f"{description} {location}".strip()

    pay = pay_from_dict(item)
    return {
        "title": title,
        "url": url,
        "pay": pay,
        "description": description or flatten_text(item, 800),
    }


def jobs_from_payload(payload: Any, platform_key: str, base_url: str) -> list[dict[str, str]]:
    raw: list[dict[str, str]] = []
    seen_nodes: set[int] = set()
    for node in iter_dicts(payload):
        if id(node) in seen_nodes:
            continue
        seen_nodes.add(id(node))
        if not any(key.lower() in {str(k).lower() for k in node.keys()} for key in TITLE_KEYS):
            continue
        converted = record_to_raw(node, platform_key, base_url)
        if converted:
            raw.append(converted)
    return raw


def dom_items_to_raw(items: list[dict[str, Any]]) -> list[dict[str, str]]:
    raw: list[dict[str, str]] = []
    for item in items or []:
        title = clean_title(item.get("title"))
        url = normalize_text(item.get("url"))
        text = normalize_text(item.get("text"))
        if not title or not url:
            continue
        raw.append(
            {
                "title": title,
                "url": url,
                "pay": extract_pay(text),
                "description": text[:1400],
            }
        )
    return raw


class JsonCapture:
    """Collect XHR/fetch JSON payloads while a page loads."""

    def __init__(self, page: Any, max_payloads: int = 30) -> None:
        self.page = page
        self.max_payloads = max_payloads
        self.payloads: list[Any] = []
        page.on("response", self._on_response)

    def _on_response(self, response: Any) -> None:
        try:
            if len(self.payloads) >= self.max_payloads:
                return
            request = response.request
            if request.resource_type not in ("xhr", "fetch"):
                return
            headers = response.headers or {}
            content_type = str(headers.get("content-type", "")).lower()
            if "json" not in content_type:
                return
            if response.status < 200 or response.status >= 300:
                return
            data = response.json()
            if data is not None:
                self.payloads.append(data)
        except Exception:
            return


# ---------------------------------------------------------------------------
# Playwright helpers
# ---------------------------------------------------------------------------


def new_page(context: Any) -> Any:
    page = context.new_page()
    page.set_default_timeout(NAVIGATION_TIMEOUT_MS)
    return page


def auto_scroll(page: Any, steps: int = MAX_SCROLL_STEPS) -> None:
    for _ in range(max(1, steps)):
        try:
            page.mouse.wheel(0, 1600)
            page.wait_for_timeout(400)
        except Exception:
            break


def collect_dom_links(page: Any, host_pattern: str, path_pattern: str) -> list[dict[str, str]]:
    items = page.evaluate(
        EXTRACT_LINKS_JS,
        {
            "hostPattern": host_pattern,
            "pathPattern": path_pattern,
            "excludeTitles": sorted(EXCLUDE_TITLES),
        },
    )
    return dom_items_to_raw(items if isinstance(items, list) else [])


def collect_payloads(payloads: list[Any], platform_key: str, base_url: str) -> list[dict[str, str]]:
    raw: list[dict[str, str]] = []
    for payload in payloads:
        try:
            raw.extend(jobs_from_payload(payload, platform_key, base_url))
        except Exception as exc:  # pragma: no cover - malformed payloads are expected
            LOGGER.debug("Skipping malformed %s JSON payload: %s", platform_key, exc)
    return raw


def navigate(page: Any, url: str, wait_ms: int = RENDER_WAIT_MS) -> bool:
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=NAVIGATION_TIMEOUT_MS)
        page.wait_for_timeout(wait_ms)
        return True
    except Exception as exc:
        LOGGER.warning("Navigation to %s failed: %s", url, exc)
        return False


# ---------------------------------------------------------------------------
# Platform scrapers
# ---------------------------------------------------------------------------


def fetch_mercor_ashby_jobs() -> list[dict[str, str]]:
    """Fetch corporate/Ashby roles directly over HTTP."""
    raw: list[dict[str, str]] = []
    try:
        import requests
    except Exception as exc:  # pragma: no cover
        LOGGER.warning("Mercor: requests is unavailable: %s", exc)
        return raw

    headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/html;q=0.9,*/*;q=0.8"}
    try:
        response = requests.get("https://ashbyhq.com", headers=headers, timeout=REQUEST_TIMEOUT)
        LOGGER.info("Mercor: ashbyhq.com responded with HTTP %s", response.status_code)
    except Exception as exc:
        LOGGER.warning("Mercor: GET https://ashbyhq.com failed (continuing): %s", exc)

    org = str(PLATFORMS["mercor"].get("ashby_org") or "mercor")
    api_url = f"https://api.ashbyhq.com/posting-api/job-board/{org}?includeCompensation=true"
    try:
        response = requests.get(api_url, headers=headers, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        payload = response.json()
        for item in payload.get("jobs", []) or []:
            if not isinstance(item, dict):
                continue
            if item.get("isListed") is False:
                continue
            title = clean_title(item.get("title"))
            job_url = normalize_text(item.get("jobUrl") or item.get("applyUrl"))
            if not is_plausible_title(title) or not job_url:
                continue
            description = normalize_text(item.get("descriptionPlain") or item.get("descriptionHtml") or "")
            location = normalize_text(item.get("location") or "")
            pay = pay_from_compensation(item.get("compensation")) or extract_pay(description)
            raw.append(
                {
                    "title": title,
                    "url": job_url,
                    "pay": pay,
                    "description": f"{description} {location}".strip()[:1400],
                }
            )
        LOGGER.info("Mercor: Ashby posting API returned %d jobs", len(raw))
    except Exception as exc:
        LOGGER.warning("Mercor: Ashby posting API failed (continuing): %s", exc)
    return raw


def scrape_mercor(context: Any) -> list[dict[str, str]]:
    raw = fetch_mercor_ashby_jobs()
    page = new_page(context)
    capture = JsonCapture(page)
    try:
        if navigate(page, "https://mercor.com", wait_ms=3500):
            auto_scroll(page, MAX_SCROLL_STEPS)
            raw.extend(
                collect_dom_links(
                    page,
                    host_pattern=r"(?:^|\.)mercor\.com$",
                    path_pattern=r"^/(?:jobs?|roles?|opportunit\w*|positions?|gigs?|work)/[^/]+",
                )
            )
            raw.extend(collect_payloads(capture.payloads, "mercor", "https://mercor.com"))
        if len(raw) < 3:
            if navigate(page, "https://work.mercor.com/", wait_ms=3500):
                auto_scroll(page, MAX_SCROLL_STEPS)
                raw.extend(
                    collect_dom_links(
                        page,
                        host_pattern=r"(?:^|\.)mercor\.com$",
                        path_pattern=r"^/(?:jobs?|roles?|opportunit\w*|positions?|gigs?|work)/[^/]+",
                    )
                )
                raw.extend(collect_payloads(capture.payloads, "mercor", "https://work.mercor.com"))
    finally:
        page.close()
    return raw


def scrape_micro1(context: Any) -> list[dict[str, str]]:
    raw: list[dict[str, str]] = []
    page = new_page(context)
    capture = JsonCapture(page)
    try:
        if navigate(page, "https://micro1.ai", wait_ms=3000):
            for _ in range(3):
                auto_scroll(page, 4)
                page.wait_for_timeout(700)
            raw.extend(
                collect_dom_links(
                    page,
                    host_pattern=r"(?:^|\.)micro1\.ai$",
                    path_pattern=r"^/post/[^/]+",
                )
            )
            raw.extend(collect_payloads(capture.payloads, "micro1", "https://micro1.ai"))
    finally:
        page.close()
    return raw


def scrape_begun(context: Any) -> list[dict[str, str]]:
    raw: list[dict[str, str]] = []
    page = new_page(context)
    capture = JsonCapture(page)
    try:
        if navigate(page, "https://begun.com", wait_ms=3500):
            auto_scroll(page, MAX_SCROLL_STEPS)
            raw.extend(
                collect_dom_links(
                    page,
                    host_pattern=r"(?:^|\.)begun\.com$",
                    path_pattern=r"^/(?:jobs?|roles?|opportunit\w*|positions?|openings?|gigs?|careers?|work)/[^/]+",
                )
            )
            raw.extend(collect_payloads(capture.payloads, "begun", "https://begun.com"))
    finally:
        page.close()
    return raw


def scrape_turing(context: Any) -> list[dict[str, str]]:
    raw: list[dict[str, str]] = []
    page = new_page(context)
    capture = JsonCapture(page)
    try:
        if navigate(page, "https://turing.com", wait_ms=3500):
            auto_scroll(page, MAX_SCROLL_STEPS)
            next_data = page.evaluate(
                """() => {
                    const el = document.getElementById('__NEXT_DATA__');
                    if (!el || !el.textContent) return null;
                    try { return JSON.parse(el.textContent); } catch (e) { return null; }
                }"""
            )
            if isinstance(next_data, (dict, list)):
                raw.extend(collect_payloads([next_data], "turing", "https://www.turing.com"))
            raw.extend(collect_payloads(capture.payloads, "turing", "https://www.turing.com"))
            raw.extend(
                collect_dom_links(
                    page,
                    host_pattern=r"(?:^|\.)turing\.com$",
                    path_pattern=r"^/jobs/[^/]+",
                )
            )
    finally:
        page.close()
    return raw


def scrape_outlier(context: Any) -> list[dict[str, str]]:
    raw: list[dict[str, str]] = []
    page = new_page(context)
    capture = JsonCapture(page)
    try:
        if navigate(page, "https://outlier.ai", wait_ms=4000):
            for _ in range(2):
                auto_scroll(page, 4)
                page.wait_for_timeout(600)
            raw.extend(collect_payloads(capture.payloads, "outlier", "https://outlier.ai"))
            raw.extend(
                collect_dom_links(
                    page,
                    host_pattern=r"(?:^|\.)outlier\.ai$",
                    path_pattern=r"^/(?:jobs?|opportunit\w*|roles?|tasks?|positions?|openings?|gigs?|careers?|work)/[^/]+",
                )
            )
    finally:
        page.close()
    return raw


SCRAPERS: dict[str, Callable[[Any], list[dict[str, str]]]] = {
    "mercor": scrape_mercor,
    "micro1": scrape_micro1,
    "begun": scrape_begun,
    "turing": scrape_turing,
    "outlier": scrape_outlier,
}


# ---------------------------------------------------------------------------
# Normalization pipeline
# ---------------------------------------------------------------------------


def previous_jobs_index(existing: list[dict[str, Any]]) -> dict[tuple[str, str, str], dict[str, Any]]:
    index: dict[tuple[str, str, str], dict[str, Any]] = {}
    for job in existing:
        if not isinstance(job, dict):
            continue
        platform_slug = str(job.get("platform_slug") or "")
        title = normalize_text(job.get("title")).lower()
        source = str(job.get("source_url") or "")
        if platform_slug and title and source:
            index[(platform_slug, title, source)] = job
    return index


def build_job(
    platform_key: str,
    raw: dict[str, Any],
    now: str,
    previous: dict[tuple[str, str, str], dict[str, Any]],
) -> tuple[dict[str, Any], tuple[bool, int]] | None:
    title = clean_title(raw.get("title"))
    if not is_plausible_title(title):
        return None

    raw_url = raw.get("url")
    if not isinstance(raw_url, str) or not raw_url.strip():
        return None
    source_url = canonicalize_url(platform_key, raw_url.strip())
    if not source_url or not is_valid_job_url(platform_key, source_url):
        return None

    description = normalize_text(raw.get("description")) + " " + normalize_text(raw.get("location"))
    description = normalize_text(description)[:1400]
    url_words = unquote(urlsplit(source_url).path).replace("-", " ").replace("_", " ").replace("/", " ")
    text_for_tags = f"{title} {description} {url_words}"

    category_slug = detect_category(text_for_tags)
    region_slug = detect_region(text_for_tags)
    pay = normalize_pay(raw.get("pay")) or extract_pay(description) or PAY_FALLBACK
    apply_url = make_affiliate_url(source_url, platform_key)

    platform = PLATFORMS[platform_key]
    job: dict[str, Any] = {
        "id": make_job_id(platform_key, title, source_url),
        "title": title,
        "platform": platform["name"],
        "platform_slug": platform["slug"],
        "category": CATEGORIES[category_slug],
        "category_slug": category_slug,
        "region": REGIONS[region_slug],
        "region_slug": region_slug,
        "pay": pay,
        "apply_url": apply_url,
        "source_url": source_url,
        "updated_at": now,
    }

    old = previous.get((platform["slug"], title.lower(), source_url))
    if old:
        old_comparable = {k: v for k, v in old.items() if k != "updated_at"}
        new_comparable = {k: v for k, v in job.items() if k != "updated_at"}
        old_updated = old.get("updated_at")
        if old_comparable == new_comparable and isinstance(old_updated, str) and old_updated:
            job["updated_at"] = old_updated

    score = (pay != PAY_FALLBACK, len(description))
    return job, score


def normalize_fresh_jobs(
    raw_by_platform: dict[str, list[dict[str, Any]]],
    existing: list[dict[str, Any]],
    now: str,
) -> dict[str, list[dict[str, Any]]]:
    previous = previous_jobs_index(existing)
    fresh: dict[str, list[dict[str, Any]]] = {key: [] for key in PLATFORM_ORDER}
    for platform_key in PLATFORM_ORDER:
        chosen: dict[tuple[str, str, str], tuple[dict[str, Any], tuple[bool, int]]] = {}
        for raw in raw_by_platform.get(platform_key) or []:
            if not isinstance(raw, dict):
                continue
            try:
                built = build_job(platform_key, raw, now, previous)
            except Exception as exc:  # pragma: no cover - defensive per-record guard
                LOGGER.debug("Skipping malformed %s record: %s", platform_key, exc)
                continue
            if not built:
                continue
            job, score = built
            dedup_key = (platform_key, str(job["title"]).lower(), str(job["source_url"]))
            if dedup_key not in chosen or score > chosen[dedup_key][1]:
                chosen[dedup_key] = (job, score)
        fresh[platform_key] = [job for job, _ in chosen.values()]
    return fresh


def is_valid_stored_job(job: Any) -> bool:
    if not isinstance(job, dict):
        return False
    required = (
        "id",
        "title",
        "platform",
        "platform_slug",
        "category",
        "category_slug",
        "region",
        "region_slug",
        "pay",
        "apply_url",
        "updated_at",
    )
    return all(isinstance(job.get(field), str) and job.get(field) for field in required)


def sort_jobs(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    order = {key: index for index, key in enumerate(PLATFORM_ORDER)}

    def sort_key(job: dict[str, Any]) -> tuple[int, str, str]:
        return (
            order.get(str(job.get("platform_slug") or ""), len(order)),
            str(job.get("title") or "").lower(),
            str(job.get("source_url") or job.get("apply_url") or ""),
        )

    return sorted(jobs, key=sort_key)


def load_existing(output_path: Any) -> list[dict[str, Any]]:
    try:
        with open(output_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, list):
            return [job for job in data if isinstance(job, dict)]
        LOGGER.warning("Existing %s is not a JSON array; ignoring it", output_path)
    except FileNotFoundError:
        LOGGER.info("No existing job file at %s", output_path)
    except Exception as exc:
        LOGGER.warning("Could not parse existing %s: %s", output_path, exc)
    return []


def write_jobs_if_changed(output_path: Any, jobs: list[dict[str, Any]]) -> bool:
    serialized = json.dumps(jobs, indent=2, ensure_ascii=False) + "\n"
    try:
        previous = output_path.read_text(encoding="utf-8")
    except Exception:
        previous = ""
    if serialized == previous:
        LOGGER.info("jobs.json is already up to date (%d jobs)", len(jobs))
        return False
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(serialized, encoding="utf-8")
    LOGGER.info("Wrote %d jobs to %s", len(jobs), output_path)
    return True


def run_playwright_scrapers() -> dict[str, list[dict[str, Any]]]:
    from playwright.sync_api import sync_playwright

    raw_by_platform: dict[str, list[dict[str, Any]]] = {key: [] for key in PLATFORM_ORDER}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            user_agent=USER_AGENT,
            viewport={"width": 1440, "height": 900},
            locale="en-US",
            timezone_id="UTC",
        )
        context.set_default_timeout(NAVIGATION_TIMEOUT_MS)
        try:
            for platform_key in PLATFORM_ORDER:
                scraper = SCRAPERS[platform_key]
                try:
                    raw_items = scraper(context) or []
                    raw_by_platform[platform_key] = raw_items
                    LOGGER.info("[%s] collected %d raw listings", platform_key, len(raw_items))
                except Exception as exc:
                    LOGGER.exception("[%s] scraper failed (continuing with other platforms): %s", platform_key, exc)
                    raw_by_platform[platform_key] = []
        finally:
            try:
                context.close()
            finally:
                browser.close()
    return raw_by_platform


# ---------------------------------------------------------------------------
# README generation
# ---------------------------------------------------------------------------


def resolve_web_app_url() -> str:
    explicit = os.environ.get("WEB_APP_URL", "").strip()
    if explicit:
        return explicit.rstrip("/") + "/"
    site = os.environ.get("SITE_URL", "").strip().rstrip("/")
    base = os.environ.get("BASE_PATH", "").strip()
    if site:
        base_clean = base.strip("/")
        if base_clean:
            return f"{site}/{base_clean}/"
        return f"{site}/"
    repository = os.environ.get("GITHUB_REPOSITORY", "").strip()
    if "/" in repository:
        owner, name = repository.split("/", 1)
        owner = owner.strip().lower()
        name = name.strip()
        if owner and name:
            if name.lower() == f"{owner}.github.io":
                return f"https://{owner}.github.io/"
            return f"https://{owner}.github.io/{name}/"
    return README_FALLBACK_URL.rstrip("/") + "/"


def markdown_escape_text(value: Any) -> str:
    text = normalize_text(value)
    text = text.replace("\\", "\\\\").replace("|", "\\|")
    text = text.replace("[", "\\[").replace("]", "\\]")
    text = text.replace("*", "\\*").replace("_", "\\_").replace("`", "\\`")
    text = text.replace("<", "&lt;").replace(">", "&gt;")
    return text or "Not listed"


def markdown_url(value: Any) -> str:
    url = str(value or "").strip()
    return (
        url.replace(" ", "%20")
        .replace("(", "%28")
        .replace(")", "%29")
        .replace("|", "%7C")
        .replace("<", "%3C")
        .replace(">", "%3E")
    )


def latest_readme_jobs(jobs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    matching = sort_jobs(
        [job for job in jobs if isinstance(job, dict) and job.get("category_slug") == README_CATEGORY_SLUG]
    )
    ordered = sorted(matching, key=lambda job: str(job.get("updated_at") or ""), reverse=True)
    return ordered[:README_JOB_LIMIT], len(matching)


def build_readme_block(jobs: list[dict[str, Any]], web_url: str) -> str:
    latest, total = latest_readme_jobs(jobs)
    safe_web_url = markdown_url(web_url)
    category_label = README_CATEGORY_NAME.lower()
    lines = [
        README_MARKER_START,
        f"### Latest {README_CATEGORY_NAME} jobs",
        "",
        f"**[Open the full searchable job board →]({safe_web_url})**",
        "",
        "Search every open role and filter by platform, role category, and region on GitHub Pages.",
        "",
    ]

    if latest:
        lines.extend(
            [
                "| Role | Platform | Pay | Apply |",
                "| --- | --- | --- | --- |",
            ]
        )
        for job in latest:
            title = markdown_escape_text(job.get("title"))
            platform = markdown_escape_text(job.get("platform"))
            pay = markdown_escape_text(job.get("pay"))
            apply_url = markdown_url(job.get("apply_url"))
            lines.append(f"| [{title}]({apply_url}) | {platform} | {pay} | [Apply →]({apply_url}) |")
        lines.append("")
        role_word = "role" if total == 1 else "roles"
        if total > len(latest):
            lines.append(
                f"Showing the {len(latest)} most recently updated of {total} open {category_label} {role_word}. "
                f"[See all {total} roles →]({markdown_url(web_url + '#jobs')})"
            )
        else:
            lines.append(
                f"{total} open {category_label} {role_word}. Listings refresh automatically twice a day."
            )
    else:
        lines.append(
            f"No {category_label} roles are listed right now. "
            f"[Browse all open roles →]({safe_web_url})"
        )

    lines.extend(
        [
            "",
            "_Apply links may be affiliate links. They cost you nothing extra and help keep this board free._",
            README_MARKER_END,
        ]
    )
    return "\n".join(lines)


def update_readme(readme_path: Any, jobs: list[dict[str, Any]], web_url: str) -> bool:
    block = build_readme_block(jobs, web_url)
    try:
        existing = readme_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        existing = ""
    except Exception as exc:
        LOGGER.warning("Could not read %s: %s", readme_path, exc)
        existing = ""

    start_index = existing.find(README_MARKER_START)
    end_index = existing.find(README_MARKER_END)
    if start_index != -1 and end_index != -1 and end_index > start_index:
        updated = existing[:start_index] + block + existing[end_index + len(README_MARKER_END) :]
    elif existing.strip():
        updated = existing.rstrip() + "\n\n" + block + "\n"
    else:
        updated = (
            "# AI Training Jobs\n\n"
            "A free, automated job board for remote AI training, data annotation, and model evaluation roles.\n\n"
            + block
            + "\n"
        )

    if updated == existing:
        LOGGER.info("%s is already up to date", readme_path)
        return False
    try:
        readme_path.parent.mkdir(parents=True, exist_ok=True)
        readme_path.write_text(updated, encoding="utf-8")
        LOGGER.info("Updated README job table in %s", readme_path)
        return True
    except Exception as exc:
        LOGGER.warning("Could not write %s: %s", readme_path, exc)
        return False


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    existing = load_existing(OUTPUT_PATH)
    raw_by_platform = run_playwright_scrapers()
    now = now_iso()
    fresh = normalize_fresh_jobs(raw_by_platform, existing, now)

    if not any(fresh.values()):
        LOGGER.warning("No live jobs were scraped from any platform; keeping existing jobs.json untouched")
        update_readme(README_PATH, existing, resolve_web_app_url())
        return 0

    final_jobs: list[dict[str, Any]] = []
    for platform_key in PLATFORM_ORDER:
        platform_fresh = fresh.get(platform_key) or []
        if platform_fresh:
            final_jobs.extend(platform_fresh)
            continue
        carried = [
            dict(job)
            for job in existing
            if job.get("platform_slug") == platform_key and is_valid_stored_job(job)
        ]
        if carried:
            LOGGER.info("[%s] no fresh listings; carrying forward %d existing jobs", platform_key, len(carried))
            final_jobs.extend(carried)

    final_jobs = sort_jobs(final_jobs)
    if not final_jobs:
        LOGGER.warning("Normalized job list is empty; keeping existing jobs.json untouched")
        return 0

    LOGGER.info("Normalized %d unique jobs across %d platforms", len(final_jobs), len(PLATFORM_ORDER))
    write_jobs_if_changed(OUTPUT_PATH, final_jobs)
    web_url = resolve_web_app_url()
    update_readme(README_PATH, final_jobs, web_url)
    LOGGER.info("Web app URL used for README: %s", web_url)
    return 0


if __name__ == "__main__":
    sys.exit(main())
