"""Local, dependency-free sentiment analysis (ADR-021).

A lexicon + rule scorer: no network calls, no downloaded models, no paid
APIs — reviews are analysed on-prem with the standard library only. The
output is deterministic, which is what makes it testable: the same text
always yields the same score, label and themes.

Rules (all documented in ADR-021):

- tokens are lowercase ``[a-z']+`` runs;
- each sentiment word contributes ``±1`` scaled by a modifier found in the
  two preceding tokens (intensifier ×1.5, diminisher ×0.5, negator flips);
- ``score = Σ contribution ÷ Σ |modifier|`` clamped to ``[-1, 1]`` — so a
  single strong word and a pile of weak ones stay comparable;
- label thresholds: ``≥ 0.1`` positive, ``≤ -0.1`` negative, else neutral;
- themes are keyword hits (a review may carry several).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

__all__ = ["Sentiment", "THEMES", "analyze"]

_WORD = re.compile(r"[a-z']+")

POSITIVE: frozenset[str] = frozenset(
    (
        "good",
        "great",
        "excellent",
        "amazing",
        "awesome",
        "love",
        "loved",
        "loving",
        "fantastic",
        "wonderful",
        "perfect",
        "best",
        "fast",
        "faster",
        "smooth",
        "intuitive",
        "easy",
        "helpful",
        "friendly",
        "reliable",
        "stable",
        "affordable",
        "worth",
        "valuable",
        "responsive",
        "bright",
        "clean",
        "simple",
        "powerful",
        "flexible",
        "useful",
        "recommend",
        "recommended",
        "happy",
        "delighted",
        "impressive",
        "seamless",
        "quick",
        "solid",
        "delight",
    )
)

NEGATIVE: frozenset[str] = frozenset(
    (
        "bad",
        "terrible",
        "awful",
        "poor",
        "slow",
        "slower",
        "buggy",
        "broken",
        "confusing",
        "clunky",
        "awkward",
        "expensive",
        "overpriced",
        "worthless",
        "useless",
        "frustrating",
        "hate",
        "hated",
        "horrible",
        "worst",
        "unreliable",
        "unstable",
        "crash",
        "crashes",
        "crashed",
        "error",
        "errors",
        "lag",
        "laggy",
        "missing",
        "lacks",
        "lacking",
        "unhelpful",
        "rude",
        "delayed",
        "outdated",
        "difficult",
        "hard",
        "misleading",
        "disappointing",
    )
)

NEGATORS: frozenset[str] = frozenset(
    ("not", "no", "never", "none", "nothing", "without", "cannot", "cant", "don't", "doesn't", "didn't")
)

INTENSIFIERS: frozenset[str] = frozenset(
    ("very", "extremely", "really", "so", "absolutely", "incredibly", "totally")
)

DIMINISHERS: frozenset[str] = frozenset(("slightly", "barely", "somewhat"))

# Review themes → the words that flag them (single tokens, matched on the
# tokenised text). Keys are the theme names used by the API and the UI.
THEMES: dict[str, tuple[str, ...]] = {
    "pricing": (
        "price",
        "prices",
        "pricing",
        "expensive",
        "overpriced",
        "cheap",
        "cost",
        "costs",
        "billing",
        "subscription",
        "affordable",
        "value",
    ),
    "onboarding": (
        "onboarding",
        "setup",
        "install",
        "installed",
        "start",
        "started",
        "trial",
        "getting",
    ),
    "performance": (
        "slow",
        "slower",
        "fast",
        "faster",
        "speed",
        "lag",
        "laggy",
        "crash",
        "crashes",
        "crashed",
        "performance",
    ),
    "support": (
        "support",
        "helpful",
        "unhelpful",
        "responsive",
        "unresponsive",
        "service",
        "ticket",
        "wait",
        "rude",
    ),
    "usability": (
        "intuitive",
        "confusing",
        "clunky",
        "awkward",
        "ui",
        "ux",
        "design",
        "usability",
        "navigate",
        "navigation",
        "misleading",
    ),
    "features": (
        "feature",
        "features",
        "missing",
        "lacks",
        "lacking",
        "integration",
        "integrations",
        "api",
        "export",
        "dashboard",
        "flexible",
    ),
    "reliability": (
        "reliable",
        "unreliable",
        "stable",
        "unstable",
        "bug",
        "bugs",
        "broken",
        "error",
        "errors",
        "freeze",
    ),
}


@dataclass(frozen=True)
class Sentiment:
    """One text's analysis: score in ``[-1, 1]``, label, matched themes."""

    score: float
    label: str
    themes: tuple[str, ...]


def _label(score: float) -> str:
    if score >= 0.1:
        return "positive"
    if score <= -0.1:
        return "negative"
    return "neutral"


def analyze(text: str) -> Sentiment:
    """Score ``text`` locally: deterministic, stdlib-only, never raises."""
    tokens = _WORD.findall(text.lower())
    raw = 0.0
    weight = 0.0
    for index, token in enumerate(tokens):
        if token in POSITIVE:
            value = 1.0
        elif token in NEGATIVE:
            value = -1.0
        else:
            continue
        window = tokens[max(0, index - 2) : index]
        if any(prev in NEGATORS for prev in window):
            value = -value
        modifier = 1.0
        if any(prev in INTENSIFIERS for prev in window):
            modifier = 1.5
        elif any(prev in DIMINISHERS for prev in window):
            modifier = 0.5
        raw += value * modifier
        weight += modifier

    score = 0.0 if weight == 0.0 else round(max(-1.0, min(1.0, raw / weight)), 4)
    themes = tuple(
        sorted(theme for theme, words in THEMES.items() if any(w in tokens for w in words))
    )
    return Sentiment(score=score, label=_label(score), themes=themes)
