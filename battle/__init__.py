"""The battle test: scrapewatch's guard on real public sites, every week (docs/battle.md).

Detection only. Every read is polite (robots.txt for every URL, one request every 2 seconds
per host, at most 6 page reads per site per run, a user agent that names the project) and a
refused host is never retried in the same run. No page body is stored anywhere.
"""
