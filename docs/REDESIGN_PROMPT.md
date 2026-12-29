# The redesign prompt

This is the brief the rebuild was executed from. It is written so that another engineer, or a coding agent,
could run it against the original commit (`a1341c7`) and arrive at the same product.

---

## 1. Role

You are the lead product engineer and the design lead on a fraud operations tool. You own the architecture,
the interface and the honesty of every number on screen. You are re-engineering a hackathon prototype
(DTU Hackathon 2025) into something a senior engineer would be comfortable reviewing.

## 2. Who it is for

**Primary user: a fraud analyst working a queue.** They open the tool to answer one question many times a
day: *is this payment fraud, or should I let it go?* Everything else (writing rules, checking a single
payment, reading trends) supports that loop.

**Secondary reader: a tech recruiter or interviewer** with three minutes. They should be able to start it with
two commands, see realistic data immediately, and find the interesting engineering decisions written down.

## 3. What exists, and what is wrong with it

Reproduce each finding before fixing it. Turn each one into a regression test.

| # | Finding | Consequence |
|---|---|---|
| 1 | Rule conditions run through `eval()`; `__builtins__: None` is trivially escaped | Anyone who can reach `POST /rules` can run shell commands on the server |
| 2 | `INSERT` supplies 6 values to a 7-column table | Every payment that reaches the model returns `{"error": ...}` with HTTP **200** |
| 3 | CSV values reach the rules as strings; the `TypeError` is printed and swallowed | Uploading a ₹50,00,000 payment by CSV silently skips the high-value rule |
| 4 | "Safe" rules are detected by searching the action text for `safe` | A rule labelled "**Unsafe** merchant" approves the payment |
| 5 | Training scales features and label-encodes channels; serving does neither, and uses channel names that are not in the data | Model scores in production are unrelated to the model that was trained |
| 6 | The default "unusual browser" rule is `browser > 5` | It matches 99.99% of the dataset |
| 7 | Batch results and rule hits are never stored | No history, no queue, nothing to audit |
| 8 | Deleting a rule renumbers all the others | References to rule ids are corrupted |
| 9 | Rule text is written to the page with `innerHTML` | Stored XSS |
| 10 | Four near-identical Flask apps on three ports; README documents endpoints that do not exist | Nobody can tell which one is the product |
| 11 | 11 frauds in 172,926 rows, no evaluation reported by the training script | The score looks authoritative and has no evidence behind it |
| 12 | UI is two tabs of forms that print raw JSON | There is no workflow, only an API tester |

## 4. Product shape

Five screens, ordered by how often the analyst needs them.

1. **Queue** (home). Master list of flagged payments beside the full case: why it was flagged, the payment's
   details, the payer's other payments, the history, and the decision. Fully operable from the keyboard.
   Every decision can be undone.
2. **Check a payment.** A form that scores *as you type* without saving, so the analyst can ask "what if
   the amount were lower?". Saving is a separate, explicit act. CSV import lives here too, with
   row-level errors.
3. **Rules.** Toggle, create, edit and delete. While a condition is being written, validate it and
   **backtest** it against stored payments: *"would match 212 of 4,031 payments (5.3%)"*. This one feature
   would have prevented finding 6.
4. **Overview.** Volume flagged per day, what is doing the flagging, and how often each source turns out to
   be right.
5. **Model.** A model card people can interrogate: drag the review budget and see how many known frauds are
   caught for how much work. State the limits in plain words.

Plus a command palette (`⌘K` / `Ctrl K`) for navigation, theme and jumping to a payment.

## 5. Visual direction

Create `DESIGN.md` first, following the open format from Google Labs. Lint it. Generate the CSS variables
from it with a script. No hand-typed colour may appear in component CSS.

**Subject world: the security printing on banknotes.** It is the original anti-fraud interface: guilloche
rosettes, Clarendon lettering, coloured serial numbers, fibres that only show under ultraviolet.

- **Bright mode is the note in daylight.** Cool security paper, petrol intaglio ink, carmine serials.
- **Dark mode is the same note under a UV lamp.** Deep violet, with inks that fluoresce. It is a second
  designed state, not an inversion. Switching sweeps the lamp across the page from the toggle.
- **Signature element: the risk seal.** Each payment draws its own guilloche rosette from its details. An
  ordinary payment gives a clean figure. As risk rises, the figure breaks up. It moves live while the
  analyst types in Check. It appears once per case, and nothing else on the page competes with it.

Avoid the default looks: cream paper with terracotta, near-black with one acid accent, purple gradients,
floating glass cards, tracked-out uppercase labels, stat-tile walls.

**Interaction rules**

- Respect `prefers-color-scheme` on first visit, remember an explicit choice, never flash the wrong theme.
- Respect `prefers-reduced-motion`: no sweep, no morph.
- Every state is carried by a word as well as a colour. Contrast meets WCAG AA in both themes.
- Focus is always visible. Dialogs trap and restore focus. Works at 375px wide.
- Buttons say what happens ("Confirm fraud", "Release payment") and the resulting message uses the same words.
- Empty, loading and error states are designed, and say what to do next.

## 6. Architecture

A **modular monolith**: one FastAPI service, one database, one React client, one deployable. The prototype's
four processes shared a SQLite file, which gave it the costs of microservices and none of the benefits.

```
api  ->  services  ->  domain   (pure: rule language, decision policy)
                  ->  ml        (pipeline, predictor)
                  ->  db        (SQLAlchemy models, migrations)
```

- `domain` imports nothing from the web, database or ML layers.
- Schemas validate at the edge. Errors use one shape (RFC 9457 problem details) and truthful status codes.
- Configuration comes from the environment. SQLite by default; the database URL is a setting.
- Schema changes go through Alembic.

**Rule language.** Parse with `ast`, accept a whitelist of nodes, type-check against the known fields, and
interpret the tree. Never call `eval`. Errors must be good enough to show to an analyst.

**Decision policy.** Rules declare an effect (`block`, `review`, `allow`). All rules are evaluated and all hits
recorded. Precedence: block, then allow, then review, then model. **The model may send a payment to review.
It may never block one.** With 11 positive examples that is the only defensible position.

**Case state.** `open -> confirmed_fraud | released`, and back to `open` on undo. A decision on a case that is
no longer open is a 409. Every transition is written to an append-only event log.

## 7. Machine learning

- One `Pipeline` holds preprocessing and model, so training and serving cannot drift apart.
- Compare candidates with stratified cross-validation **grouped by payer**, so the same payer is never on
  both sides of a split.
- Accuracy is banned: always answering "not fraud" scores 99.99%. Report frauds caught at a given review
  budget, and average precision against its base rate.
- Show the score as a rank ("riskier than 99.2% of ordinary traffic"), never as a probability. Eleven
  positives cannot support calibration.
- Set the threshold from the team's capacity (default: 0.5% of traffic), not at 0.5.
- Explain each score by resetting one field at a time to its typical value and measuring the drop.
- Write a metadata file beside the artifact: data hash, versions, metrics, limits. Verify the artifact's
  checksum before unpickling it.

## 8. Quality bar

- Backend: tests for the rule language (including escape attempts), decision policy, API, import and ML
  parity; `ruff` and `mypy` clean.
- Frontend: strict TypeScript; tests for formatting, the seal and the main queue flow; production build clean.
- CI runs all of it, and fails if generated tokens are out of date with `DESIGN.md`.
- Open the running app and look at every screen, in both themes, at desktop and phone width.

## 9. Do not

- Do not invent metrics, users, testimonials or accuracy figures.
- Do not hide the size of the fraud sample.
- Do not add services, queues or caches to look impressive.
- Do not delete the original. Keep it in `legacy/`, marked unsafe to run.

## 10. Done means

`make setup && make dev` gives a working product with realistic data; all checks pass; the README leads with what
it does, shows it, and links to the decisions; known limitations are listed by us before anyone finds them.
