# 2. The model ranks, and people decide

**Status:** accepted

## Context

The dataset has 11 frauds, from 7 payers. The prototype turned the model's output into a verdict at 0.5 and showed the
number as a fraud score.

## Decision

- The model may send a payment to review. It may never block one. Only a rule that a person wrote can block.
- Its score is shown as a rank among ordinary payments, never as a probability.
- The threshold comes from how many payments the team can review (0.5% by default).
- Results are reported as frauds caught for a given amount of review, with the range across repeats.

## Evidence

Out of 172,926 payments, 5-fold cross-validation grouped by payer, 12 repeats:

| Reviewed | Random forest catches | Range | Logistic regression catches |
|---|---|---|---|
| 0.1% | 1.7 of 11 | 0 to 4 | 0.2 |
| **0.5%** | **4.3 of 11** | **1 to 8** | **1.0** |
| 1% | 5.2 of 11 | 3 to 8 | 2.1 |
| 5% | 6.8 of 11 | 3 to 10 | 5.8 |

Reviewing 0.5% at random would catch about 0.06.

## Consequences

- An unlucky payer is delayed, not refused, by a model that has barely seen fraud.
- Someone has to work the queue. The review budget keeps its size predictable.
- Analysts' decisions are stored, so there will be better data to train on. Revisit this when there are a few hundred
  confirmed frauds.
