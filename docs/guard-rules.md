# Guard rules

The bundled rule set (`src/scrapewatch/guard/rules/guard-rules.yml`, rules_version `2026.12.5`). Format and evaluation: docs/architecture.md section 6. Every rule has a
fixture under `tests/guard/fixtures/`; `pytest tests/guard` (or `scrapewatch rules test`
once the CLI command exists) checks them all.

Signals come from public product signatures only: status codes, header names, cookie names,
widget class names, interstitial titles and script host names. The rules say what answered;
they never describe how to get past it, and rules that do are declined.

When several rules match, the label precedence decides (captcha > challenge > block >
rate_limit > login > consent > redirect > error_page > empty), then confidence, then file order.
Where a note says "200 or 202", read "any status from 200 to 299" from rules 2026.12.5 on.

| Rule id | Vendor | Label | Confidence | Signal kinds | Notes |
|---|---|---|---|---|---|
| `cloudflare.challenge` | cloudflare | challenge | 0.95 | header `cf-mitigated` / status + header `server` + body marker / status + header `server` + title regex / status + body marker + text length below / status + text length below + body regex | Managed or JS challenge interstitial; also at 200 or 202 with under 1,500 characters of visible text (added in 2026.12.3). Since 2026.12.5 also the script that runs the challenge (`_cf_chl_opt`) on a page with under 1,500 characters of text, at any status but 404 or 410 and under any title; and at 2xx only the stock title in full ('Just a moment...') counts, not a title that starts with the words. |
| `cloudflare.turnstile` | cloudflare | captcha | 0.9 | status + header `server` + body marker / status + body marker + title regex + captcha outside a form | Turnstile widget on a Cloudflare-served interstitial, or on a 200 or 202 page whose title is an interstitial's stock title (added in 2026.12.3). Since 2026.12.5 not when the widget sits in a form with a field to fill in. |
| `cloudflare.block` | cloudflare | block | 0.9 | status + header `server` + body marker / status + header `server` + title regex / status + title regex + body regex / status + size below + body regex | Firewall block page (error 1020 and similar). Since 2026.12.5 also with another status than 403, when the title refuses access and the page holds Cloudflare's error box; and the one line of plain text 'error code: 1020' (1000 to 1099) that a client which is no browser gets. |
| `akamai.block` | akamai | block | 0.9 | status + header `server` + title regex / status + body marker / status + body marker + text length below / status + header `server` + title regex + text length below | Edge 'Access Denied' page with an edgesuite reference; also at 200 or 202 with under 1,000 characters of visible text (added in 2026.12.3). |
| `akamai.challenge` | akamai | challenge | 0.85 | body marker / cookie + text length below / status + text length below + body regex | Bot Manager interstitial (sec-cpt container or cookie on a short page). Since 2026.12.5 also a page with under 600 characters of text that loads the interstitial's script, with no cookie. |
| `datadome.captcha` | datadome | captcha | 0.95 | status + body marker / status + body marker + body regex / status + body marker + text length below | Interstitial that loads a script or a frame from the captcha-delivery host, at any status but an honest 404 or 410; or the host name on a 2xx page with under 200 characters of visible text (1,500 before 2026.12.5: a protected site also names the host in its content security policy). (added in 2026.12.3). |
| `datadome.block` | datadome | block | 0.85 | status + header `x-datadome` / status + cookie + text length below | 403 from a DataDome-protected origin. |
| `human.captcha` | human | captcha | 0.9 | body marker | Human Challenge element on the block page. |
| `human.block` | human | block | 0.85 | status + body marker / status + title regex / status + title regex + text length below | 403 block page carrying the PerimeterX app id; at 200 or 202 the stock title on a short page, never the app id alone, which runs on every page of a protected site (added in 2026.12.3). |
| `imperva.block` | imperva | block | 0.9 | body marker + body regex / body marker + text length below / status + header `x-cdn` / status + title regex + text length below / status + title regex + own text below | Incident page with an Incapsula incident id, or the bot-protection block page titled 'Pardon Our Interruption' (Distil Networks, now Imperva; added in 2026.12.3). Since 2026.12.5 the incident id counts together with the frame that loads it, or on a page with under 600 characters of text (a forum post that quotes it has neither); the title must be 'Pardon Our Interruption' in full, on a page with under 3,000 characters of text or under 500 of its own. |
| `imperva.challenge` | imperva | challenge | 0.85 | status + body marker + text length below | A page that only loads the _Incapsula_Resource script: under 40 characters of visible text (1,000 before 2026.12.5: Imperva puts the same script on every page it serves, a short one too, and the incident page that names an incident id is a block). Never an honest 404 or 410. (changed in 2026.12.1). |
| `f5.block` | f5 | block | 0.85 | status + body marker + own text below | The default blocking page ('The requested URL was rejected', with a support ID), which F5 often sends with HTTP 200, on a page with under 500 characters of text of its own (a forum post that quotes the sentence has more). Never an honest 404 or 410. (added in 2026.12.3). |
| `kasada.challenge` | kasada | challenge | 0.85 | status + body marker / header `x-kasada-ac` + text length below / status + text length below + body regex | 429 interstitial that loads the KPSDK script. Since 2026.12.5 also with another status, on a page with under 200 characters of text that runs the KPSDK script. |
| `generic.challenge.client_challenge` | — | challenge | 0.85 | status + title regex + size below | A small interstitial titled 'Client Challenge' that only runs a script before the page is served (added in 2026.12.1). |
| `aws_waf.challenge` | aws_waf | challenge | 0.95 | header `x-amzn-waf-action` / status + body marker / status + text length below + body regex | Challenge action (x-amzn-waf-action: challenge, usually HTTP 202). Since 2026.12.5 also the interstitial's own script on a page with under 600 characters of text, without the header. |
| `aws_waf.captcha` | aws_waf | captcha | 0.95 | header `x-amzn-waf-action` | CAPTCHA action (x-amzn-waf-action: captcha, usually HTTP 405). |
| `aws_waf.block` | aws_waf | block | 0.8 | status + header `x-cache` / status + title regex | CloudFront 403 'request could not be satisfied' (WAF or geo block). Since 2026.12.5 also with another status, when the title is the stock sentence in full. |
| `hcaptcha.captcha` | hcaptcha | captcha | 0.8 | status + body marker + text length below + captcha outside a form / status + body marker + own text below + captcha outside a form | h-captcha widget on a page with little other text. Not when every widget sits in a form with a field to fill in (a contact, newsletter or sign-in form): the captcha then guards the form and the page is no gate (since 2026.12.5). Never an honest 404 or 410. (changed in 2026.12.1). |
| `recaptcha.captcha` | recaptcha | captcha | 0.8 | status + body marker + text length below + captcha outside a form / status + body marker + own text below + captcha outside a form | g-recaptcha widget on a page with little other text. Not when every widget sits in a form with a field to fill in (a contact, newsletter or sign-in form): the captcha then guards the form and the page is no gate (since 2026.12.5). Never an honest 404 or 410. (changed in 2026.12.1). |
| `turnstile.captcha` | turnstile | captcha | 0.8 | status + body marker + text length below + captcha outside a form / status + body marker + own text below + captcha outside a form | cf-turnstile widget on a page with little other text. Not when every widget sits in a form with a field to fill in (a contact, newsletter or sign-in form): the captcha then guards the form and the page is no gate (since 2026.12.5). Never an honest 404 or 410. (changed in 2026.12.1). |
| `generic.rate_limit.429` | — | rate_limit | 0.9 | status | HTTP 429 Too Many Requests. |
| `generic.rate_limit.text` | — | rate_limit | 0.7 | status + body marker + text length below + own text below / status + title or first heading + own text below / status + text length below + own text below + own-text regex | A short page that says the client is rate limited, or a page that calls itself that in its title or first heading, in ten languages, and holds under 500 characters of text outside links, menus, header and footer (never a 404 page that mentions it). |
| `generic.block.403` | — | block | 0.5 | status | Any 403 no vendor rule explains. |
| `generic.login.401` | — | login | 0.6 | status | HTTP 401: the page needs credentials. |
| `generic.error_page.5xx` | — | error_page | 0.6 | status | Server error status no vendor rule explains: any status from 500 to 599, the CDN origin errors 520 to 530 among them (the whole range since 2026.12.5; a list of known codes before). |
| `generic.error_page.4xx` | — | error_page | 0.5 | status | A client error status no other rule explains: any status from 400 to 499 (the whole range since 2026.12.5, so 419, 420, 444, 460, 498 and other codes outside the standard too). 401, 403, 429 and 451 have their own rules; 404 and 410 stay ok, an honest answer that the page is gone. (added in 2026.12.4). |
| `generic.block.status` | — | block | 0.5 | status | 451 Unavailable For Legal Reasons, and the non-standard 999 some sites send to refuse automated clients (added in 2026.12.4). |
| `generic.error_page.status` | — | error_page | 0.4 | status | A status that is no HTTP answer to a request: below 200, or 600 and above (999 has its own rule). (added in 2026.12.5) |
| `generic.block.notice` | — | block | 0.6 | status + title or first heading + own text below / status + title regex + text length below / status + text length below + own text below + own-text regex | The page calls itself a refusal in its title or first heading ('Access Denied', '403 Forbidden', 'Access Denied \| Shop', 'Sorry, this store is not available in your country'), in ten languages, and holds under 500 characters of text outside links, menus, header and footer: a block notice, bare or inside the site's own frame, whatever status it carries. Never an honest 404 or 410. Also a page whose whole title is the refusal ('Access Denied', '403 Forbidden') and that holds under 2,500 characters of text in all, frame included: the stock page of a server or a firewall, which may explain itself at more length than 500 characters. (added in 2026.12.5) |
| `generic.challenge.notice` | — | challenge | 0.6 | status + title or first heading + own text below / status + text length below + own text below + own-text regex | The page calls itself a browser check in its title or first heading ('Checking your browser', 'Security check'), in ten languages, and holds under 500 characters of text of its own. Never an honest 404 or 410. (added in 2026.12.5) |
| `generic.captcha.notice` | — | captcha | 0.6 | status + title or first heading + own text below | The page asks in its title or first heading whether the visitor is human ('Are you a robot?', 'Verify you are human'), in ten languages, and holds under 500 characters of text of its own. Never an honest 404 or 410. (added in 2026.12.5) |
| `generic.block.json` | — | block | 0.6 | status + JSON error | A JSON answer that reports an error and names a refusal (forbidden, access denied, blocked, captcha, 403). Any status but an honest 404 or 410. (added in 2026.12.5) |
| `generic.rate_limit.json` | — | rate_limit | 0.6 | status + JSON error | A JSON answer that reports an error and names a rate limit (rate limit, too many requests, throttled, quota, 429). (added in 2026.12.5) |
| `generic.login.json` | — | login | 0.6 | status + JSON error | A JSON answer that reports an error and asks for credentials (unauthorized, unauthenticated, authentication or login required, an invalid or expired token or session, 401). (added in 2026.12.5) |
| `generic.error_page.json` | — | error_page | 0.55 | status + JSON error | Status 200 but the body is a JSON document that reports an error: a top-level error, errors, fault or exception with a value, success or ok set to false, a status that is an error word or an HTTP error code, or a code from 400 to 599 beside a message. A GraphQL answer with errors beside data that holds something is not judged. (added in 2026.12.5) |
| `generic.empty.json` | — | empty | 0.55 | status + JSON rows empty | Status 200 and a JSON object whose list of rows (data, items, results, products and the like) is empty and whose count (total, count and the like) says zero. A bare empty array, or an empty list without a count, is not judged: it can be the honest end of a paged list. (added in 2026.12.5) |
| `generic.error.incomplete` | — | error | 0.6 | status + body cut off | The body stops before its end: over 1,024 bytes shorter than its Content-Length (and not compressed), an HTML document that ends inside a tag or a script or with a div, list, table or section still open and neither body nor html closed, or a JSON document without its closing bracket. A page written without the optional closing tags is not matched. (added in 2026.12.5) |
| `generic.error_page.stale` | — | error_page | 0.5 | header `warning` / header `cf-cache-status` / header `x-cache-status` / status + body marker + body regex | A cache says that it served an old copy because the origin did not answer: a Warning header 110 (response is stale) or 111 (revalidation failed), or a cache status header that says STALE, or a banner in the page that says the site is offline and this is a kept copy. An old copy that a cache serves as fresh is not judged: how old is too old depends on the data. (added in 2026.12.5) |
| `generic.login.wall` | — | login | 0.75 | password form + final URL regex / password form + title regex + text length below / status + password form + title or first heading + text length below / status + title or first heading + own text below | A password form after a redirect to a login path, or on a short sign-in page; or a page that calls itself a sign-in page in its title or first heading, in ten languages, and holds little text of its own. |
| `generic.consent.wall` | — | consent | 0.6 | status + body marker + text length below / status + text length below + consent box only / status + title or first heading + own text below | A consent prompt in place of the page: consent banner text on a 200 page with under 300 characters of text (1,500 before 2026.12.5: a short page that shows a cookie bar is no wall); or, in any language, a box whose id or class names cookies or consent while the rest of the page, outside header, menus and footer, holds under 20 characters; or a title or first heading that is a consent prompt, in ten languages, on a page with under 1,500 characters of text of its own. A 404 or other error page that shows the site's banner is not a consent wall. (changed in 2026.12.1). |
| `generic.empty.no_body` | — | empty | 0.6 | status + no body | A page was asked for and the answer has status 200 to 203 or 206 and no byte of body, whatever its content type. In a run this counts for pages fetched with GET only: no body in answer to a beacon, a HEAD or a POST is how those go. (added in 2026.12.5) |
| `generic.empty.small_vs_baseline` | — | empty | 0.7 | content type + size below baseline + text density below + no captcha widget | HTML under 30% of the usual size for this path, almost no text, no widget. |
| `generic.empty.tiny` | — | empty | 0.6 | status + content type + size below + text length below + no captcha widget | An HTML document under 2,048 bytes with under 200 characters of visible text. |
| `generic.empty.app_shell` | — | empty | 0.5 | status + content type + text length below + no captcha widget | A 200 HTML page the guard read whole with fewer than 20 characters of visible text and no captcha widget: an app shell that only scripts fill in. Never a page longer than the 64 KiB window, nor one whose window could not be decoded (added in 2026.12.2). |
| `generic.empty.no_results` | — | empty | 0.6 | status + content type + body marker + body regex + own text below / status + content type + text length below + own text below + own-text regex / status + content type + title or first heading + own text below | A listing that says it has nothing: a stock empty-state sentence of a shop platform (WooCommerce, Magento, BigCommerce), or, on a page with little text, element text such as 'No products found', 'There are no products in the list' or '0 items'. Only text that starts an element counts, never a string in a script, and the sentence must name what a listing holds (products, items, results, quotes, jobs and the like) or be the whole element text ('No teams found.'), so prose such as 'No evidence found of wrongdoing' is not an empty listing (since 2026.12.4). Since 2026.12.5 the sentences are also known in German, French, Spanish, Portuguese, Russian, Japanese, Chinese, Arabic and Hindi; they are read in the page's own markup (not in links, menus, header or footer, so a cart badge that says '0 items' is no empty listing) and 'little text' means under 1,500 characters of the page's own text, so a listing inside a shop's long frame counts (a page with 8,000 characters of visible text or more is not looked at); a count of zero in a table cell is data and not a count of the listing; a stock sentence must be the whole text of its element; a title or first heading that says there are no results, and a list element named for products or results that holds nothing, count as well. (added in 2026.12.0). |
| `generic.error_page.title` | — | error_page | 0.65 | status + title regex + text length below / status + title regex / status + title or first heading + own text below | Status 200 but the title names a server error, on a short page; or the title is nothing but 'Server Error', 'Internal Server Error' or 'Error 5xx', on a page of any size (changed in 2026.12.1). Since 2026.12.5 also a title or first heading that names a server error or maintenance, in ten languages, on a page with under 500 characters of text of its own. |
| `generic.error_page.soft_404` | — | error_page | 0.65 | status + title regex / status + title regex + text length below / status + title or first heading + own text below | Status 200 but the title says the page does not exist (soft 404). On a page of any size the error must be a whole part of the title, between its start or end and a separator ('404', 'Error 404', '404 Not Found', 'Page not found \| Shop', 'Shop - Not Found'); a title that only contains the words ('How to fix error 404 in nginx', '404 Page Design Inspiration', 'File not found - a game review') counts only on a page with under 1,500 characters of text (since 2026.12.4). A 404 counts only as an error code, never as part of a name. Since 2026.12.5 a title or first heading that says so in one of ten languages counts too, on a page with under 500 characters of text of its own (outside links, menus, header and footer). (changed in 2026.12.0). |
| `generic.redirect.meta_refresh` | — | redirect | 0.7 | status + content type + size below + text length below + body regex | A small HTML page whose job is a meta refresh to another URL at once or within five seconds, written with or without 'url=': the data is elsewhere. Such a page has a line of text at most ('Redirecting...'), so one with 500 characters or more to read is not matched (a status board that reloads itself and names its own URL), and neither is a page that reloads itself with a delay and no URL. (added in 2026.12.0). |
| `generic.redirect.login` | — | redirect | 0.7 | final URL regex | Final URL is a login path. The word must end there: /signing-day is no sign-in page. Also the Location of a 3xx that nobody followed, like every final URL rule. |
| `generic.redirect.block` | — | redirect | 0.7 | final URL regex | Final URL is a captcha, block or robot-check path (/captcha, /blocked.html, /access-denied, /bot-check, /are-you-human). The word is the first part of the path, or follows a language (/en/captcha) or one of a few service folders (/errors/captcha): /books/forbidden and /wiki/captcha are pages about the word. Also the Location of a 3xx that nobody followed, like every final URL rule: a client that does not follow redirects gets every page as a 302 to /captcha. (added in 2026.12.5) |
| `generic.redirect.geo` | — | redirect | 0.7 | final URL regex | Final URL is a region selector or a not-available-in-your-country page. |
| `generic.redirect.currency` | — | redirect | 0.6 | final URL regex | Final URL switches the store currency. |
| `generic.redirect.consent` | — | redirect | 0.6 | final URL regex | Final URL is a consent host or path. |
| `generic.redirect.home` | — | redirect | 0.6 | final URL regex | A page deeper in the site was asked for and the answer came from the site's front page: the usual way a shop answers for a page that is gone. The front page under its file name (/index.html, /index.php, /default.aspx) is the front page: asked for by that name and answered at /, nothing moved. (added in 2026.12.5) |
| `generic.redirect.locale` | — | redirect | 0.6 | country or currency changed | The request named a country, language or currency (as the first part of its path, the first label of its host, or in its query) and the final URL names another in the same place: the page of another country. A site that adds a country to a URL that had none is not judged. (added in 2026.12.5) |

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

## Error statuses, redirects and text rules (2026.12.4)

The same audit (findings W-11 to W-13) showed responses the rules got wrong in the other
direction or not at all: error statuses outside 401, 403, 429 and 500 to 504 were `ok` (a run of
nothing but 400, 451 and 520 answers passed); an https upgrade or a trailing slash on a path with
`login`, `auth/`, `?currency=` or `consent` in it was a `redirect`; an article titled "How to fix
error 404 in nginx" was a soft 404, and a short article that starts "No evidence found" an empty
listing. Rules 2026.12.4 label every other 4xx `error_page` (404 and 410 stay `ok`), 451 and 999
`block`, and every 5xx `error_page`; final-URL rules need a real move and a new keyword; the
soft-404 title rule needs the error as a whole part of the title on a long page; and the generic
empty-listing sentence must name what a listing holds or be the whole element text.

These changes were made with the audit's cases in view, and
`tests/guard/test_error_status_and_name_cases.py` holds them. Re-scored on the four stored
battle runs (docs/battle.md), they change no scored page's outcome: six reads with status 422
become `error_page` (five not scored, one challenge that stays a miss). Three reads per run that
the old empty-listing sentence matched (past-end pages, truth `empty`) cannot be re-scored,
because a stored run keeps no body; the next run shows whether the new groups keep them.

## Pages that got `ok` though they were not (2026.12.5)

Rules 2026.12.4 were written from pages that real sites sent. Rules 2026.12.5 come from the
other side: `tests/factory/` builds answers with a known truth (refusals with status 200, 202,
403, 429 and 503, bare, padded with script, and inside a shop's own frame, in ten languages;
login and consent walls, empty listings, soft 404s, pages of another country, cut-off bodies,
stale copies, JSON errors with status 200) and counts every bad one that got `ok`. What that
showed, and what changed:

- **A refusal with a success status in the site's own look.** The content rules were tied to
  status lists and to a short page. They now apply to every status but an honest 404 or 410,
  and they measure the page's own text: what is left without links, menus, header, footer and
  cookie boxes. New rules `generic.block.notice`, `generic.challenge.notice` and
  `generic.captcha.notice`, and new groups in the login, consent, rate-limit, soft-404,
  error-page and empty-listing rules, match a page whose title or first heading is a refusal
  phrase (in English, German, French, Spanish, Portuguese, Russian, Japanese, Chinese, Arabic
  and Hindi) and whose own text is under 500 characters.
- **JSON.** A body that is a JSON document is parsed: an error report with status 200 is
  `block`, `rate_limit`, `login` or `error_page` by its words, a row list that is empty beside
  a count of zero is `empty`.
- **Half a page.** A body that stops before its end is `error` (`generic.error.incomplete`).
- **Another country.** The site's front page in answer to a deeper URL
  (`generic.redirect.home`), and a final URL that names another country, language or currency
  than the request did (`generic.redirect.locale`).
- **A stale copy** that a cache itself marks as stale (`generic.error_page.stale`).
- **Statuses** are classes now: every 5xx, every 4xx but 404 and 410, and a status outside
  100 to 599 (`generic.error_page.status`).
- **An encoding nobody declares.** A body that is neither UTF-8 nor cp1252 is read as
  Latin-1 for its markup, markers and amount of text, and a title that looks mis-decoded is
  read again in thirteen legacy encodings for the `headline` rules.
- **Fewer false alarms.** A captcha widget inside a form that has a field to fill in guards
  that form; a short page with a cookie bar is no consent wall; a vendor's words quoted in a
  forum post are not the vendor's page; a zero in a table cell is not an empty listing;
  Imperva's script on a short page with text of its own is no challenge; the captcha host's
  name in a site's content security policy is no captcha; a page whose title only starts
  with "Just a moment" is no challenge.

**After the outside review of 23 December 2026.** A reviewer who had not seen the factory
spent an hour getting `ok` for pages that were not, and found causes the factory did not
have. Each is fixed with a test (`tests/guard/test_reviewer_pages.py`):

- **A redirect nobody followed.** A 3xx is judged by its `Location`, as a final URL is: a
  client that does not follow redirects got every page as a 302 to `/captcha`, and every one
  was `ok`. New rule `generic.redirect.block` for captcha, block and robot-check paths.
- **No body.** Status 200 and not one byte is `empty` (`generic.empty.no_body`); in a run,
  for pages fetched with GET only.
- **The content type is not believed.** A body that opens like an HTML document is read as
  one under `application/octet-stream`, `application/json` or a header without a value. A
  body handed over as `bytearray` or `memoryview` is read (it raised).
- **JSON that refuses without the word "error".** `{"message": "Forbidden"}`,
  `{"detail": "Request was throttled."}`, `{"success": 0, "message": ...}`, a `captcha` key in
  a small object, GraphQL `errors` beside `data` that is all null, an error report longer
  than the window, and a list cut right after one of its objects. A number that is a
  measurement (`"error": 0.2`) and the state of a job in a record (`"status": "failed"`) are
  no longer errors.
- **The same page, shorter and longer than the window.** A block page was `block` with
  60 KiB of script behind it and `ok` with 70 KiB, because "little text" is unknown on a cut
  window. A cut page that is called `ok` while a rule matched in everything but the amount
  of text is read once more, four windows long.
- **Smaller ones.** A UTF-8 notice under a wrong `charset` header is read as UTF-8; text
  inside `<noscript>` is not text the page shows; a form field hidden by style is no field to
  fill in; a meta refresh counts with a delay of up to five seconds and without `url=`; a
  bare page whose whole title is the refusal may explain itself in up to 2,500 characters;
  the one-line `error code: 1020` is `block`; a status below 0 or above 99,999 is no status.
  And three false alarms: a cart badge named as one (`mini-cart`) is site furniture wherever
  it stands, `/index.html` answered at `/` is no redirect home, and `/p/signing-day` is no
  sign-in page.

**After a second outside test the same day.** A second tester was given those fixes and
looked for good answers they now called bad. He found five causes, each narrowed with a
test (`tests/guard/test_good_answers_stay_ok.py`):

- **A binary download.** An image, a PDF or an archive under its own content type is `ok`
  with the signal "binary body under its own content type: not read". It was `unknown`,
  which counts against a run since 0.3.0, so a run that fetched pages and their images was
  held. Bytes under a text type or under none stay `unknown`.
- **JSON about a record.** The refusal shapes need an object that holds nothing but the
  report (a message, a code, a request id). A stock answer with a `sku` and the message
  "Currently unavailable", a comment that says "blocked", a setting named
  `captcha_provider` and a job record with `"status": "failed"` are data. JSON documents
  one after another are whole.
- **A slug that is the word.** `generic.redirect.block` reads the first part of the path
  (after a language or a service folder at most): `/books/forbidden`, `/drains/blocked/` and
  `/wiki/captcha` are pages.
- **A page that reloads itself.** A meta refresh is a redirect on a page with under 500
  characters to read.
- **A HEAD request.** Its answer has no body, and in a run it is never `empty`.

The numbers of the factory, before and after, are in `docs/reviews/ok-truth-1223.md` and are
reproduced by `python -m tests.factory`. They are counts on made-up pages. They say which
kinds of page the rules now see; they are not a catch rate on real sites and are never quoted
beside one. The first battle run with rules 2026.12.5 is that of 27 December 2026; the numbers in
the README are those of the newest run ([proof/](../proof/)).

### What the guard does not judge

From one answer alone the guard cannot know these, and it says `ok` (or `unknown`):

- An honest 404 or 410 with a not-found page: `ok` (a choice of 2026.12.4; a run that should
  not meet them needs a row-count rule or `guard.expect_items`).
- A page whose title names a 404 as a whole part ("404 Not Found - HTTP reference") is a soft
  404 at any length, so a reference page about the status code is called `error_page`.
- A bare `[]` or `{}`, and an empty JSON list without a count: the honest end of a paged
  list looks the same. Use `min_rows` or the row-count check.
- A site that adds a country to a URL that named none (`/c/shoes` to `/de-de/c/shoes`), and a
  move to another site altogether.
- A page of another country or currency served under the same URL.
- An old copy that a cache serves as fresh: how old is too old depends on the data.
- A good page in an encoding nobody declares that is neither UTF-8 nor cp1252: `unknown`, as
  before. A refusal in such an encoding is seen by its markup, and by its title when that
  reads as a refusal phrase in one of thirteen legacy encodings.
- **A refusal in the site's own words, inside the site's own frame.** This is the largest
  gap. The phrase lists hold the stock sentences of servers, firewalls and shop software. A
  site that writes "Your access has been paused", "Hold up!" or "Members only" above its
  usual menu and footer is called `ok`: the outside reviewer wrote 42 such notices by hand
  and got `ok` for 41. (On five other seeds of the factory about one bad page in 800 was
  missed this way, but the factory draws its notices from word pools the lists were written
  beside, so that count says little about pages nobody has seen.) The net for these is the
  data check: a refusal page has no records, and the row count of the run falls.
- A login wall without a password field, an age gate and a consent wall, each in words of
  the site's own.
- A page that sends the browser elsewhere with a script (`location.href = ...`). An HTTP
  redirect and a meta refresh are seen; a script is not run.
- A body cut between two elements, with nothing left open at the cut and no
  `Content-Length` to hold it against: a flat list of `<p>` rows, a CSV download that ends
  after a row.
- A short page whose title is a consent phrase ("We value your privacy - Help forum", under
  1,500 characters of text of its own) is called a consent wall.
- A notice that lies beyond the window (64 KiB; 256 KiB when the first window holds next to no
  text, or when a rule matched there in all but the amount of text) of a longer page.

And these good pages are called bad:

- A page whose whole title is a refusal phrase and that holds little text of its own: the
  product page of a book titled "Access Denied" is `block`, a record titled "Not Found" is a
  soft 404.
- A complete page of a few hundred bytes is `empty` (`generic.empty.tiny`).
- A results page whose own text says "no results found" in a side box while its hits are all
  links: text inside links is not counted as the page's own, so the page reads as `empty`.
- A truthful answer with no hits (`{"results": [], "count": 0}`) is `empty`: it is. Whether
  that is a fault is for the run's rules to say.

## Adding a rule

1. `scrapewatch guard features saved-response.html --status 403` prints the fixture-safe
   features of a response you saved; keep only what the rule needs.
2. Add the rule to `guard-rules.yml` and bump `rules_version`.
3. Add `tests/guard/fixtures/<rule id>.yml` with `rule`, `expect` and `features`; add a
   negative fixture (`expect: {label: ok}`) when the signal could appear on normal pages.
4. Run `pytest tests/guard`. In the pull request, name the product the signals come from and
   confirm no page body is included.
