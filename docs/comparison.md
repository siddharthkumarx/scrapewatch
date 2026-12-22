# How scrapewatch compares

| | scrapewatch | Spidermon | Great Expectations, pandera, Soda | scrapy-contracts | wafw00f | Paid bandwidth savers |
|---|---|---|---|---|---|---|
| Works without Scrapy | Yes | No (Scrapy only) | Yes | No | Yes | Yes |
| Labels every response (block, captcha, empty) | Yes | No | No | No | Names the WAF vendor | No |
| Checks records against rules | Yes | Yes | Yes | Per callback, offline | No | No |
| Compares a run with earlier runs | Yes | Through stats monitors | Yes (data in a warehouse or frame) | No | No | No |
| Keeps the last good output when a run fails | Yes | No | Through your pipeline | No | No | No |
| Cost per usable record | Yes | No | No | No | No | No |
| Sends no requests of its own | Yes | Yes | Yes | No (fetches the `@url`) | No (sends probes) | No (it is the proxy) |
| Licence | MIT | BSD-3-Clause | Apache-2.0, MIT; Soda Core 4.x proprietary | BSD-3-Clause | BSD-3-Clause | Proprietary |

Spidermon is the better fit for a Scrapy-only team that wants custom monitor classes, and
scrapewatch's Scrapy extension can run next to it. Great Expectations, pandera and Soda are
the better fit for data already in a warehouse or a data frame. The survey behind this table
is in [docs/decisions.md](decisions.md#2-survey-prior-art).
