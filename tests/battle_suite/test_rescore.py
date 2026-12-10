"""Scoring a stored battle run again with the current guard rules (battle/rescore.py)."""

from __future__ import annotations

from typing import Any

from battle.rescore import classify_stored, features_of, reclassify
from scrapewatch.guard.rules import bundled_rules

NO_RESULTS = bundled_rules().by_id()["generic.empty.no_results"]
STOCK = next(s.body_regex for g in NO_RESULTS.any for s in g.all if s.body_regex)


def stored(status: int | None, features: dict[str, Any], guard: dict[str, Any]) -> dict[str, Any]:
    return {
        "role": "past_end",
        "path": "/shop?page=9",
        "httpx": {
            "status": status,
            "final": "/shop?page=9",
            "features": features,
            "guard": guard,
            "label": guard.get("label", "ok"),
        },
    }


HTML = {"status": 200, "content_type": "text/html", "headers": {"content-type": "text/html"}}


def test_features_are_built_from_the_record_and_the_window_is_known_cut() -> None:
    page = stored(200, HTML | {"body_bytes": 400_000, "text_length": 0}, {"label": "ok"})
    feats = features_of("shop.test", page)
    assert feats is not None
    assert feats.request_url == "https://shop.test/shop?page=9"
    assert feats.final_url == "https://shop.test/shop?page=9"
    assert feats.window_truncated
    assert features_of("shop.test", stored(None, {}, {"label": "error"})) is None


def test_a_new_rule_is_measured_on_the_stored_features() -> None:
    shell = stored(200, HTML | {"body_bytes": 8000, "text_length": 3}, {"label": "ok"})
    long_page = stored(200, HTML | {"body_bytes": 400_000, "text_length": 0}, {"label": "ok"})
    site = {"host": "shop.test", "pages": [shell, long_page]}
    assert reclassify(site, bundled_rules()) == 1
    assert shell["httpx"]["label"] == "empty"
    assert shell["httpx"]["label_read"] == "ok"
    assert shell["httpx"]["guard"]["rule_id"] == "generic.empty.app_shell"
    assert long_page["httpx"]["label"] == "ok"


def test_a_body_match_of_an_unchanged_rule_is_kept() -> None:
    guard = {
        "label": "empty",
        "rule_id": "generic.empty.no_results",
        "signals": ["status in [200]", "content-type text/html*", f"body ~ {STOCK}"],
    }
    page = stored(200, HTML | {"body_bytes": 110_000, "text_length": 2688}, guard)
    result = classify_stored("shop.test", page, bundled_rules())
    assert result is not None
    assert result.rule_id == "generic.empty.no_results"
    # a body match whose expression the rule no longer holds is not kept
    guard["signals"] = ["body ~ no longer in the rules"]
    result = classify_stored("shop.test", page, bundled_rules())
    assert result is not None
    assert result.label.value == "ok"
