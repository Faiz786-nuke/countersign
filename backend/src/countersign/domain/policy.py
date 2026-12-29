"""How rule hits and the model's ranking become one outcome.

Precedence is block, allow, review, model. The model can only ask for a review: it was trained on eleven
frauds, which is enough to order a queue and nowhere near enough to stop someone's payment unattended.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Effect(StrEnum):
    BLOCK = "block"
    REVIEW = "review"
    ALLOW = "allow"


class Outcome(StrEnum):
    BLOCKED = "blocked"
    REVIEW = "review"
    PASSED = "passed"


class Source(StrEnum):
    RULE = "rule"
    MODEL = "model"
    NONE = "none"


class CaseStatus(StrEnum):
    OPEN = "open"
    CONFIRMED_FRAUD = "confirmed_fraud"
    RELEASED = "released"


@dataclass(frozen=True, slots=True)
class Decision:
    outcome: Outcome
    source: Source

    @property
    def opens_case(self) -> bool:
        return self.outcome is not Outcome.PASSED


def decide(effects: Iterable[Effect], model_rank: float, review_threshold: float) -> Decision:
    """``model_rank`` is the share of ordinary traffic this payment scores above, from 0 to 1."""
    hit = set(effects)
    if Effect.BLOCK in hit:
        return Decision(Outcome.BLOCKED, Source.RULE)
    if Effect.ALLOW in hit:
        return Decision(Outcome.PASSED, Source.RULE)
    if Effect.REVIEW in hit:
        return Decision(Outcome.REVIEW, Source.RULE)
    if model_rank >= review_threshold:
        return Decision(Outcome.REVIEW, Source.MODEL)
    return Decision(Outcome.PASSED, Source.NONE)
