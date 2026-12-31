# System design

What Countersign has to withstand, how it does so, and where it would stop coping. [ARCHITECTURE.md](ARCHITECTURE.md)
describes how the code is laid out. Every figure here was measured on one laptop on 30 December 2026.

## 1. Requirements

**What it does.** Scores each payment, says why, opens a case when it is doubtful, lets people decide and undo, takes
fraud reports from outside, and tells the team about new cases.

**What it must be like.** The load comes from the hackathon dataset. The targets are our own.

| Quality | Target | Now |
|---|---|---|
| Load | 107 payments a minute, the busiest minute in the data (28,821 a day on average) | About 9,000 a minute |
| Time to a decision | Under 100 ms for a single payment | 5 ms to score without saving |
| No lost payments | Whatever was answered with 201 survives a crash | 531 of 531 after `kill -9` |
| Explainable | Every decision can be traced later | Rule text, model version, reasons and history are stored with it |
| Cost | One small machine | One process and one file |

**Assumptions.** One team of reviewers in one timezone. Payments are scored as they are recorded, and the payment
system decides what to do with the answer. Days, not years, of data are looked at together.

## 2. Overview

```mermaid
flowchart LR
  PS[Payment system] -->|POST /payments| G
  P[Bank or merchant] -->|POST /reports| G
  B[Reviewer's browser] --> G
  subgraph App[One process]
    G[Limits, sign-in,<br/>request ids, metrics] --> API[API] --> S[Services]
    S --> M[Model]
    D[Webhook sender]
  end
  S --> DB[(SQLite or Postgres)]
  DB --> D -->|signed, retried| W[Slack or other webhook]
  PR[Prometheus] -->|/metrics| G
```

## 3. The parts that need care

### Recording a payment

1. Validate, and refuse impossible dates.
2. Run the model. This is slow and needs no lock.
3. Lock the payer. Count their recent payments. Run the rules. Decide.
4. Save the payment, its reasons, its history entry and its alert in **one transaction**.

**The lock fixes a real hole.** Payments that arrived together each counted the others before any was saved. Twelve
at once by one payer were counted as 1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 3, 3, so a rule for four in an hour never fired. They
now count 1 to 12. Postgres locks per payer. SQLite locks the whole file, which any write there does anyway.

**Repeating a request is safe.** The payment id is the idempotency key. The same payment again returns the first
decision with 200. Different details under the same id return 409.

### Data

| Table | Holds | Rule |
|---|---|---|
| `payments` | The payment, the decision, what it was based on, and the case | Money is integer paise, in 64 bits |
| `rule_hits` | A copy of each rule as it was when it matched | Later edits do not rewrite the past |
| `fraud_reports` | Who reported what | One per payment and reporter |
| `events` | The history | The database refuses changes and deletions |
| `deliveries` | Alerts to send, with attempts and errors | One per event |

### Alerts

An alert is saved with its case, then sent by a background thread. This is a transactional outbox. A webhook that is
down cannot slow a payment, and a crash cannot lose an alert.

- Failed calls are tried again after 5, 10, 20 seconds and so on, up to once an hour, for about 10 hours. Then the error is logged.
- An alert can arrive twice, so each carries an `event_id`.
- `Countersign-Signature: t=<time>,v1=<hmac>` signs the time and the body, joined by a dot, with SHA-256.
- Payer ids are not sent.

### When something fails

| What fails | What happens |
|---|---|
| The database is locked, restarting or out of connections | 503 with `Retry-After`. Sending the payment again is safe. |
| The process dies | Unfinished transactions disappear whole. Waiting alerts are sent after the restart. |
| The model file is missing, altered, or cannot score | The app does not start, and says why. |
| A stored rule can no longer be read | It is skipped, logged and counted. Other rules still run. |
| The webhook is down | Alerts wait and are tried again. |
| Two people decide one case, or edit one rule | The second gets 409 and nothing is overwritten. |
| Something unexpected | 500 with a request id that leads to the log entry. |

### Security

| Risk | Answer |
|---|---|
| A partner account used to change rules | Partners can only report fraud, and only under their own name |
| Guessed passwords | 10 wrong attempts a minute per address, then 429 |
| Another site using the browser's access | Writes from other sites are refused, and so are unknown host names |
| Very large requests | 100 kB for JSON and 5 MB for imports, checked before anything is read into memory |
| Edited history | Database triggers |
| Vulnerable libraries | Pinned versions, checked in CI and by Dependabot |

## 4. Scale and reliability

Measured with 172,008 payments stored, and 40 clients sending at once.

| | SQLite | Postgres 16 |
|---|---|---|
| Payments recorded per second | 179 | 154 |
| 95th percentile while doing so | 549 ms | 465 ms |
| Open the queue | 4 ms | 6 ms |
| Search all payments | 97 ms | 71 ms |
| Overview, 7 days | 242 ms | 288 ms |

**Growing.** SQLite is enough for one machine. To run several, switch to Postgres. The database takes care of payer
locks, upgrades at start and who sends which alert, so instances do not need to know about each other. Wrong-password
counts are the exception: each instance keeps its own.

**Watching it.** `/metrics` serves Prometheus. Alert on these first:

| Signal | Means |
|---|---|
| `countersign_open_cases` keeps rising | Rules are too broad, or there are too few reviewers |
| `countersign_webhook_waiting` above 0 for 10 minutes | Nobody is being told about new cases |
| `countersign_broken_rules_total` rises | A rule has silently stopped protecting anyone |
| 5xx in `countersign_request_seconds_count` | Payments are being turned away |
| Share of `review` in `countersign_payments_total` shifts | Traffic has changed and the model may be out of date |

Load balancers should use `/api/v1/health`, which checks the database. `/api/v1/health/live` only says that the process
answers, and is the one to restart on.

**Recovery.** `make backup` copies SQLite safely while the app runs, and checks the copy. To restore, stop the app and put
the copy at `var/countersign.db`. Schedule it, and keep copies on another machine. How often it runs is how much can be
lost. For Postgres, use `pg_dump` or continuous archiving.

## 5. Trade-offs

| Decision | Gains | Costs |
|---|---|---|
| One service | One thing to run, and one transaction per payment | Scoring and the queue scale together |
| SQLite by default | A reviewer can run it with two commands | One machine, one writer at a time |
| A lock per payer | Bursts are counted correctly | Payments by one payer are handled one at a time |
| Outbox in the database | No message broker to run | Up to 2 seconds of delay, and a poll every 2 seconds |
| Asking for alerts every 10 seconds | No open connections to manage | Up to 10 seconds of delay on screen |
| Skipping a broken rule | One bad rule cannot stop all payments | It protects nobody until someone acts on the log |
| HTTP Basic sign-in | Works in browsers and scripts with no extra parts | Accounts live in settings, and it needs HTTPS |

## 6. What to revisit

| When | Do |
|---|---|
| More than one team, or staff turnover | Company sign-in (OIDC), roles for rule changes, a second person to approve them |
| Millions of payments | Summary tables for the overview, a search index, and archiving old months |
| Scoring blocks a live checkout | Move `ScoringService` out, set a time budget, and decide what to answer when it runs out |
| Several hundred confirmed frauds | Retrain on reviewers' decisions, and compare the new model with the old one before switching |

**Proven in CI.** Every push runs the tests on SQLite and Postgres, builds the Docker image, starts it and checks that it
answers.

**Running in public.** A read-only demo with sample payments runs on Vercel with Postgres.

**Not proven.** The app has never handled real payments, and has been under load for only a few minutes at a time.
