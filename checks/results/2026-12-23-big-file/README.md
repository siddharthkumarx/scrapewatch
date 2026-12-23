# 2026-12-23-big-file

Time and memory of `scrapewatch check` on a file of 100,000 and of 1,000,000 rows.

    python benchmarks/big_file.py --rows 100000 1000000 --out checks/results/2026-12-23-big-file

Run by hand on the machine of the night run of 23 December 2026 (four cores, another job
running beside it), not by the checks workflow, and without any network: the feed is made
up by the script. `seconds` is the whole command, Python's start included; `peak_rss_mib`
is the most memory the process held.
