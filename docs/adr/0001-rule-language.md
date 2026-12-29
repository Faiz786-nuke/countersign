# 1. Interpret rules instead of running them

**Status:** accepted

## Context

Analysts write conditions such as `amount > 5000 and hour < 5`. The prototype passed them to `eval()`, which allowed
remote code execution. Python has no reliable way to make `eval` safe.

## Options

- **A form that builds conditions.** Safe, but it cannot express nesting well, and existing rules would need rewriting.
- **An existing expression library.** Less code, but a large language to secure for the seven fields we have.
- **Our own subset of Python's syntax.** Python's parser does the parsing. We walk the tree and accept only comparisons,
  `and`, `or`, `not`, known fields and literals.

## Decision

Our own subset. Anything not on the list is refused, so a new Python feature is refused by default.

## Consequences

- There are no calls, attributes or arithmetic, so there is nothing to escape into. Length and node limits bound the cost.
- Mistakes are caught while typing, with a position and a suggestion. Comparing text with a number is an error.
- We own about 130 lines of interpreter. They have the most thorough tests in the project.
- Rules cannot say “twice this payer's average”. Facts like that should be added as fields, as `payer_count_1h` was.
