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

1. Name, one quotable first sentence, badges (the battle badge reads its numbers and date from
   proof/README.md, so it follows every battle run).
2. The hero SVG from the December run: a page that looks fine but holds no data is caught,
   the run is held and the last good output stays live.
3. Install and a 60-second quick start (`watch()` with httpx, then `scrapewatch check`). Then
   one small line on who builds it.
4. What a real run looks like: the terminal SVG of `scrapewatch check` (pass, then hold) from
   a committed run, and the framed report screenshot.
5. What it does, one line per feature; the problems and the detail are in docs/features.md,
   the code per framework in docs/integrations.md.
6. The battle section, written by `scripts/visuals/battle_visual.py`.
7. Benchmarks in one paragraph (tables in docs/benchmarks.md); the honest comparison table is
   in docs/comparison.md.
8. What it never does, FAQ, contributing, security, licence, see also.
9. A sponsoring line only if the author's GitHub Sponsors page exists (it did not on
   2026-12-08, so there is none).

## Visuals

- Animated SVGs under 1 MB each in docs/images/: `hero.svg`, `terminal.svg`, `pipeline.svg`
  (logos of tools this repository uses, from Simple Icons, CC0; assets/LICENSES.md), and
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
