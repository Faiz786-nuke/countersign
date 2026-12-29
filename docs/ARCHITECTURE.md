# Architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React client]
  end
  subgraph Service[One FastAPI process]
    API[api<br/>HTTP, validation, errors]
    SVC[services<br/>scoring, cases, rules, reports, imports, insights]
    DOM[domain<br/>rule language, decision policy]
    ML[ml<br/>features, predictor]
    DB[db<br/>tables, migrations]
  end
  UI -->|/api/v1| API --> SVC
  SVC --> DOM
  SVC --> ML
  SVC --> DB
  DB --> S[(SQLite or<br/>Postgres)]
  ML --> A[(Model file and<br/>its metadata)]
```

`domain` imports nothing from the other layers, so the parts that decide what happens to someone's payment can be read
and tested without a database or a web server.

## What happens to a payment

1. **Validate.** `schemas.py` turns input into typed values, whether it came from JSON or CSV. Money becomes integer paise.
2. **Rank with the model.** The result is the share of ordinary payments this one scores above.
3. **Lock the payer and gather facts.** The local hour, and how many payments this payer has made in the past hour.
4. **Run every active rule.** All matches are kept, not only the first.
5. **Decide.** `policy.py`: block, then allow, then review, then model.
6. **Save** the payment, a copy of each matching rule as it was, the model version, and the reasons. If it was flagged, a
   case opens.

`POST /payments/preview` runs steps 1 to 5 with the same code and stops there.

## Cases

```mermaid
stateDiagram-v2
  [*] --> open: flagged, or reported after passing
  open --> confirmed_fraud: confirm fraud
  open --> released: release
  confirmed_fraud --> open: reopen
  released --> open: reopen, or reported as fraud
```

A fraud report says that someone outside believes a payment was fraud. It opens a case and leaves the decision to an
analyst. The original outcome is kept, so fraud that had passed is counted as missed.

The status check is part of the `UPDATE` statement. If two people decide the same case together, one gets a 409. A test
runs eight decisions at once and checks that exactly one wins.

## The model

Training (`countersign train`) compares candidates with 5-fold cross-validation, repeated 12 times. Folds are grouped by
payer, because one payer's payments resemble each other and would leak the answer. Ranks are measured against ordinary
payments that the fold's model was not fitted on. Without that second precaution, new payments all look unusual and the
results come out too good.

Explanations reset one field at a time to its typical value and measure how far the score falls. This works for any
model and costs six extra predictions.

A model file is a pickle, and opening one runs code. The service checks its SHA-256 against the metadata first. This
catches a damaged or mismatched file. It would not stop someone who can change both.

## The client

- **Server state** is in TanStack Query. **What you are looking at** is in the URL, so a filtered queue or a case can be
  linked to. There is no other global state.
- **Themes** are two sets of CSS variables generated from `DESIGN.md`. A small script sets the theme before first paint.
- **Charts and the seal** are plain SVG. The seal is a pure function of the payment and its risk (`lib/seal.ts`).

## Running it for real

Locking, retries, alerts, failure handling, security, measurements and what to do as it grows are in
[SYSTEM_DESIGN.md](SYSTEM_DESIGN.md).
