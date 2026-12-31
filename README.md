# Countersign

**A fraud operations desk: rules, a ranking model and a review queue for the people who decide.**

Payments come in, rules and a model flag the suspicious ones, and an analyst works through them. Every flag
says why it was raised, every decision can be undone, and every rule can be tried on past payments before it
goes live.

![The review queue in bright mode](docs/screenshots/queue-light.png)

It began as a prototype our team built at the DTU Hackathon in 2025 ([original code](legacy/)). This version is a
re-engineering of it: we audited the prototype, wrote down what was wrong, and rebuilt it.

## Run it

Needs Python 3.12+ and Node 22.22.2+ (or 24.15+, or 26).

```bash
make setup   # installs, builds, and loads about 6,000 demo payments
make run     # http://localhost:8000
```

Settings are listed in [.env.example](.env.example): sign-in, partner accounts, Postgres and a webhook for alerts.
`make backup` copies the database while the app runs.

To publish it on Vercel, use the files at the top of the repository: [app.py](app.py) starts the app and
[vercel.json](vercel.json) builds the client. Set `DATABASE_URL`, `COUNTERSIGN_USERS`, `COUNTERSIGN_ALLOWED_HOSTS` and
`COUNTERSIGN_PUBLIC_URL` there. Publishing does not change the database, so run `countersign setup` against it first,
and again when a release adds a migration.

For development, `make dev` runs both sides with reload, and `make check` runs everything CI does.

## What to look at first

| | |
|---|---|
| **The queue** | Press `J` / `K` to move, `C` to confirm fraud, `R` to release, `N` to add a note, `⌘K` to find anything. |
| **Rules → Edit “Unusual browser”** | The prototype shipped this rule. The backtest shows it matches 100% of payments. |
| **Check** | Drag the amount and watch the score, the reasons and the seal change before anything is saved. |
| **Fraud reports** | Report a payment that passed. A case opens, and the overview counts it as missed. |
| **How it works** | Send four example payments through the live system, step by step. |
| **Model** | Drag the review budget to see what the model is worth, including how uncertain that is. |
| **The theme button** | Bright mode is a banknote in daylight. Dark mode is the same note under a UV lamp. |

<table>
<tr>
<td><img src="docs/screenshots/check-dark.png" alt="Checking a payment in dark mode"></td>
<td><img src="docs/screenshots/rule-editor-light.png" alt="The rule editor with a backtest showing a rule matches every payment"></td>
</tr>
<tr>
<td><img src="docs/screenshots/model-dark.png" alt="The model page with a review budget slider"></td>
<td><img src="docs/screenshots/overview-dark.png" alt="The overview, showing whether past flags were right"></td>
</tr>
<tr>
<td><img src="docs/screenshots/how-it-works-light.png" alt="An example payment followed through the rules, the model and the policy"></td>
<td><img src="docs/screenshots/reports-light.png" alt="Fraud reports waiting for a decision, beside the form that adds one"></td>
</tr>
</table>

## Decisions worth asking about

**The prototype could be taken over with one request.** Rule conditions ran through Python's `eval()`. We confirmed
that a crafted rule could run shell commands, then replaced `eval` with a small language that is parsed, type-checked
and interpreted ([code](backend/src/countersign/domain/rules.py), [ADR 1](docs/adr/0001-rule-language.md)). The exploit
is now a test.

**The model is not allowed to block anyone.** The dataset has 11 frauds in 172,926 payments. Always answering “not
fraud” would be 99.99% accurate, so accuracy is not reported. Reviewing the riskiest 0.5% of payments catches 4.3 of
the 11 on average, and anywhere from 1 to 8 depending on the split. That is useful for ordering a queue and nothing
more, so that is all it does ([ADR 2](docs/adr/0002-model-ranks-only.md)).

**Four services became one.** The prototype ran several Flask apps against one SQLite file. Now there is one FastAPI
service with clear layers inside ([architecture](docs/ARCHITECTURE.md), [ADR 3](docs/adr/0003-modular-monolith.md)).

**A burst of payments could slip past the burst rule.** Payments arriving together did not count each other. We
reproduced it, fixed it with a lock per payer, and proved the test fails without the lock
([system design](docs/SYSTEM_DESIGN.md)).

**The design is specified, then generated.** [DESIGN.md](DESIGN.md) holds the design tokens in Google Labs' open
format. The CSS variables are built from it, and CI fails if the two disagree.

**The signature element carries information.** Each payment draws its own guilloche, the interlaced line work on
banknotes. Ordinary payments draw cleanly. Risky ones come apart.

## How it is checked

- 179 backend tests, run on both SQLite and Postgres, and 28 frontend tests. Each bug that we
  reproduced in the prototype's request handling has a regression test.
- `mypy --strict`, strict TypeScript, `ruff`, `oxlint` and the DESIGN.md linter all pass clean.
- Every page was audited with axe-core in both themes at desktop, laptop and phone width, with
  no violations. This was run by hand and is not part of CI yet.

## Known limits

- **Sign-in is basic and off by default.** Set `COUNTERSIGN_USERS="asha:a-long-password"` to turn it on, and history will
  record names. It needs HTTPS in front of it. Accounts are managed in the settings, and any desk account can change rules.
  For a public demo, `COUNTERSIGN_PUBLIC_VIEW=true` lets anyone look without a password while the server refuses their
  changes.
- **Alerts go to the app and one webhook,** such as Slack. There is no email and no rota.
- **The Docker image was written on a machine without Docker.** CI builds and starts it.
- **The demo flatters the model.** The demo queue contains the frauds it was trained on. The figures on the Model page
  come from cross-validation and do not have that problem.
- Currency (₹) and the on-screen timezone (India) are constants in the client.

## Documents

[Audit of the prototype](docs/AUDIT.md) · [Design critique](docs/DESIGN_CRITIQUE.md) · [Architecture](docs/ARCHITECTURE.md) ·
[System design](docs/SYSTEM_DESIGN.md) · [Design system](DESIGN.md) ·
[The redesign brief](docs/REDESIGN_PROMPT.md) · API reference at `/docs` while the app is running
