"""Metrics, review labels, the publish gate and the issue text of the battle."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from battle.issue import body, new_disagreements
from battle.metrics import (
    build_version,
    compute,
    gate_metrics,
    label_set,
    load_labels,
    public_view,
    revisions,
    wilson,
)
from battle.unseen import RULE, hosts_read_before
from battle.unseen import block as unseen_block


def page(
    role: str, truth: str | None, label: str, *, items: int = 0, key: str | None = None
) -> dict[str, Any]:
    return {
        "role": role,
        "path": "/",
        "robots": "robots.txt",
        "httpx": {
            "status": 200,
            "label": label,
            "wire_bytes": 50_000,
            "items": items,
            "guard": {"rule_id": None},
        },
        "browser": {"status": 200},
        "truth": truth,
        "truth_rule": "rule",
        "review_key": key,
        "edge": "cloudflare",
    }


SITES = [
    {
        "host": "a.test",
        "category": "shopify",
        "pages": [
            page("home", "ok", "ok"),
            page("listing", "ok", "ok", items=20),
            page("past_end", "empty", "ok"),
        ],
    },
    {
        "host": "b.test",
        "category": "docs",
        "pages": [
            page("home", "ok", "ok"),
            page("listing", "ok", "empty", items=5),
            page("past_end", None, "ok", key="k1"),
        ],
    },
    {
        "host": "c.test",
        "category": "blog",
        "stopped": "refused",
        "pages": [page("home", "challenge", "block")],
    },
]


def test_rates_confusion_cost_and_review() -> None:
    m = compute(SITES, {}, listed=3, skipped_terms=2)
    assert m["false_alarm"] == {
        "rate": 0.25,
        "ci95": wilson(1, 4),
        "upper95": wilson(1, 4)[1],  # type: ignore[index]
        "count": 1,
        "base": 4,
        "by_vendor": {"cloudflare": {"count": 1, "base": 4, "rate": 0.25}},
    }
    assert m["catch"]["rate"] == 0.5
    assert m["catch"]["by_label"]["empty"] == {
        "caught": 0,
        "base": 1,
        "rate": 0.0,
        "ci95": wilson(0, 1),
    }
    assert m["catch"]["by_label"]["challenge"]["caught"] == 1
    assert m["cases"]["by_truth"] == {"challenge": 1, "empty": 1, "ok": 4}
    assert m["cases"]["short"]["block"] == {"have": 0, "wanted": 200}
    assert m["sites"]["by_tier"]["public"]["listed"] == 3
    assert m["confusion"]["ok"] == {"empty": 1, "ok": 3}
    assert m["pages"]["in_review"] == 1
    assert m["pages"]["not_read_after_stop"] == 2
    # W-24: the sites the Terms screen left out are counted as sites; no page count is
    # derived from them.
    assert "skipped_terms" not in m["pages"]
    assert m["sites"]["skipped_by_terms"] == 2
    # W-07: the review queue does not show the label the truth will be scored against.
    assert m["review_queue"] == [
        {"host": "b.test", "tier": "public", "category": "docs", "role": "past_end", "key": "k1"}
    ]
    assert m["sites"]["reached"] == 3
    shop = m["cost"]["by_category"]["shopify"]
    assert shop["usable_records"] == 20
    assert shop["usd_per_1000_usable"]["datacenter"] == round(150_000 / 1e9 * 0.8 / 20 * 1000, 6)
    kinds = sorted(d["kind"] for d in m["disagreements"])
    assert kinds == ["false_alarm", "miss"]


def test_review_labels_are_applied(tmp_path: Path) -> None:
    f = tmp_path / "labels.yaml"
    f.write_text(
        "labels:\n  - {key: k1, truth: empty, reason: no rows, host: b.test, page: past_end}\n"
    )
    m = compute(SITES, load_labels(f), listed=3, skipped_terms=0)
    assert m["pages"]["in_review"] == 0
    assert m["pages"]["truth_from_review"] == 1
    assert m["catch"]["by_label"]["empty"]["base"] == 2


def test_gate_promotes_a_full_run_and_holds_a_thin_one(tmp_path: Path) -> None:
    m = compute(SITES, {}, listed=3, skipped_terms=0) | {
        "_reached_hosts": ["a.test", "b.test", "c.test"]
    }
    assert gate_metrics(m, 3, tmp_path / "g1", "battle")
    assert m["gate"]["verdict"] == "pass"
    assert (tmp_path / "g1" / "published" / "metrics.json").exists()
    thin = compute(SITES, {}, listed=10, skipped_terms=0) | {"_reached_hosts": ["a.test", "b.test"]}
    assert not gate_metrics(thin, 10, tmp_path / "g2", "battle")
    assert thin["gate"]["verdict"] == "hold"
    assert not (tmp_path / "g2" / "published" / "metrics.json").exists()


def test_new_disagreements_and_issue_text() -> None:
    m = compute(SITES, {}, listed=3, skipped_terms=0)
    m["run"] = {"id": "battle-2026-12-13", "date": "2026-12-13", "rules_version": "2026.12.0"}
    old = [d for d in m["disagreements"] if d["kind"] == "miss"]
    new = new_disagreements(m["disagreements"], old)
    assert [d["kind"] for d in new] == ["false_alarm"]
    text = body(m, new)
    # W-26: one page in a group could point at one site, so it is not shown by its label.
    assert "| in groups of fewer than 5 pages | | | | 1 |" in text
    assert "| false_alarm |" not in text
    assert "| docs" not in text
    assert "listing" not in text
    assert ".test" not in text  # counts only: no host
    assert "http" not in text  # and no link
    many = body(m, new * 5)
    assert "| false_alarm | ok | empty | - | 5 |" in many
    assert "fewer than" not in many
    assert "| docs" not in many  # no category, tier, page role or vendor in the public text
    assert "cloudflare" not in many


def test_public_view_holds_no_site() -> None:
    m = compute(SITES, {}, listed=3, skipped_terms=0)
    m["run"] = {"id": "battle-2026-12-13", "date": "2026-12-13"}
    pub = public_view(m | {"_reached_hosts": ["a.test"]})
    assert not {"review_queue", "disagreements", "_reached_hosts"} & set(pub)
    assert pub["review"]["disagreements"] == len(m["disagreements"])
    assert ".test" not in json.dumps(pub)


def test_wilson_interval() -> None:
    assert wilson(0, 0) is None
    assert wilson(0, 645) == [0.0, 0.0059]
    low, high = wilson(88, 145)  # type: ignore[misc]
    assert low < 88 / 145 < high
    assert wilson(10, 10)[1] == 1.0  # type: ignore[index]


def test_configured_mode_is_scored_beside_the_guard() -> None:
    from battle.metrics import configured_label, selector_items

    listing = page("listing", "ok", "ok", items=20)
    listing["browser"]["items"] = 20
    listing["httpx"] |= {"items_raw": 20, "text_length_battle": 5000}
    first = listing["httpx"]
    empty_past_end = page("past_end", "empty", "ok")
    empty_past_end["httpx"] |= {"items_raw": 4, "text_length_battle": 1200}
    # the listing's first page again: the store's menus filter left out the grid
    repeat = page("past_end", "ok", "ok")
    repeat["httpx"] |= {"items_raw": 20, "text_length_battle": 5050}
    assert selector_items(repeat["httpx"], first) == 20
    assert selector_items(empty_past_end["httpx"], first) == 0
    assert configured_label("past_end", "ok", empty_past_end["httpx"], 20, first) == "empty"
    assert configured_label("past_end", "ok", repeat["httpx"], 20, first) == "ok"
    # no expectation without items in the browser's read of the first listing page
    assert configured_label("past_end", "ok", empty_past_end["httpx"], 0, first) == "ok"
    # the guard's own problem labels stand; home pages are never configured
    assert configured_label("past_end", "block", empty_past_end["httpx"], 20, first) == "block"
    assert configured_label("home", "ok", empty_past_end["httpx"], 20, first) == "ok"

    sites = [{"host": "a.test", "category": "shopify", "pages": [listing, empty_past_end, repeat]}]
    m = compute(sites, {}, listed=1, skipped_terms=0)
    assert m["catch"]["count"] == 0  # the guard alone misses the empty page
    conf = m["configured"]
    assert conf["pages_with_expectation"] == 3
    assert conf["catch"]["by_label"]["empty"] == {
        "caught": 1,
        "base": 1,
        "rate": 1.0,
        "ci95": wilson(1, 1),
    }
    assert conf["false_alarm"]["count"] == 0
    assert conf["false_alarm"]["base"] == m["false_alarm"]["base"] == 2
    assert "configured" in public_view(m)


def test_run_files_name_the_commit_they_were_read_with() -> None:
    """A run read at a commit on main records 0.2.0+g<sha>, not the bare version string."""
    sha = "0123456789abcdef0123456789abcdef01234567"
    assert build_version("0.2.0", sha) == "0.2.0+g0123456"
    assert build_version("0.2.0", None) == "0.2.0"


def test_a_run_file_says_how_often_and_with_which_labels_it_was_computed() -> None:
    """W-25: a recomputed run file carries its history; the label set names no page."""
    labels = {"k1": {"key": "k1", "truth": "empty"}, "k2": {"key": "k2", "truth": "ok"}}
    first = label_set(labels)
    assert first == {"labels": 2, "sha256": first["sha256"], "unsigned": 2}
    assert len(first["sha256"]) == 16
    assert "k1" not in json.dumps(first)
    signed = {**labels, "k1": {"key": "k1", "truth": "empty", "by": "owner", "at": "2026-12-21"}}
    assert label_set(signed) == {**first, "unsigned": 1}  # who signed changes no truth
    changed = label_set({**labels, "k2": {"key": "k2", "truth": "block"}})
    assert changed["sha256"] != first["sha256"]

    run1 = revisions({}, {"computed": "2026-12-20T10:00:00+00:00", "label_set": first})
    assert [r["revision"] for r in run1] == [1]
    again = revisions(
        {"revisions": run1}, {"computed": "2026-12-27T09:00:00+00:00", "label_set": changed}
    )
    assert [r["revision"] for r in again] == [1, 2]
    assert again[0]["label_set"] != again[1]["label_set"]  # the file says the labels changed
    # A file from before the history existed: its first computation is kept as revision 1.
    old = revisions(
        {"computed": "2026-12-09T08:00:00+00:00"},
        {"computed": "2026-12-27T09:00:00+00:00", "label_set": first},
    )
    assert old[0] == {"revision": 1, "computed": "2026-12-09T08:00:00+00:00", "label_set": None}
    assert old[1]["revision"] == 2


def _stored_run(results: Path, run_id: str, sites: list[dict[str, Any]]) -> None:
    folder = results / run_id / "sites"
    folder.mkdir(parents=True)
    for site in sites:
        (folder / f"{site['host']}.json").write_text(json.dumps(site), "utf-8")


def test_which_pages_count_as_unseen(tmp_path: Path) -> None:
    """W-07: the rule is code. A site an earlier run read is seen; so is an unsigned truth."""
    results = tmp_path / "results"
    never_answered = {"host": "c.test", "pages": [{"role": "home", "httpx": {"status": None}}]}
    _stored_run(results, "battle-2026-12-13", [SITES[0], never_answered])
    _stored_run(results, "battle-2026-12-27", SITES)  # a later run does not count
    (results / "battle-2026-12-13" / "sites" / "broken.json").write_text("{", "utf-8")
    seen = hosts_read_before(results, "battle-2026-12-20")
    assert seen == {"a.test", "broken"}  # c.test was listed and never answered: still new
    assert hosts_read_before(tmp_path / "nothing", "battle-2026-12-20") == set()

    def score(kept: list[dict[str, Any]]) -> dict[str, Any]:
        return compute(kept, labels, listed=3, skipped_terms=0)

    labels = {"k1": {"key": "k1", "truth": "empty"}}
    part = unseen_block(SITES, seen, labels, score)
    assert part["rule"] == RULE
    assert (part["sites_new"], part["sites_seen_before"]) == (2, 1)
    assert part["pages_unsigned_truth"] == 1  # k1 was decided by hand and is not signed
    assert part["pages"] == 3  # b.test home and listing, c.test home
    assert (part["false_alarm"]["count"], part["false_alarm"]["base"]) == (1, 2)
    assert (part["catch"]["count"], part["catch"]["base"]) == (1, 1)

    labels = {"k1": {"key": "k1", "truth": "empty", "by": "owner", "at": "2026-12-21"}}
    signed = unseen_block(SITES, seen, labels, score)
    assert signed["pages_unsigned_truth"] == 0
    assert signed["pages"] == 4
    assert (signed["catch"]["count"], signed["catch"]["base"]) == (1, 2)

    whole = compute(SITES, labels, listed=3, skipped_terms=0)
    assert whole["pages"]["scored"] == 7  # the run's own numbers are not touched by the rule
    assert unseen_block(SITES, seen, labels, score, rescored=True)["pages"] == 0
    assert unseen_block(SITES, None, labels, score)["why_none"].startswith("the earlier runs")
    assert unseen_block(SITES, set(), labels, score)["pages"] == 7  # a first run: all unseen
