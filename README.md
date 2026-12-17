# Bengaluru Startup Jobs — Heatmap

A static, light-theme startup hiring heatmap tracking verified open Bengaluru roles across 60 startups using official public ATS boards (Greenhouse, Ashby, Lever, Kula, Workable, and Breezy).

## Features
- **Green Heatmap Grid**: Rounded company cards shaded by open Bengaluru vacancy tiers (`20+`, `10–19`, `5–9`, `1–4`, `0 Open Jobs`, `Data Unavailable`).
- **Logos with Letter-Tile Fallback**: Loads each company's official domain logo and automatically falls back to a coloured letter tile if a logo fails to load.
- **Filters & Sorting**: Search by company, sector, or job title; filter across 12 department pills (`Finance`, `FP&A`, `Accounting`, `HR`, `Sales`, `Marketing`, `Product`, `Engineering`, `Operations`, `Legal`, `Customer Support`, `Other`); sort by `Most vacancies first`; and toggle `Currently hiring only`.
- **Verified Job Links**: Clicking any card shows open Bengaluru positions with direct `Apply ↗` links and the company's official careers page.
- **Automated Daily Refresh**: GitHub Actions fetches fresh data every morning at `07:30 IST` (`02:00 UTC`), validates `data/jobs.json`, commits any changes, and redeploys GitHub Pages automatically.

## Rules & Ethics
- Uses only official public ATS JSON APIs and `Allow: /` career portals.
- Respects `robots.txt` (including `Crawl-delay: 1` on Lever and avoiding `/api/` on Kula) and polite rate limits.
- Excludes LinkedIn and Naukri; never invents jobs or timestamps.
- Zero backend servers, zero databases, zero API keys or secrets.
