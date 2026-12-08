# Licences of third-party material in the visuals

The README visuals (`docs/images/*.svg`, `docs/images/report.png`,
`assets/social-preview.png`) are built by `scripts/visuals/build.py` from committed run files
and the sources in `assets/src/`.

## Fonts (SIL Open Font License 1.1)

| Font | Files | Source | Licence |
|---|---|---|---|
| Plus Jakarta Sans | `assets/src/fonts/plus-jakarta-sans-latin-{500,700,800}-normal.woff2` | [@fontsource/plus-jakarta-sans](https://fontsource.org/fonts/plus-jakarta-sans) 5.3.1 | OFL-1.1, `assets/src/fonts/OFL-PlusJakartaSans.txt` |
| IBM Plex Mono | `assets/src/fonts/IBMPlexMono-{Regular,SemiBold}.ttf` | [google/fonts](https://github.com/google/fonts/tree/main/ofl/ibmplexmono) | OFL-1.1, `assets/src/fonts/OFL-IBMPlexMono.txt` |

The SVGs embed glyph subsets of these fonts (base64 WOFF2), as the OFL allows for embedding
in documents.

## Logos (Simple Icons, CC0 1.0)

`assets/src/icons/{python,scrapy,sqlite,pydantic}.svg` come from
[Simple Icons](https://simpleicons.org) 16.40.0 (npm `simple-icons`), released under CC0 1.0
(`assets/src/icons/LICENSE-simple-icons.md`). They appear in `docs/images/pipeline.svg` for
the tools this repository uses: Python, Scrapy (an integration), SQLite (the history store)
and Pydantic (the data model). Simple Icons has no logo for httpx, requests, Playwright or
Crawlee, so those are named in text.

The drawings are CC0, but the logos are trademarks of their owners. They appear only to name
the technology (nominative use); no endorsement by any of them is implied.

## Everything else

The visuals themselves, the build scripts and the run files they read are under this
repository's MIT licence.
