# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private reporting: **Security → Report a
vulnerability** on this repository. You will get an answer within 7 days. Once a fix is
released, the report is credited in the changelog unless you ask otherwise.

In scope: anything that makes scrapewatch store a page body, a cookie value or a secret it
should redact; run code from a rules file (cross-field expressions are parsed, never
`eval`-ed); replace a live output when the publish gate should hold it; or send data
anywhere the user did not configure (scrapewatch has no telemetry).

## Out of scope

Requests to add ways around anti-bot systems, CAPTCHAs or logins are not security reports
and will be declined (CONTRIBUTING.md).
