import pytest

from countersign.domain.policy import Effect, Outcome, Source, decide

B, R, A = Effect.BLOCK, Effect.REVIEW, Effect.ALLOW


@pytest.mark.parametrize(
    ("effects", "rank", "outcome", "source"),
    [
        ([], 0.5, Outcome.PASSED, Source.NONE),
        ([], 0.995, Outcome.REVIEW, Source.MODEL),
        ([R], 0.1, Outcome.REVIEW, Source.RULE),
        ([A], 0.999, Outcome.PASSED, Source.RULE),
        ([A, R], 0.999, Outcome.PASSED, Source.RULE),
        ([R, A, B], 0.1, Outcome.BLOCKED, Source.RULE),
    ],
)
def test_precedence(effects: list[Effect], rank: float, outcome: Outcome, source: Source) -> None:
    decision = decide(effects, rank, 0.995)
    assert (decision.outcome, decision.source) == (outcome, source)


def test_the_model_never_blocks() -> None:
    assert decide([], 1.0, 0.0).outcome is Outcome.REVIEW
