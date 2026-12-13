# Guard rules

The bundled rule set (`src/scrapewatch/guard/rules/guard-rules.yml`, rules_version `2026.12.3`). Format and evaluation: docs/architecture.md section 6. Every rule has a
fixture under `tests/guard/fixtures/`; `pytest tests/guard` (or `scrapewatch rules test`
once the CLI command exists) checks them all.

Signals come from public product signatures only: status codes, header names, cookie names,
widget class names, interstitial titles and script host names. The rules say what answered;
they never describe how to get past it, and rules that do are declined.

When several rules match, the label precedence decides (captcha > challenge > block >
rate_limit > login > consent > redirect > error_page > empty), then confidence, then file order.

| Rule id | Vendor | Label | Confidence | Signal kinds | Notes |
|---|---|---|---|---|---|
| `cloudflare.challenge` | cloudflare | challenge | 0.95 | header `cf-mitigated` / status + header `server` + body marker / status + header `server` + title regex / status + body marker + text length below / status + header `server` + title regex + text length below | Managed or JS challenge interstitial; also at 200 or 202 with under 1,500 characters of visible text (added in 2026.12.3). |
| `cloudflare.turnstile` | cloudflare | captcha | 0.9 | status + header `server` + body marker / status + body marker + title regex | Turnstile widget on a Cloudflare-served interstitial, or on a 200 or 202 page whose title is an interstitial's stock title (added in 2026.12.3). |
| `cloudflare.block` | cloudflare | block | 0.9 | status + header `server` + body marker / status + header `server` + title regex | Firewall block page (error 1020 and similar). |
| `akamai.block` | akamai | block | 0.9 | status + header `server` + title regex / status + body marker / status + body marker + text length below / status + header `server` + title regex + text length below | Edge 'Access Denied' page with an edgesuite reference; also at 200 or 202 with under 1,000 characters of visible text (added in 2026.12.3). |
| `akamai.challenge` | akamai | challenge | 0.85 | body marker / cookie + text length below | Bot Manager interstitial (sec-cpt container or cookie on a short page). |
| `datadome.captcha` | datadome | captcha | 0.95 | status + body marker / header `x-datadome` + body marker / status + body marker + text length below | Interstitial that loads the captcha-delivery widget; also at 200 or 202 with under 1,500 characters of visible text (added in 2026.12.3). |
| `datadome.block` | datadome | block | 0.85 | status + header `x-datadome` / status + cookie + text length below | 403 from a DataDome-protected origin. |
| `human.captcha` | human | captcha | 0.9 | body marker | Human Challenge element on the block page. |
| `human.block` | human | block | 0.85 | status + body marker / status + title regex / status + title regex + text length below | 403 block page carrying the PerimeterX app id; at 200 or 202 the stock title on a short page, never the app id alone, which runs on every page of a protected site (added in 2026.12.3). |
| `imperva.block` | imperva | block | 0.9 | body marker / status + header `x-cdn` / status + title regex + text length below | Incident page with an Incapsula incident id, or the bot-protection block page titled 'Pardon Our Interruption' (Distil Networks, now Imperva; added in 2026.12.3). |
| `imperva.challenge` | imperva | challenge | 0.85 | status + body marker + text length below | Short page that only loads the _Incapsula_Resource script; never an honest 404 or 410, which may carry the same script (changed in 2026.12.1). |
| `f5.block` | f5 | block | 0.85 | status + body marker + text length below | BIG-IP ASM / Advanced WAF default blocking page ('The requested URL was rejected', a support ID), often sent with HTTP 200; never an honest 404 or 410 (added in 2026.12.3). |
| `kasada.challenge` | kasada | challenge | 0.85 | status + body marker / header `x-kasada-ac` + text length below | 429 interstitial that loads the KPSDK script. |
| `generic.challenge.client_challenge` | — | challenge | 0.85 | status + title regex + size below | A small interstitial titled 'Client Challenge' that only runs a script before the page is served (added in 2026.12.1). |
| `aws_waf.challenge` | aws_waf | challenge | 0.95 | header `x-amzn-waf-action` / status + body marker | Challenge action (x-amzn-waf-action: challenge, usually HTTP 202). |
| `aws_waf.captcha` | aws_waf | captcha | 0.95 | header `x-amzn-waf-action` | CAPTCHA action (x-amzn-waf-action: captcha, usually HTTP 405). |
| `aws_waf.block` | aws_waf | block | 0.8 | status + header `x-cache` / status + title regex | CloudFront 403 'request could not be satisfied' (WAF or geo block). |
| `hcaptcha.captcha` | hcaptcha | captcha | 0.8 | status + body marker + text length below | h-captcha widget on a page with little other text; never an honest 404 or 410 (changed in 2026.12.1). |
| `recaptcha.captcha` | recaptcha | captcha | 0.8 | status + body marker + text length below | g-recaptcha widget on a page with little other text; never an honest 404 or 410 (changed in 2026.12.1). |
| `turnstile.captcha` | turnstile | captcha | 0.8 | status + body marker + text length below | cf-turnstile widget on a page with little other text; never an honest 404 or 410 (changed in 2026.12.1). |
| `generic.rate_limit.429` | — | rate_limit | 0.9 | status | HTTP 429 Too Many Requests. |
| `generic.rate_limit.text` | — | rate_limit | 0.7 | status + body marker + text length below / status + body marker + text length below | A short page that says the client is rate limited (never a 404 page that mentions it; changed in 2026.12.0). |
| `generic.block.403` | — | block | 0.5 | status | Any 403 no vendor rule explains. |
| `generic.login.401` | — | login | 0.6 | status | HTTP 401: the page needs credentials. |
| `generic.error_page.5xx` | — | error_page | 0.6 | status | Server error status no vendor rule explains. |
| `generic.login.wall` | — | login | 0.75 | has form password + final url regex / has form password + title regex + text length below | A password form after a redirect to a login path, or on a short sign-in page. |
| `generic.consent.wall` | — | consent | 0.6 | status + body marker + text length below (three markers) | Consent banner text on a 200 page with little other text; a 404 that shows the site's banner is not a consent wall (changed in 2026.12.1). |
| `generic.empty.small_vs_baseline` | — | empty | 0.7 | content type + size below baseline pct + text density below + has captcha widget | HTML under 30% of the usual size for this path, almost no text, no widget. |
| `generic.empty.tiny` | — | empty | 0.6 | status + content type + size below + text length below + has captcha widget | An HTML document under 2,048 bytes with under 200 characters of visible text. |
| `generic.empty.app_shell` | — | empty | 0.5 | status + content type + text length below + has captcha widget | A 200 HTML page the guard read whole with fewer than 20 characters of visible text and no captcha widget: an app shell that only scripts fill in. Never a page longer than the 64 KiB window, nor one whose window could not be decoded (added in 2026.12.2). |
| `generic.empty.no_results` | — | empty | 0.6 | status + content type + body regex / status + content type + text length below + body regex / status + content type + text length below + body regex | A listing that says it has nothing: a stock empty-state sentence of WooCommerce, Magento or BigCommerce, or, on a page with little text, element text such as 'No products found' or '0 items' (added in 2026.12.0). |
| `generic.error_page.title` | — | error_page | 0.65 | status + title regex + text length below / status + title regex | Status 200 but the title names a server error, on a short page; or the title is nothing but 'Server Error', 'Internal Server Error' or 'Error 5xx', on a page of any size (changed in 2026.12.1). |
| `generic.error_page.soft_404` | — | error_page | 0.65 | status + title regex | Status 200 but the title says the page does not exist (soft 404). A 404 counts only as an error code, never as part of a name (changed in 2026.12.0). |
| `generic.redirect.meta_refresh` | — | redirect | 0.7 | status + content type + size below + body regex / status + content type + size below + body regex | A small HTML page whose job is an immediate meta refresh (delay 0) to another URL; a page that reloads itself after a delay is not matched (added in 2026.12.0). |
| `generic.redirect.login` | — | redirect | 0.7 | final url regex | Final URL is a login path. |
| `generic.redirect.geo` | — | redirect | 0.7 | final url regex / final url regex | Final URL is a region selector or a not-available-in-your-country page. |
| `generic.redirect.currency` | — | redirect | 0.6 | final url regex | Final URL switches the store currency. |
| `generic.redirect.consent` | — | redirect | 0.6 | final url regex | Final URL is a consent host or path. |

## Refusal pages with a success status (2026.12.3)

Until 2026.12.2 most vendor groups required status 403 or 503, so the same refusal page sent
with HTTP 200 was labelled `ok` (or `empty` under 2,048 bytes). The 11 Dec audit (finding W-01)
showed seven such pages; rules 2026.12.3 add success-status groups (200 and 202 only, never 404
or 410) that need the vendor's marker or stock title and little visible text.

These groups were written with the audit's seven pages in view, and
`tests/guard/test_success_status_refusals.py` holds those pages: passing them shows only that
each group catches the pages it was written for, not how often such pages are caught. Normal
pages that carry the same vendor words with much text are held `ok` by the same test file. A
catch rate for these pages comes only from battle runs the rules were not written from
(docs/battle.md).

## Adding a rule

1. `scrapewatch guard features saved-response.html --status 403` prints the fixture-safe
   features of a response you saved; keep only what the rule needs.
2. Add the rule to `guard-rules.yml` and bump `rules_version`.
3. Add `tests/guard/fixtures/<rule id>.yml` with `rule`, `expect` and `features`; add a
   negative fixture (`expect: {label: ok}`) when the signal could appear on normal pages.
4. Run `pytest tests/guard`. In the pull request, name the product the signals come from and
   confirm no page body is included.
