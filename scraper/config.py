"""Configuration for the AI training job scraper.

Replace the placeholder affiliate IDs with your own tracking IDs.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_PATH = PROJECT_ROOT / "src" / "data" / "jobs.json"

README_PATH = PROJECT_ROOT / "README.md"
README_MARKER_START = "<!-- JOBS:START -->"
README_MARKER_END = "<!-- JOBS:END -->"
README_JOB_LIMIT = 25
README_CATEGORY_SLUG = "engineering-coding"
README_CATEGORY_NAME = "Engineering & Coding"
# Used when neither WEB_APP_URL nor GITHUB_REPOSITORY is available (e.g. local runs).
README_FALLBACK_URL = "https://YOUR_GITHUB_USERNAME.github.io/YOUR_REPO/"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

REQUEST_TIMEOUT = 25
NAVIGATION_TIMEOUT_MS = 45_000
RENDER_WAIT_MS = 3_000
MAX_SCROLL_STEPS = 8

PLATFORMS = {
    "mercor": {
        "name": "Mercor",
        "slug": "mercor",
        "homepage": "https://mercor.com",
        "ashby_org": "mercor",
        "affiliate": {
            "mode": "append_param",
            "param": "referralCode",
            "id": "YOUR_MERCOR_ID",
        },
    },
    "micro1": {
        "name": "Micro1",
        "slug": "micro1",
        "homepage": "https://micro1.ai",
        "affiliate": {
            "mode": "append_param",
            "param": "ref",
            "id": "YOUR_MICRO1_ID",
        },
    },
    "begun": {
        "name": "Begun",
        "slug": "begun",
        "homepage": "https://begun.com",
        "affiliate": {
            "mode": "gateway",
            "url": "https://begun.com",
        },
    },
    "turing": {
        "name": "Turing",
        "slug": "turing",
        "homepage": "https://turing.com",
        "affiliate": {
            "mode": "gateway",
            "url": "https://turing.com",
        },
    },
    "outlier": {
        "name": "Outlier",
        "slug": "outlier",
        "homepage": "https://outlier.ai",
        "affiliate": {
            "mode": "gateway",
            "url": "https://outlier.ai",
        },
    },
}

PLATFORM_ORDER = ["mercor", "micro1", "begun", "turing", "outlier"]
