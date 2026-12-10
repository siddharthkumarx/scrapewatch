"""Score a stored battle run again with the current guard rules, without reading any page.

The per-site files of a run keep the features the guard saw (status, allow-listed headers,
cookie names, title, sizes, text length and density, the markers found), never the body.
``reclassify`` builds the features again from them and runs the current rule set, so a new
or changed rule is measured on every page the run read (docs/battle.md, "Re-scored stored
runs"). What the files cannot give, a re-score cannot either:

- A rule that reads the body window (``body_regex``, or a marker the run did not look for)
  cannot match again. A page the stored run labelled through a ``body_regex`` keeps that
  match when the same rule still holds the same expression; a new body rule shows no effect
  until the next run reads the pages.
- A change in how the body is decoded or cut into a window needs the body: such pages keep
  what the run recorded.
"""

from __future__ import annotations

from typing import Any

from scrapewatch.guard.classify import classify_features
from scrapewatch.guard.features import Features
from scrapewatch.guard.rules import GuardRuleSet
from scrapewatch.models import GUARD_LABEL_PRECEDENCE, GuardResult

WINDOW_BYTES = 65536  # the guard's default window, which the battle's reads used
_RANK = {label: i for i, label in enumerate(GUARD_LABEL_PRECEDENCE)}
BODY_SIGNAL = "body ~ "


def features_of(host: str, page: dict[str, Any]) -> Features | None:
    """The guard's features of a stored httpx read, or None when it got no answer."""
    h = page.get("httpx") or {}
    if h.get("status") is None or not h.get("features"):
        return None
    data = dict(h["features"])
    data["request_url"] = f"https://{host}{page['path']}"
    final = h.get("final")
    if final:
        data["final_url"] = f"https:{final}" if final.startswith("//") else f"https://{host}{final}"
    feats = Features.model_validate(data)
    # Not stored (excluded when serialized): the window was cut when the body was longer.
    feats.window_truncated = feats.body_bytes > WINDOW_BYTES
    return feats


def _kept_body_match(stored: dict[str, Any], rules: GuardRuleSet) -> GuardResult | None:
    """The stored result, when it matched on the body and its rule is unchanged there."""
    signals = stored.get("signals") or []
    regexes = [s[len(BODY_SIGNAL) :] for s in signals if s.startswith(BODY_SIGNAL)]
    rule = rules.by_id().get(stored.get("rule_id") or "")
    if not regexes or rule is None or rule.label.value != stored.get("label"):
        return None
    held = {sig.body_regex for g in rule.any for sig in g.all if sig.body_regex}
    if not set(regexes) <= held:
        return None
    return GuardResult(
        label=rule.label,
        vendor=rule.vendor,
        rule_id=rule.id,
        confidence=rule.confidence,
        signals=list(stored.get("signals") or []),
    )


def _key(result: GuardResult, order: dict[str, int]) -> tuple[int, float, int]:
    return (_RANK[result.label], -result.confidence, order.get(result.rule_id or "", len(order)))


def classify_stored(host: str, page: dict[str, Any], rules: GuardRuleSet) -> GuardResult | None:
    """The label the current rules give a stored read; None when it got no answer."""
    feats = features_of(host, page)
    if feats is None:
        return None
    new = classify_features(feats, rules)
    kept = _kept_body_match((page.get("httpx") or {}).get("guard") or {}, rules)
    if kept is None:
        return new
    order = {r.id: i for i, r in enumerate(rules.rules)}
    return kept if _key(kept, order) < _key(new, order) else new


def reclassify(site: dict[str, Any], rules: GuardRuleSet) -> int:
    """Label every stored httpx read of a site again with ``rules``; pages whose label changed.

    The label before is kept as ``label_read`` (what the run itself recorded).
    """
    changed = 0
    for page in site["pages"]:
        result = classify_stored(site["host"], page, rules)
        if result is None:
            continue
        h = page["httpx"]
        h.setdefault("label_read", h.get("label"))
        if result.label.value != h.get("label"):
            changed += 1
        h["label"] = result.label.value
        h["guard"] = result.model_dump(mode="json")
    return changed
