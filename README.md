# AI Training Jobs

A zero-cost, fully automated job board for remote AI training, data annotation, and model evaluation roles. The scraper collects listings from Mercor, Micro1, Begun, Turing, and Outlier, normalizes them into a single JSON file, and GitHub Actions rebuilds and deploys the Astro site to GitHub Pages twice a day.

<!-- JOBS:START -->
### Latest Engineering & Coding jobs

**[Open the full searchable job board →](https://YOUR_GITHUB_USERNAME.github.io/YOUR_REPO/)**

Search every open role and filter by platform, role category, and region on GitHub Pages.

| Role | Platform | Pay | Apply |
| --- | --- | --- | --- |
| [Software Engineer – AI Coding Trainer](https://mercor.com/jobs/software-engineer-ai-coding-trainer) | Mercor | $35–$70/hr | [Apply →](https://mercor.com/jobs/software-engineer-ai-coding-trainer) |

1 open engineering & coding role. Listings refresh automatically twice a day.

_Apply links may be affiliate links. They cost you nothing extra and help keep this board free._
<!-- JOBS:END -->

## What this project does

- Scrapes five AI data platforms with Python, `requests`, and Playwright (headless Chromium).
- Deduplicates listings, auto-tags each role into a category and region, and applies affiliate tracking rules.
- Stores all listings in `src/data/jobs.json` with no database or paid infrastructure.
- Builds a static Astro + Tailwind CSS site with live client-side search, filtering, pagination, and programmatic SEO pages for roles, locations, and companies.
- Runs on GitHub Actions on a `0 6,18 * * *` schedule, commits refreshed data, and deploys `dist/` to GitHub Pages.

## Repository layout

```text
.github/workflows/sync-and-deploy.yml   Scheduled scrape, commit, build, and deploy
scraper/config.py                       Platform and affiliate configuration
scraper/scraper.py                      Scrapers, normalization, README table generator
scraper/requirements.txt                Python dependencies
src/data/jobs.json                      Flat JSON job store
src/layouts/BaseLayout.astro            Shared navigation, affiliate disclosure, footer
src/pages/index.astro                   Homepage with search, filters, and quick browse
src/pages/roles/[category].astro        Role category landing pages
src/pages/location/[region].astro       Region landing pages
src/pages/company/[platform].astro      Company profile pages
src/utils/taxonomy.ts                   Slugs, metadata, categories, regions, platforms
README.md                               Project docs and auto-updated job table
```

## Affiliate configuration

Paste your own tracking IDs into `scraper/config.py`. Leave `append_param` IDs as-is if you do not have one yet, but replace the placeholders before publishing.

| Platform | Mode | Configuration |
| --- | --- | --- |
| Mercor | `append_param` | `param: "referralCode"`, `id: "YOUR_MERCOR_ID"` |
| Micro1 | `append_param` | `param: "ref"`, `id: "YOUR_MICRO1_ID"` |
| Begun | `gateway` | `url: "https://begun.com"` |
| Turing | `gateway` | `url: "https://turing.com"` |
| Outlier | `gateway` | `url: "https://outlier.ai"` |

- `append_param` keeps the destination URL and its existing query string, then adds or replaces the configured parameter.
- `gateway` routes every Apply click through the configured URL while the original listing URL is preserved in `source_url`.

## Auto-tagging

Each listing is assigned one role category slug:

`engineering-coding`, `language-translation`, `healthcare-medical`, `finance-accounting`, `legal`, `design-creative-media`, and `general-annotation` (fallback).

Each listing is also assigned one region slug:

`open-worldwide`, `north-america`, `europe`, `asia`, and `latin-america`.

Rules are keyword-based and live in `scraper/scraper.py`. Jobs are deduplicated by `(platform, title, url)`.

## Job data schema

`src/data/jobs.json` is a JSON array of objects:

```json
{
  "id": "mercor-7f3a1c9e2b10",
  "title": "Software Engineer – AI Coding Trainer",
  "platform": "Mercor",
  "platform_slug": "mercor",
  "category": "Engineering & Coding",
  "category_slug": "engineering-coding",
  "region": "Open Worldwide",
  "region_slug": "open-worldwide",
  "pay": "$35–$70/hr",
  "apply_url": "https://mercor.com/jobs/software-engineer-ai-coding-trainer?referralCode=YOUR_MERCOR_ID",
  "source_url": "https://mercor.com/jobs/software-engineer-ai-coding-trainer",
  "updated_at": "2026-12-22T06:00:00Z"
}
```

## README job table

After writing `src/data/jobs.json`, `scraper/scraper.py` regenerates the block between `<!-- JOBS:START -->` and `<!-- JOBS:END -->` above. It lists the 25 most recently updated `engineering-coding` roles with pay rate, platform, and affiliate apply link, plus a prominent link to the full searchable app.

The app URL is resolved in this order:

1. `WEB_APP_URL` environment variable (highest priority, useful for custom domains).
2. `SITE_URL` and `BASE_PATH` environment variables.
3. `GITHUB_REPOSITORY`, producing `https://<owner>.github.io/` for `<owner>.github.io` repos or `https://<owner>.github.io/<repo>/` for project pages.
4. `README_FALLBACK_URL` in `scraper/config.py` when running locally without environment variables.

## Local development

### Run the scraper

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r scraper/requirements.txt
python -m playwright install chromium --with-deps
python scraper/scraper.py
```

Each platform runs in its own error boundary. If a platform fails or returns no listings, the scraper logs the error and carries forward that platform's existing jobs from `src/data/jobs.json` so a transient failure never wipes the board.

### Run the site locally

```bash
npm install
npm run dev
```

Build the static site with:

```bash
npm run build
```

To preview a GitHub Pages project path locally:

```bash
SITE_URL=https://yourname.github.io BASE_PATH=/your-repo npm run build
```

## GitHub Pages deployment

1. Push this project to a GitHub repository whose default branch is `main`.
2. In the repository settings, open **Pages** and set the source to **GitHub Actions**.
3. Run the **Sync jobs and deploy to GitHub Pages** workflow once manually, or wait for the next schedule (`06:00` and `18:00` UTC).
4. The workflow scrapes listings, commits `src/data/jobs.json` and `README.md` when they change, builds with Node 20, and deploys `dist/` using `actions/deploy-pages@v4`.

If you use a custom domain, set a repository variable or workflow environment override named `WEB_APP_URL` so the README table links to the custom domain.

## Notes

- Apply buttons open in a new tab with `rel="nofollow sponsored noopener"`.
- The header and footer display an affiliate disclosure so visitors know apply links may be referral links.
- Each platform's rules, timeouts, and scroll depth are configurable in `scraper/config.py`.
- No paid services, databases, or API keys are required.
