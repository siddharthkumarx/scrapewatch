# README and launch plan

The owner's README rules (sent for build-progress item 26, 2026-12-08). The README follows
them; anything added beyond them is listed in docs/decisions.md D26.

## Readers and goal

Python developers and data teams who run scrapers come first; buyers of a managed data
service second. The README is the author's flagship open-source page: professional, plain
English, with motion. No "expert", "industry-leading", "AI-powered" or "100%": the numbers
speak.

## The real-data rule (permanent; D24)

- Every number, row, log line and screenshot in a public file (README, docs, recipes,
  CHANGELOG, release notes, the PyPI page, images, SVG text, alt text) comes from a committed
  run (`checks/results/<id>/`, docs/benchmarks.md), with its date and a link.
- The words that announce made-up content never appear in public files.
  `tests/test_public_words.py` holds the list and checks README.md, CHANGELOG.md,
  CONTRIBUTING.md, docs/, recipes/, the text of every SVG and (with tesseract) every PNG.
  Write "such as" in prose.
- Independent stores appear by category only (such as "Shopify store, grooming"); the
  practice sites (books.toscrape.com, quotes.toscrape.com, the webscraper.io test sites,
  scrapethissite.com) can be named.

## Order

1. Animated hero SVG from the December run: a scraper run, a page that looks fine but holds
   no data is caught, the run is held and the last good output stays live, cost per 1,000
   usable records.
2. Name, then one quotable first sentence: "scrapewatch is a free, open-source Python library
   and CLI that checks every scraper run: it catches block and captcha pages that look like
   success, holds bad data back, cleans messy values and tells you what each usable record
   cost." Badges: Python versions, CI, coverage, MIT. The PyPI badge only after publishing.
3. Why it exists: the four problems in plain words.
4. Install and a 60-second quick start (`watch()` with httpx, then `scrapewatch check`).
5. What a real run looks like: an animated terminal SVG of `scrapewatch check` (pass, then
   hold) from a committed run, and the framed report screenshot.
6. Features, each with its real number.
7. Integrations: httpx, requests, Playwright, Scrapy, Crawlee; one snippet each, linking to
   recipes/.
8. Benchmarks table, dated and linked to the committed runs.
9. How it compares (an honest table).
10. What it never does.
11. FAQ (5 to 7 questions, a one-sentence answer first).
12. Contributing (how to add a rule), security, licence.
13. See also: scrapeplanner and the live price monitor.
14. One line on SteadyData.
15. A sponsoring line only if the author's GitHub Sponsors page exists (it did not on
    2026-12-08, so there is none).
16. Footer: "Built and maintained by Siddharth Kumar, Founder of SteadyData ·
    https://steadydata.co". The same author line is in pyproject.toml and CITATION.cff.

## Visuals

- Animated SVGs under 1 MB each in docs/images/: `hero.svg`, `terminal.svg`, `pipeline.svg`
  (logos of tools this repository uses, from Simple Icons, CC0; docs/images/LICENSES.md), and
  the report screenshot as a 2x PNG. `assets/social-preview.png` (1280 x 640).
- Canvas rule (docs/maintainers.md): the outermost canvas is #F3F8F7, never white, dark or
  transparent; cards #FFFFFF, border #E2EAE8, radius 14; text colours in D26.
- Motion: CSS only, a 6 to 10 s loop, the last frame held 2 s; reduced motion shows the final
  frame. In a 1000-px viewBox, headings at least 36 px and text at least 30 px, contrast at
  least 4.5:1. Fonts embedded as subsets; no external fonts or scripts.
- `scripts/visuals/build.py` rebuilds every visual from committed run files;
  `tests/test_visuals.py` checks canvas colours, sizes, fonts and reduced motion.

## SEO and the PyPI page

H2s written as real searches; every key number also in text; meaningful alt text and link
text. The PyPI long description is the README with image and link URLs made absolute and
pinned to the release tag at build time (`hatch_build.py`).

## Launch notes

- Publish only after docs/publish-checklist.md is complete.
- First issues for contributors: "add a guard rule for <vendor variant>" with the fixture
  format, and "add a normalizer for <unit>".
